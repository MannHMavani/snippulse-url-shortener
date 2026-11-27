"""Analytics service queries, batched click persistence, and CSV export."""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import Response
from sqlalchemy import case, func, select, text, update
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
    CampaignAnalyticsResponse,
    CampaignSummaryItem,
    CampaignTopLinkItem,
    LinkAnalyticsResponse,
    LinkSummaryInfo,
    LiveClickEvent,
    LiveSnapshotResponse,
    RouteBreakdownItem,
)
from core.config import settings
from core.constants.messages.success.analytics import (
    MESSAGE_SUCCESS_CAMPAIGNS_FETCHED,
    MESSAGE_SUCCESS_LINK_ANALYTICS_FETCHED,
    MESSAGE_SUCCESS_OVERVIEW_FETCHED,
)
from core.constants.messages.validation_errors.links import (
    MESSAGE_ERROR_LINK_NOT_FOUND,
    MESSAGE_ERROR_TAG_NOT_FOUND,
)
from core.constants.reserved_slugs import STRING_JSON
from core.helpers.base import ensure_utc, utc_now
from core.helpers.geoip import resolve_country_code
from core.helpers.security import hash_ip
from core.logging_config import Log
from core.models import CustomDomain, ShortUrl, ShortUrlTag, Tag, UrlClick
from core.redis import (
    bump_cache_version,
    cache_get_json,
    cache_set_json,
    get_cache_version,
)
from core.response import APINotFound, APIResponse

_ANALYTICS_CACHE_TTL_SECONDS = 60


def analytics_user_version_key(user_id: int) -> str:
    """Return Redis cache-busting version key scoped to a user's analytics."""
    return f"analytics:ver:{user_id}"


async def invalidate_user_analytics_cache(redis_client: Any, user_id: int | None) -> None:
    """Invalidate all cached overview/link analytics entries for user_id in O(1)."""
    if user_id is None or redis_client is None:
        return
    await bump_cache_version(redis_client, analytics_user_version_key(user_id))


@dataclass
class ClickEventData:
    """Normalized click event payload queued for persistence."""

    short_url_id: int
    user_agent: str | None
    referer: str | None
    client_ip: str
    country: str | None
    increment_counter: bool
    source: str = "direct"
    route_label: str | None = None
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
    redis_client: Any = None,
) -> None:
    """Persist a batch of click telemetry rows and aggregated counters in one transaction."""
    if not events:
        return

    try:
        affected_user_ids: list[int] = []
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
                        source=ev.source or "direct",
                        route_label=(ev.route_label[:80] if ev.route_label else None),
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

            if redis_client is not None and settings.ENVIRONMENT != "test":
                link_ids = list({ev.short_url_id for ev in events})
                owner_stmt = (
                    select(ShortUrl.user_id)
                    .where(ShortUrl.id.in_(link_ids), ShortUrl.user_id.is_not(None))
                    .distinct()
                )
                affected_user_ids = [
                    int(uid) for uid in (await db.execute(owner_stmt)).scalars().all()
                ]

            await db.commit()

        for uid in affected_user_ids:
            await invalidate_user_analytics_cache(redis_client, uid)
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
    source: str = "direct",
    route_label: str | None = None,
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
                source=source,
                route_label=route_label,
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
    redis_client: Any = None,
) -> APIResponse:
    """Return account-wide link KPIs and daily click/visitor time-series."""
    now = utc_now()
    start_day, end_day, start_dt, end_dt, span_days, _is_custom = resolve_date_window(
        days, start_date, end_date
    )

    use_cache = redis_client is not None and settings.ENVIRONMENT != "test"
    cache_key: str | None = None
    if use_cache:
        ver = await get_cache_version(redis_client, analytics_user_version_key(user_id))
        cache_key = (
            f"analytics:overview:{user_id}:v{ver}:{start_day.isoformat()}:{end_day.isoformat()}"
        )
        cached_payload = await cache_get_json(redis_client, cache_key)
        if cached_payload is not None:
            return APIResponse(
                message=MESSAGE_SUCCESS_OVERVIEW_FETCHED,
                data=cached_payload,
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
    ).where(ShortUrl.user_id == user_id, ShortUrl.deleted.is_(False))
    kpi_row = (await db.execute(kpi_stmt)).one()

    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    counts_by_day: dict[str, tuple[int, int]] = {}
    period_clicks = 0
    unique_visitors = 0

    if dialect_name == "postgresql":
        combined_sql = text(
            """
            SELECT
                date(timezone('UTC', uc.clicked_at)) AS day,
                GROUPING(date(timezone('UTC', uc.clicked_at))) AS is_total,
                COUNT(uc.id) AS clicks,
                COUNT(DISTINCT uc.ip_hash) AS uniq
            FROM url_clicks uc
            JOIN short_urls su ON uc.short_url_id = su.id
            WHERE su.user_id = :user_id
              AND su.deleted IS FALSE
              AND uc.clicked_at >= :start_dt
              AND uc.clicked_at < :end_dt
            GROUP BY GROUPING SETS ((date(timezone('UTC', uc.clicked_at))), ())
            """
        )
        combined_rows = (
            await db.execute(
                combined_sql,
                {"user_id": user_id, "start_dt": start_dt, "end_dt": end_dt},
            )
        ).all()
        for day_val, is_total, clicks_val, uniq_val in combined_rows:
            if int(is_total) == 1:
                period_clicks = int(clicks_val or 0)
                unique_visitors = int(uniq_val or 0)
            elif day_val is not None:
                counts_by_day[str(day_val)[:10]] = (int(clicks_val or 0), int(uniq_val or 0))
    else:
        period_stmt = (
            select(
                func.count(UrlClick.id),
                func.count(func.distinct(UrlClick.ip_hash)),
            )
            .select_from(UrlClick)
            .join(ShortUrl, UrlClick.short_url_id == ShortUrl.id)
            .where(
                ShortUrl.user_id == user_id,
                ShortUrl.deleted.is_(False),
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
                ShortUrl.deleted.is_(False),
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
    dumped = payload.model_dump(mode=STRING_JSON)
    if use_cache and cache_key is not None:
        await cache_set_json(redis_client, cache_key, dumped, _ANALYTICS_CACHE_TTL_SECONDS)
    return APIResponse(
        message=MESSAGE_SUCCESS_OVERVIEW_FETCHED,
        data=dumped,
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
        ShortUrl.deleted.is_(False),
    )
    link = (await db.execute(link_stmt)).scalar_one_or_none()
    if link is None:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    start_day, end_day, start_dt, end_dt, span_days, is_custom = resolve_date_window(
        days, start_date, end_date
    )

    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    period_clicks = 0
    unique_visitors = 0
    counts_by_day: dict[str, tuple[int, ...]] = {}
    top_referrers: list[BreakdownItem] = []
    browsers: list[BreakdownItem] = []
    operating_systems: list[BreakdownItem] = []
    devices: list[BreakdownItem] = []
    countries: list[BreakdownItem] = []
    sources: list[BreakdownItem] = []
    route_breakdown: list[RouteBreakdownItem] = []

    if dialect_name == "postgresql":
        # Single Index-Only Scan over ix_url_clicks_analytics_cover replaces 8 round-trips.
        grouped_sql = text(
            """
            WITH base AS (
                SELECT
                    date(timezone('UTC', clicked_at)) AS day,
                    referrer_domain,
                    browser,
                    os,
                    device_type,
                    country,
                    source,
                    route_label,
                    ip_hash
                FROM url_clicks
                WHERE short_url_id = :link_id
                  AND clicked_at >= :start_dt
                  AND clicked_at < :end_dt
            )
            SELECT
                GROUPING(day) AS g_day,
                GROUPING(referrer_domain) AS g_ref,
                GROUPING(browser) AS g_browser,
                GROUPING(os) AS g_os,
                GROUPING(device_type) AS g_device,
                GROUPING(country) AS g_country,
                GROUPING(source) AS g_source,
                GROUPING(route_label) AS g_route,
                day,
                referrer_domain,
                browser,
                os,
                device_type,
                country,
                source,
                route_label,
                COUNT(*) AS cnt,
                CASE
                    WHEN GROUPING(day) = 0
                        OR GROUPING(route_label) = 0
                        OR (
                            GROUPING(day) = 1 AND GROUPING(referrer_domain) = 1
                            AND GROUPING(browser) = 1 AND GROUPING(os) = 1
                            AND GROUPING(device_type) = 1 AND GROUPING(country) = 1
                            AND GROUPING(source) = 1 AND GROUPING(route_label) = 1
                        ) THEN COUNT(DISTINCT ip_hash)
                    ELSE 0
                END AS uniq,
                CASE
                    WHEN GROUPING(day) = 0 THEN COUNT(*) FILTER (WHERE source = 'qr')
                    ELSE 0
                END AS qr_cnt,
                CASE
                    WHEN GROUPING(day) = 0 THEN COUNT(*) FILTER (WHERE source = 'direct')
                    ELSE 0
                END AS direct_cnt
            FROM base
            GROUP BY GROUPING SETS (
                (),
                (day),
                (referrer_domain),
                (browser),
                (os),
                (device_type),
                (country),
                (source),
                (route_label)
            )
            """
        )
        rows = (
            await db.execute(
                grouped_sql,
                {"link_id": link.id, "start_dt": start_dt, "end_dt": end_dt},
            )
        ).all()

        ref_items: list[BreakdownItem] = []
        browser_items: list[BreakdownItem] = []
        os_items: list[BreakdownItem] = []
        device_items: list[BreakdownItem] = []
        country_items: list[BreakdownItem] = []
        source_items: list[BreakdownItem] = []
        route_items: list[RouteBreakdownItem] = []

        for row in rows:
            g_day, g_ref, g_browser, g_os, g_device, g_country, g_source, g_route = (
                int(row[0]),
                int(row[1]),
                int(row[2]),
                int(row[3]),
                int(row[4]),
                int(row[5]),
                int(row[6]),
                int(row[7]),
            )
            cnt = int(row[16] or 0)
            uniq = int(row[17] or 0)
            qr_cnt = int(row[18] or 0)
            direct_cnt = int(row[19] or 0)

            all_grouped = (
                g_day == 1
                and g_ref == 1
                and g_browser == 1
                and g_os == 1
                and g_device == 1
                and g_country == 1
                and g_source == 1
                and g_route == 1
            )
            if all_grouped:
                period_clicks = cnt
                unique_visitors = uniq
            elif g_day == 0:
                if row[8] is not None:
                    counts_by_day[str(row[8])[:10]] = (cnt, uniq, qr_cnt, direct_cnt)
            elif g_ref == 0:
                ref_items.append(
                    BreakdownItem(label=str(row[9]) if row[9] else "Direct", count=cnt)
                )
            elif g_browser == 0:
                browser_items.append(
                    BreakdownItem(label=str(row[10]) if row[10] else "Unknown", count=cnt)
                )
            elif g_os == 0:
                os_items.append(
                    BreakdownItem(label=str(row[11]) if row[11] else "Unknown", count=cnt)
                )
            elif g_device == 0:
                device_items.append(
                    BreakdownItem(label=str(row[12]) if row[12] else "Other", count=cnt)
                )
            elif g_country == 0:
                country_items.append(
                    BreakdownItem(label=str(row[13]) if row[13] else "Unknown", count=cnt)
                )
            elif g_source == 0:
                s_lbl = "QR Scan" if str(row[14]).lower() == "qr" else "Direct"
                source_items.append(BreakdownItem(label=s_lbl, count=cnt))
            elif g_route == 0 and row[15] is not None:
                route_items.append(
                    RouteBreakdownItem(label=str(row[15]), clicks=cnt, unique_visitors=uniq)
                )

        top_referrers = sorted(ref_items, key=lambda item: item.count, reverse=True)[:10]
        browsers = sorted(browser_items, key=lambda item: item.count, reverse=True)[:10]
        operating_systems = sorted(os_items, key=lambda item: item.count, reverse=True)[:10]
        devices = sorted(device_items, key=lambda item: item.count, reverse=True)[:10]
        countries = sorted(country_items, key=lambda item: item.count, reverse=True)[:10]
        sources = sorted(source_items, key=lambda item: item.count, reverse=True)[:10]
        route_breakdown = sorted(route_items, key=lambda item: item.clicks, reverse=True)[:20]
    else:
        period_stmt = select(
            func.count(UrlClick.id),
            func.count(func.distinct(UrlClick.ip_hash)),
        ).where(
            UrlClick.short_url_id == link.id,
            UrlClick.clicked_at >= start_dt,
            UrlClick.clicked_at < end_dt,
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
                func.count(case((UrlClick.source == "qr", 1))),
                func.count(case((UrlClick.source == "direct", 1))),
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
            str(row[0])[:10]: (int(row[1]), int(row[2]), int(row[3] or 0), int(row[4] or 0))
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
        raw_sources = await _fetch_breakdown(
            db, link.id, UrlClick.source, start_dt, end_dt, default_label="direct"
        )
        sources = [
            BreakdownItem(
                label="QR Scan" if item.label.lower() == "qr" else "Direct",
                count=item.count,
            )
            for item in raw_sources
        ]
        route_stmt = (
            select(
                UrlClick.route_label,
                func.count(UrlClick.id),
                func.count(func.distinct(UrlClick.ip_hash)),
            )
            .where(
                UrlClick.short_url_id == link.id,
                UrlClick.clicked_at >= start_dt,
                UrlClick.clicked_at < end_dt,
                UrlClick.route_label.is_not(None),
            )
            .group_by(UrlClick.route_label)
            .order_by(func.count(UrlClick.id).desc())
            .limit(20)
        )
        route_rows = (await db.execute(route_stmt)).all()
        route_breakdown = [
            RouteBreakdownItem(label=str(r[0]), clicks=int(r[1]), unique_visitors=int(r[2]))
            for r in route_rows
            if r[0]
        ]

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
            period_clicks=period_clicks,
            unique_visitors=unique_visitors,
            daily_series=fill_daily_series(start_day, end_day, counts_by_day),
            top_referrers=top_referrers,
            browsers=browsers,
            operating_systems=operating_systems,
            devices=devices,
            countries=countries,
            sources=sources,
            route_breakdown=route_breakdown,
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
    redis_client: Any = None,
) -> APIResponse:
    """Return time-series and referrer/client/country breakdowns for an owned short link."""
    start_day, end_day, _start_dt, _end_dt, _span_days, _is_custom = resolve_date_window(
        days, start_date, end_date
    )
    use_cache = redis_client is not None and settings.ENVIRONMENT != "test"
    cache_key: str | None = None
    if use_cache:
        ver = await get_cache_version(redis_client, analytics_user_version_key(user_id))
        cache_key = (
            f"analytics:link:{link_id}:u{user_id}:v{ver}:"
            f"{start_day.isoformat()}:{end_day.isoformat()}"
        )
        cached_payload = await cache_get_json(redis_client, cache_key)
        if cached_payload is not None:
            return APIResponse(
                message=MESSAGE_SUCCESS_LINK_ANALYTICS_FETCHED,
                data=cached_payload,
            )

    payload, _ = await _build_link_analytics_payload(
        db, link_id, user_id, days, start_date=start_date, end_date=end_date
    )
    dumped = payload.model_dump(mode=STRING_JSON)
    if use_cache and cache_key is not None:
        await cache_set_json(redis_client, cache_key, dumped, _ANALYTICS_CACHE_TTL_SECONDS)
    return APIResponse(
        message=MESSAGE_SUCCESS_LINK_ANALYTICS_FETCHED,
        data=dumped,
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
    headers = ["date", "clicks", "unique_visitors", "qr_clicks", "direct_clicks"]
    rows = [
        [pt.date, pt.clicks, pt.unique_visitors, pt.qr_clicks, pt.direct_clicks]
        for pt in payload.daily_series
    ]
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
            UrlClick.source,
            UrlClick.route_label,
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
            source=str(row[10] or "direct"),
            route_label=row[11],
            clicked_at=(ensure_utc(row[12]) or utc_now()).isoformat(),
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


async def list_campaigns_summary(
    db: AsyncSession,
    user_id: int,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
    redis_client: Any = None,
) -> APIResponse:
    """List all campaign tags for user_id with aggregated link and click KPIs."""
    start_day, end_day, start_dt, end_dt, _span, _is_custom = resolve_date_window(
        days, start_date, end_date
    )
    use_cache = redis_client is not None and settings.ENVIRONMENT != "test"
    cache_key: str | None = None
    if use_cache:
        ver = await get_cache_version(redis_client, analytics_user_version_key(user_id))
        cache_key = (
            f"analytics:campaigns:{user_id}:v{ver}:"
            f"{start_day.isoformat()}:{end_day.isoformat()}"
        )
        cached_payload = await cache_get_json(redis_client, cache_key)
        if cached_payload is not None:
            return APIResponse(message=MESSAGE_SUCCESS_CAMPAIGNS_FETCHED, data=cached_payload)

    tags_stmt = select(Tag).where(Tag.user_id == user_id).order_by(Tag.name.asc())
    tags = list((await db.execute(tags_stmt)).scalars().all())
    if not tags:
        if use_cache and cache_key is not None:
            await cache_set_json(redis_client, cache_key, [], _ANALYTICS_CACHE_TTL_SECONDS)
        return APIResponse(message=MESSAGE_SUCCESS_CAMPAIGNS_FETCHED, data=[])

    # Link count & total clicks per tag
    link_agg_stmt = (
        select(
            ShortUrlTag.tag_id,
            func.count(func.distinct(ShortUrl.id)),
            func.coalesce(func.sum(ShortUrl.click_count), 0),
        )
        .select_from(ShortUrlTag)
        .join(ShortUrl, ShortUrlTag.short_url_id == ShortUrl.id)
        .where(
            ShortUrlTag.tag_id.in_([t.id for t in tags]),
            ShortUrl.user_id == user_id,
            ShortUrl.deleted.is_(False),
        )
        .group_by(ShortUrlTag.tag_id)
    )
    link_agg = {
        int(row[0]): (int(row[1]), int(row[2]))
        for row in (await db.execute(link_agg_stmt)).all()
    }

    # Period clicks & unique visitors per tag
    click_agg_stmt = (
        select(
            ShortUrlTag.tag_id,
            func.count(UrlClick.id),
            func.count(func.distinct(UrlClick.ip_hash)),
        )
        .select_from(ShortUrlTag)
        .join(ShortUrl, ShortUrlTag.short_url_id == ShortUrl.id)
        .join(UrlClick, UrlClick.short_url_id == ShortUrl.id)
        .where(
            ShortUrlTag.tag_id.in_([t.id for t in tags]),
            ShortUrl.user_id == user_id,
            ShortUrl.deleted.is_(False),
            UrlClick.clicked_at >= start_dt,
            UrlClick.clicked_at < end_dt,
        )
        .group_by(ShortUrlTag.tag_id)
    )
    click_agg = {
        int(row[0]): (int(row[1]), int(row[2]))
        for row in (await db.execute(click_agg_stmt)).all()
    }

    items = [
        CampaignSummaryItem(
            id=t.id,
            name=t.name,
            color=t.color,
            link_count=link_agg.get(t.id, (0, 0))[0],
            total_clicks=link_agg.get(t.id, (0, 0))[1],
            period_clicks=click_agg.get(t.id, (0, 0))[0],
            unique_visitors=click_agg.get(t.id, (0, 0))[1],
        ).model_dump(mode=STRING_JSON)
        for t in tags
    ]
    if use_cache and cache_key is not None:
        await cache_set_json(redis_client, cache_key, items, _ANALYTICS_CACHE_TTL_SECONDS)
    return APIResponse(message=MESSAGE_SUCCESS_CAMPAIGNS_FETCHED, data=items)


async def _fetch_campaign_breakdown(
    db: AsyncSession,
    link_ids: list[int],
    column: Any,
    start_dt: datetime,
    end_dt: datetime,
    default_label: str,
    limit: int = 10,
) -> list[BreakdownItem]:
    if not link_ids:
        return []
    stmt = (
        select(column, func.count(UrlClick.id))
        .where(
            UrlClick.short_url_id.in_(link_ids),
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


async def get_campaign_analytics(
    db: AsyncSession,
    user_id: int,
    tag_name: str,
    days: int = 30,
    start_date: date | None = None,
    end_date: date | None = None,
    redis_client: Any = None,
) -> APIResponse:
    """Return combined multi-link analytics for a specific owned campaign tag."""
    norm_name = tag_name.strip().lower()
    start_day, end_day, start_dt, end_dt, span_days, _is_custom = resolve_date_window(
        days, start_date, end_date
    )
    use_cache = redis_client is not None and settings.ENVIRONMENT != "test"
    cache_key: str | None = None
    if use_cache:
        ver = await get_cache_version(redis_client, analytics_user_version_key(user_id))
        cache_key = (
            f"analytics:campaign:{user_id}:{norm_name}:v{ver}:"
            f"{start_day.isoformat()}:{end_day.isoformat()}"
        )
        cached_payload = await cache_get_json(redis_client, cache_key)
        if cached_payload is not None:
            return APIResponse(message=MESSAGE_SUCCESS_CAMPAIGNS_FETCHED, data=cached_payload)

    tag_stmt = select(Tag).where(Tag.user_id == user_id, Tag.name == norm_name)
    tag = (await db.execute(tag_stmt)).scalar_one_or_none()
    if tag is None:
        raise APINotFound(MESSAGE_ERROR_TAG_NOT_FOUND, error_code="TAG_NOT_FOUND")

    links_stmt = (
        select(ShortUrl)
        .join(ShortUrlTag, ShortUrlTag.short_url_id == ShortUrl.id)
        .where(
            ShortUrlTag.tag_id == tag.id,
            ShortUrl.user_id == user_id,
            ShortUrl.deleted.is_(False),
        )
        .order_by(ShortUrl.click_count.desc())
    )
    links = list((await db.execute(links_stmt)).scalars().all())
    link_ids = [lnk.id for lnk in links]
    total_clicks = sum(lnk.click_count for lnk in links)

    period_clicks = 0
    unique_visitors = 0
    counts_by_day: dict[str, tuple[int, ...]] = {}
    top_links: list[CampaignTopLinkItem] = []

    if link_ids:
        period_row = (
            await db.execute(
                select(func.count(UrlClick.id), func.count(func.distinct(UrlClick.ip_hash))).where(
                    UrlClick.short_url_id.in_(link_ids),
                    UrlClick.clicked_at >= start_dt,
                    UrlClick.clicked_at < end_dt,
                )
            )
        ).one()
        period_clicks = int(period_row[0] or 0)
        unique_visitors = int(period_row[1] or 0)

        day_expr = _day_bucket_expr(db)
        series_rows = (
            await db.execute(
                select(
                    day_expr.label("day"),
                    func.count(UrlClick.id),
                    func.count(func.distinct(UrlClick.ip_hash)),
                    func.count(case((UrlClick.source == "qr", 1))),
                    func.count(case((UrlClick.source == "direct", 1))),
                )
                .where(
                    UrlClick.short_url_id.in_(link_ids),
                    UrlClick.clicked_at >= start_dt,
                    UrlClick.clicked_at < end_dt,
                )
                .group_by(day_expr)
            )
        ).all()
        counts_by_day = {
            str(r[0])[:10]: (int(r[1]), int(r[2]), int(r[3] or 0), int(r[4] or 0))
            for r in series_rows
            if r[0] is not None
        }

        per_link_rows = (
            await db.execute(
                select(UrlClick.short_url_id, func.count(UrlClick.id))
                .where(
                    UrlClick.short_url_id.in_(link_ids),
                    UrlClick.clicked_at >= start_dt,
                    UrlClick.clicked_at < end_dt,
                )
                .group_by(UrlClick.short_url_id)
            )
        ).all()
        period_by_link = {int(r[0]): int(r[1]) for r in per_link_rows}
        base_url = settings.SHORT_BASE_URL.rstrip("/")
        top_links = sorted(
            [
                CampaignTopLinkItem(
                    id=lnk.id,
                    short_code=lnk.short_code,
                    short_url=f"{base_url}/{lnk.short_code}",
                    title=lnk.title,
                    period_clicks=period_by_link.get(lnk.id, 0),
                    total_clicks=lnk.click_count,
                )
                for lnk in links
            ],
            key=lambda x: (x.period_clicks, x.total_clicks),
            reverse=True,
        )[:10]

    top_referrers = await _fetch_campaign_breakdown(
        db, link_ids, UrlClick.referrer_domain, start_dt, end_dt, "Direct"
    )
    browsers = await _fetch_campaign_breakdown(
        db, link_ids, UrlClick.browser, start_dt, end_dt, "Unknown"
    )
    operating_systems = await _fetch_campaign_breakdown(
        db, link_ids, UrlClick.os, start_dt, end_dt, "Unknown"
    )
    devices = await _fetch_campaign_breakdown(
        db, link_ids, UrlClick.device_type, start_dt, end_dt, "Other"
    )
    countries = await _fetch_campaign_breakdown(
        db, link_ids, UrlClick.country, start_dt, end_dt, "Unknown"
    )
    raw_sources = await _fetch_campaign_breakdown(
        db, link_ids, UrlClick.source, start_dt, end_dt, "direct"
    )
    sources = [
        BreakdownItem(
            label="QR Scan" if item.label.lower() == "qr" else "Direct",
            count=item.count,
        )
        for item in raw_sources
    ]

    payload = CampaignAnalyticsResponse(
        tag_id=tag.id,
        name=tag.name,
        color=tag.color,
        link_count=len(links),
        total_clicks=total_clicks,
        period_clicks=period_clicks,
        unique_visitors=unique_visitors,
        days=span_days,
        start_date=start_day.isoformat(),
        end_date=end_day.isoformat(),
        daily_series=fill_daily_series(start_day, end_day, counts_by_day),
        top_referrers=top_referrers,
        browsers=browsers,
        operating_systems=operating_systems,
        devices=devices,
        countries=countries,
        sources=sources,
        top_links=top_links,
    )
    dumped = payload.model_dump(mode=STRING_JSON)
    if use_cache and cache_key is not None:
        await cache_set_json(redis_client, cache_key, dumped, _ANALYTICS_CACHE_TTL_SECONDS)
    return APIResponse(
        message=MESSAGE_SUCCESS_CAMPAIGNS_FETCHED,
        data=dumped,
    )
