"""Analytics service queries, batched click persistence, and CSV export."""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from fastapi import Response
from sqlalchemy import case, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from apps.analytics.helpers import (
    extract_referrer_domain,
    fill_daily_series,
    parse_user_agent,
    render_csv_bytes,
    resolve_date_window,
)
from apps.analytics.schemas import (
    AnalyticsOverviewResponse,
    BreakdownItem,
    LinkAnalyticsResponse,
    LinkSummaryInfo,
    LiveClickEvent,
    LiveSnapshotResponse,
)
from core.config import settings
from core.constants.messages.success.analytics import (
    MESSAGE_SUCCESS_LINK_ANALYTICS_FETCHED,
    MESSAGE_SUCCESS_OVERVIEW_FETCHED,
)
from core.constants.messages.validation_errors.links import MESSAGE_ERROR_LINK_NOT_FOUND
from core.constants.reserved_slugs import STRING_JSON
from core.helpers.base import ensure_utc, utc_now
from core.helpers.geoip import resolve_country_code
from core.helpers.security import hash_ip
from core.logging_config import Log
from core.models import CustomDomain, ShortUrl, UrlClick
from core.response import APINotFound, APIResponse


@dataclass
class ClickEventData:
    """Normalized click event payload queued for persistence."""

    short_url_id: int
    user_agent: str | None
    referer: str | None
    client_ip: str
    country: str | None
    increment_counter: bool
    clicked_at: datetime | None = None


def _day_bucket_expr(db: AsyncSession):
    """Return dialect-safe UTC day truncation expression for UrlClick.clicked_at."""
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "postgresql":
        return func.date(func.timezone("UTC", UrlClick.clicked_at))
    return func.date(UrlClick.clicked_at)


async def record_clicks_batch(
    session_factory: async_sessionmaker[AsyncSession],
    events: list[ClickEventData],
) -> None:
    """Persist a batch of click telemetry rows and aggregated counters in one transaction."""
    if not events:
        return

    try:
        async with session_factory() as db:
            counter_increments: Counter[int] = Counter()
            latest_clicks: dict[int, datetime] = {}

            for ev in events:
                ts = ensure_utc(ev.clicked_at) or utc_now()
                browser, os_name, device_type = parse_user_agent(ev.user_agent)
                referrer_domain = extract_referrer_domain(ev.referer)
                ip_digest = hash_ip(ev.client_ip)
                country = ev.country.strip().upper()[:8] if ev.country else None

                db.add(
                    UrlClick(
                        short_url_id=ev.short_url_id,
                        clicked_at=ts,
                        referrer_domain=referrer_domain,
                        browser=browser,
                        os=os_name,
                        device_type=device_type,
                        ip_hash=ip_digest,
                        country=country,
                    )
                )

                if ev.increment_counter:
                    counter_increments[ev.short_url_id] += 1
                    prev = latest_clicks.get(ev.short_url_id)
                    if prev is None or ts > prev:
                        latest_clicks[ev.short_url_id] = ts

            for link_id, delta in counter_increments.items():
                stmt = (
                    update(ShortUrl)
                    .where(ShortUrl.id == link_id)
                    .values(
                        click_count=ShortUrl.click_count + delta,
                        last_clicked_at=latest_clicks[link_id],
                    )
                )
                await db.execute(stmt)

            await db.commit()
    except Exception as exc:
        Log.error(
            "Failed to record click batch",
            extra={"batch_size": len(events), "error": type(exc).__name__},
            exc_info=True,
        )
        # Finding 2: re-raise so flush_click_batch skips xack and events stay in PEL for retry.
        raise


async def record_click(
    session_factory: async_sessionmaker[AsyncSession],
    short_url_id: int,
    user_agent: str | None,
    referer: str | None,
    client_ip: str,
    cf_country: str | None = None,
    x_country: str | None = None,
    increment_counter: bool = True,
) -> None:
    """Direct single-click fallback when Redis Stream buffering is unavailable."""
    country = resolve_country_code(client_ip, cf_country, x_country)
    await record_clicks_batch(
        session_factory,
        [
            ClickEventData(
                short_url_id=short_url_id,
                user_agent=user_agent,
                referer=referer,
                client_ip=client_ip,
                country=country,
                increment_counter=increment_counter,
                clicked_at=utc_now(),
            )
        ],
    )


async def get_overview(
    db: AsyncSession,
    user_id: int,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
) -> APIResponse:
    """Return account-wide link KPIs and daily click/visitor time-series."""
    now = utc_now()
    start_day, end_day, start_dt, end_dt, span_days, _is_custom = resolve_date_window(
        days, start_date, end_date
    )

    active_condition = (
        ShortUrl.is_active.is_(True)
        & ((ShortUrl.activates_at.is_(None)) | (ShortUrl.activates_at <= now))
        & ((ShortUrl.expires_at.is_(None)) | (ShortUrl.expires_at > now))
        & ((ShortUrl.max_clicks.is_(None)) | (ShortUrl.click_count < ShortUrl.max_clicks))
    )

    kpi_stmt = select(
        func.count(ShortUrl.id),
        func.coalesce(func.sum(case((active_condition, 1), else_=0)), 0),
        func.coalesce(func.sum(ShortUrl.click_count), 0),
    ).where(ShortUrl.user_id == user_id, ShortUrl.deleted.is_not(True))
    kpi_row = (await db.execute(kpi_stmt)).one()

    period_stmt = (
        select(
            func.count(UrlClick.id),
            func.count(func.distinct(UrlClick.ip_hash)),
        )
        .select_from(UrlClick)
        .join(ShortUrl, UrlClick.short_url_id == ShortUrl.id)
        .where(
            ShortUrl.user_id == user_id,
            ShortUrl.deleted.is_not(True),
            UrlClick.clicked_at >= start_dt,
            UrlClick.clicked_at < end_dt,
        )
    )
    period_row = (await db.execute(period_stmt)).one()
    period_clicks = int(period_row[0] or 0)
    unique_visitors = int(period_row[1] or 0)

    day_expr = _day_bucket_expr(db)
    series_stmt = (
        select(
            day_expr.label("day"),
            func.count(UrlClick.id),
            func.count(func.distinct(UrlClick.ip_hash)),
        )
        .select_from(UrlClick)
        .join(ShortUrl, UrlClick.short_url_id == ShortUrl.id)
        .where(
            ShortUrl.user_id == user_id,
            ShortUrl.deleted.is_not(True),
            UrlClick.clicked_at >= start_dt,
            UrlClick.clicked_at < end_dt,
        )
        .group_by(day_expr)
    )
    series_rows = (await db.execute(series_stmt)).all()
    counts_by_day = {
        str(row[0])[:10]: (int(row[1]), int(row[2]))
        for row in series_rows
        if row[0] is not None
    }

    payload = AnalyticsOverviewResponse(
        total_links=int(kpi_row[0] or 0),
        active_links=int(kpi_row[1] or 0),
        total_clicks=int(kpi_row[2] or 0),
        period_clicks=period_clicks,
        unique_visitors=unique_visitors,
        days=span_days,
        start_date=start_day.isoformat(),
        end_date=end_day.isoformat(),
        daily_series=fill_daily_series(start_day, end_day, counts_by_day),
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_OVERVIEW_FETCHED,
        data=payload.model_dump(mode=STRING_JSON),
    )


async def _fetch_breakdown(
    db: AsyncSession,
    link_id: int,
    column,
    start_dt: datetime,
    end_dt: datetime,
    default_label: str,
    limit: int = 10,
) -> list[BreakdownItem]:
    """Run an indexed GROUP BY breakdown query for a single link."""
    stmt = (
        select(column, func.count(UrlClick.id).label("cnt"))
        .where(
            UrlClick.short_url_id == link_id,
            UrlClick.clicked_at >= start_dt,
            UrlClick.clicked_at < end_dt,
        )
        .group_by(column)
        .order_by(func.count(UrlClick.id).desc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    return [
        BreakdownItem(label=str(row[0]) if row[0] else default_label, count=int(row[1]))
        for row in rows
    ]


async def _build_link_analytics_payload(
    db: AsyncSession,
    link_id: int,
    user_id: int,
    days: int,
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[LinkAnalyticsResponse, bool]:
    link_stmt = select(ShortUrl).where(
        ShortUrl.id == link_id,
        ShortUrl.user_id == user_id,
        ShortUrl.deleted.is_not(True),
    )
    link = (await db.execute(link_stmt)).scalar_one_or_none()
    if link is None:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    start_day, end_day, start_dt, end_dt, span_days, is_custom = resolve_date_window(
        days, start_date, end_date
    )

    period_stmt = select(
        func.count(UrlClick.id),
        func.count(func.distinct(UrlClick.ip_hash)),
    ).where(
        UrlClick.short_url_id == link.id,
        UrlClick.clicked_at >= start_dt,
        UrlClick.clicked_at < end_dt,
    )
    period_row = (await db.execute(period_stmt)).one()

    day_expr = _day_bucket_expr(db)
    series_stmt = (
        select(
            day_expr.label("day"),
            func.count(UrlClick.id),
            func.count(func.distinct(UrlClick.ip_hash)),
        )
        .where(
            UrlClick.short_url_id == link.id,
            UrlClick.clicked_at >= start_dt,
            UrlClick.clicked_at < end_dt,
        )
        .group_by(day_expr)
    )
    series_rows = (await db.execute(series_stmt)).all()
    counts_by_day = {
        str(row[0])[:10]: (int(row[1]), int(row[2]))
        for row in series_rows
        if row[0] is not None
    }

    top_referrers = await _fetch_breakdown(
        db, link.id, UrlClick.referrer_domain, start_dt, end_dt, default_label="Direct"
    )
    browsers = await _fetch_breakdown(
        db, link.id, UrlClick.browser, start_dt, end_dt, default_label="Unknown"
    )
    operating_systems = await _fetch_breakdown(
        db, link.id, UrlClick.os, start_dt, end_dt, default_label="Unknown"
    )
    devices = await _fetch_breakdown(
        db, link.id, UrlClick.device_type, start_dt, end_dt, default_label="Other"
    )
    countries = await _fetch_breakdown(
        db, link.id, UrlClick.country, start_dt, end_dt, default_label="Unknown"
    )

    short_url = f"{settings.SHORT_BASE_URL.rstrip('/')}/{link.short_code}"
    return (
        LinkAnalyticsResponse(
            link=LinkSummaryInfo(
                id=link.id,
                short_code=link.short_code,
                short_url=short_url,
                original_url=link.original_url,
                title=link.title,
                is_active=link.is_active,
                activates_at=link.activates_at,
                expires_at=link.expires_at,
                max_clicks=link.max_clicks,
                click_count=link.click_count,
                created_at=link.created_at,
            ),
            days=span_days,
            start_date=start_day.isoformat(),
            end_date=end_day.isoformat(),
            period_clicks=int(period_row[0] or 0),
            unique_visitors=int(period_row[1] or 0),
            daily_series=fill_daily_series(start_day, end_day, counts_by_day),
            top_referrers=top_referrers,
            browsers=browsers,
            operating_systems=operating_systems,
            devices=devices,
            countries=countries,
        ),
        is_custom,
    )


async def get_link_analytics(
    db: AsyncSession,
    link_id: int,
    user_id: int,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
) -> APIResponse:
    """Return time-series and referrer/client/country breakdowns for an owned short link."""
    payload, _ = await _build_link_analytics_payload(
        db, link_id, user_id, days, start_date=start_date, end_date=end_date
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_LINK_ANALYTICS_FETCHED,
        data=payload.model_dump(mode=STRING_JSON),
    )


async def export_link_analytics_csv(
    db: AsyncSession,
    link_id: int,
    user_id: int,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
) -> Response:
    """Export daily click analytics for an owned short link as formula-safe CSV."""
    payload, is_custom = await _build_link_analytics_payload(
        db, link_id, user_id, days, start_date=start_date, end_date=end_date
    )
    headers = ["date", "clicks", "unique_visitors"]
    rows = [[pt.date, pt.clicks, pt.unique_visitors] for pt in payload.daily_series]
    csv_bytes = render_csv_bytes(headers, rows)
    safe_code = payload.link.short_code
    suffix = f"{payload.start_date}_to_{payload.end_date}" if is_custom else f"{days}d"
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="analytics-{safe_code}-{suffix}.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


async def get_recent_live_snapshot(
    db: AsyncSession,
    user_id: int,
    link_id: int | None = None,
    domain_id: int | None = None,
    limit: int = 30,
) -> LiveSnapshotResponse:
    """Verify link/domain ownership (if scoped) and fetch recent 24h snapshot for live map."""
    if link_id is not None:
        owned_stmt = select(ShortUrl.id).where(
            ShortUrl.id == link_id,
            ShortUrl.user_id == user_id,
            ShortUrl.deleted.is_not(True),
        )
        if (await db.execute(owned_stmt)).scalar_one_or_none() is None:
            raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    if domain_id is not None and domain_id > 0:
        dom_owned = select(CustomDomain.id).where(
            CustomDomain.id == domain_id,
            CustomDomain.user_id == user_id,
            CustomDomain.deleted.is_not(True),
        )
        if (await db.execute(dom_owned)).scalar_one_or_none() is None:
            raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="DOMAIN_NOT_FOUND")

    cutoff = utc_now() - timedelta(hours=24)
    base_filters = [
        ShortUrl.user_id == user_id,
        ShortUrl.deleted.is_not(True),
        UrlClick.clicked_at >= cutoff,
    ]
    if link_id is not None:
        base_filters.append(UrlClick.short_url_id == link_id)
    if domain_id is not None:
        if domain_id == 0:
            base_filters.append(ShortUrl.domain_id.is_(None))
        else:
            base_filters.append(ShortUrl.domain_id == domain_id)

    recent_stmt = (
        select(
            UrlClick.short_url_id,
            ShortUrl.short_code,
            ShortUrl.domain_id,
            CustomDomain.domain,
            ShortUrl.title,
            UrlClick.country,
            UrlClick.browser,
            UrlClick.os,
            UrlClick.device_type,
            UrlClick.referrer_domain,
            UrlClick.clicked_at,
        )
        .select_from(UrlClick)
        .join(ShortUrl, UrlClick.short_url_id == ShortUrl.id)
        .outerjoin(
            CustomDomain,
            (ShortUrl.domain_id == CustomDomain.id) & (CustomDomain.deleted.is_not(True)),
        )
        .where(*base_filters)
        .order_by(UrlClick.clicked_at.desc(), UrlClick.id.desc())
        .limit(limit)
    )
    recent_rows = (await db.execute(recent_stmt)).all()
    recent_clicks = [
        LiveClickEvent(
            short_url_id=int(row[0]),
            short_code=str(row[1]),
            domain_id=int(row[2]) if row[2] is not None else None,
            domain=str(row[3]) if row[3] is not None else None,
            title=row[4],
            country=row[5],
            browser=str(row[6]),
            os=str(row[7]),
            device_type=str(row[8]),
            referrer_domain=row[9],
            clicked_at=(ensure_utc(row[10]) or utc_now()).isoformat(),
        )
        for row in recent_rows
    ]

    country_stmt = (
        select(UrlClick.country, func.count(UrlClick.id))
        .select_from(UrlClick)
        .join(ShortUrl, UrlClick.short_url_id == ShortUrl.id)
        .where(*base_filters)
        .group_by(UrlClick.country)
    )
    country_rows = (await db.execute(country_stmt)).all()
    country_counts: dict[str, int] = {}
    unresolved_count = 0
    for code, count in country_rows:
        if code:
            country_counts[str(code).upper()] = int(count)
        else:
            unresolved_count += int(count)

    return LiveSnapshotResponse(
        recent_clicks=recent_clicks,
        country_counts=country_counts,
        unresolved_count=unresolved_count,
    )
