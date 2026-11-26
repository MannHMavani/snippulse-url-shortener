"""Admin moderation, blocklist management, and threat scanner services."""

from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from apps.admin.helpers import host_matches_domain, normalize_domain
from apps.admin.schemas import (
    AddBlockedDomainRequest,
    AddBlockedDomainResponse,
    AdminAbuseReportItem,
    AdminOverviewResponse,
    BlockedDomainItem,
    ModerateReportRequest,
    ModerateReportResponse,
    PaginatedAbuseReportsResponse,
    PaginatedBlockedDomainsResponse,
    SafetyScanRequest,
    SafetyScanResponse,
)
from apps.analytics.services import invalidate_user_analytics_cache
from apps.links.helpers import link_cache_key
from core.config import settings
from core.constants.messages.validation_errors.admin import (
    MESSAGE_ERROR_DOMAIN_ALREADY_BLOCKED,
    MESSAGE_ERROR_DOMAIN_NOT_FOUND,
    MESSAGE_ERROR_REPORT_NOT_FOUND,
    MESSAGE_ERROR_SCAN_TARGET_REQUIRED,
)
from core.constants.messages.validation_errors.links import MESSAGE_ERROR_URL_INVALID
from core.helpers.base import utc_now
from core.helpers.url_validator import BLOCKED_DOMAINS_CACHE_KEY, inspect_url_reputation
from core.logging_config import Log
from core.models import AbuseReport, BlockedDomain, CustomDomain, ShortUrl, User
from core.redis import cache_delete_key
from core.response import APIBadRequest, APINotFound


async def get_admin_overview(db: AsyncSession) -> AdminOverviewResponse:
    """Return system-wide abuse triage and threat protection metrics."""
    stmt = select(AbuseReport.status, func.count(AbuseReport.id)).group_by(AbuseReport.status)
    rows = (await db.execute(stmt)).all()
    counts = {r[0]: r[1] for r in rows}

    dom_count = (await db.execute(select(func.count(BlockedDomain.id)))).scalar_one() or 0
    sb_configured = bool(settings.SAFE_BROWSING_API_KEY.strip())

    return AdminOverviewResponse(
        open_reports=counts.get("open", 0),
        resolved_reports=counts.get("resolved", 0),
        dismissed_reports=counts.get("dismissed", 0),
        blocked_domains_count=dom_count,
        safe_browsing_configured=sb_configured,
    )


async def list_abuse_reports(
    db: AsyncSession,
    status: str = "open",
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> PaginatedAbuseReportsResponse:
    """Return paginated abuse reports joined with link details and sibling counts."""
    limit = max(1, min(limit, 100))
    offset = max(0, offset)

    sibling_ar = aliased(AbuseReport)
    sibling_subq = (
        select(func.count(sibling_ar.id))
        .where(
            sibling_ar.short_code == AbuseReport.short_code,
            sibling_ar.status == "open",
        )
        .correlate(AbuseReport)
        .scalar_subquery()
    )

    stmt = (
        select(
            AbuseReport,
            User.email.label("reviewer_email"),
            ShortUrl.original_url.label("link_original_url"),
            ShortUrl.is_active.label("link_is_active"),
            ShortUrl.deleted.label("link_deleted"),
            ShortUrl.click_count.label("link_click_count"),
            sibling_subq.label("open_sibling_count"),
        )
        .outerjoin(User, AbuseReport.reviewed_by_id == User.id)
        .outerjoin(
            ShortUrl,
            (AbuseReport.short_code == ShortUrl.short_code) & (ShortUrl.deleted.is_not(True)),
        )
    )

    count_stmt = select(func.count(AbuseReport.id)).select_from(AbuseReport)

    if status and status.lower() != "all":
        stmt = stmt.where(AbuseReport.status == status.lower())
        count_stmt = count_stmt.where(AbuseReport.status == status.lower())

    if search and search.strip():
        term = f"%{search.strip()}%"
        search_filter = or_(
            AbuseReport.short_code.ilike(term),
            AbuseReport.reason.ilike(term),
            AbuseReport.details.ilike(term),
        )
        stmt = stmt.where(search_filter)
        count_stmt = count_stmt.where(search_filter)

    total = (await db.execute(count_stmt)).scalar_one() or 0

    stmt = stmt.order_by(AbuseReport.created_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(stmt)).all()

    items: list[AdminAbuseReportItem] = []
    for row in rows:
        report: AbuseReport = row[0]
        items.append(
            AdminAbuseReportItem(
                id=report.id,
                short_code=report.short_code,
                short_url_id=report.short_url_id,
                reason=report.reason,
                details=report.details,
                status=report.status,
                reporter_ip_hash=report.reporter_ip_hash,
                reviewed_by_id=report.reviewed_by_id,
                reviewed_by_email=row[1],
                reviewed_at=report.reviewed_at,
                resolution_note=report.resolution_note,
                created_at=report.created_at,
                link_original_url=row[2],
                link_is_active=row[3],
                link_deleted=row[4],
                link_click_count=row[5],
                open_sibling_count=row[6] or 0,
            )
        )

    return PaginatedAbuseReportsResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


async def moderate_abuse_report(
    db: AsyncSession,
    redis_client: Any,
    report_id: int,
    payload: ModerateReportRequest,
    admin_user: User,
) -> ModerateReportResponse:
    """Apply moderation action, resolve sibling open reports, and evict Redis caches."""
    report_stmt = select(AbuseReport).where(AbuseReport.id == report_id)
    report = (await db.execute(report_stmt)).scalar_one_or_none()
    if report is None:
        raise APINotFound(MESSAGE_ERROR_REPORT_NOT_FOUND, error_code="REPORT_NOT_FOUND")

    link_stmt = select(ShortUrl).where(
        ShortUrl.short_code == report.short_code,
        ShortUrl.deleted.is_not(True),
    )
    link = (await db.execute(link_stmt)).scalar_one_or_none()

    target_status = "resolved"
    link_status: str | None = None
    now_dt = utc_now()

    if payload.action == "pause_and_resolve":
        target_status = "resolved"
        if link is not None:
            link.is_active = False
            link.updated_at = now_dt
            link_status = "paused"
            await cache_delete_key(redis_client, link_cache_key(link.short_code))
            if link.user_id:
                await invalidate_user_analytics_cache(redis_client, link.user_id)
    elif payload.action == "delete_and_block":
        target_status = "resolved"
        if link is not None:
            link.deleted = True
            link.is_active = False
            link.updated_at = now_dt
            link_status = "deleted_and_blocked"
            await cache_delete_key(redis_client, link_cache_key(link.short_code))
            if link.user_id:
                await invalidate_user_analytics_cache(redis_client, link.user_id)

            # Auto-block domain
            try:
                parsed = urlsplit(link.original_url)
                if parsed.hostname:
                    norm_domain = normalize_domain(parsed.hostname)
                    chk = select(BlockedDomain.id).where(BlockedDomain.domain == norm_domain)
                    if (await db.execute(chk)).scalar_one_or_none() is None:
                        new_blocked = BlockedDomain(
                            domain=norm_domain,
                            reason=f"Auto-blocked via report #{report.id} ({report.reason})",
                            created_at=now_dt,
                        )
                        db.add(new_blocked)
                        await cache_delete_key(redis_client, BLOCKED_DOMAINS_CACHE_KEY)
            except Exception as exc:
                Log.warning("Could not auto-block domain", extra={"error": str(exc)})
    elif payload.action == "dismiss":
        target_status = "dismissed"
        link_status = "unchanged"

    # Bulk update all open reports for this short_code
    update_stmt = (
        update(AbuseReport)
        .where(
            AbuseReport.short_code == report.short_code,
            AbuseReport.status == "open",
        )
        .values(
            status=target_status,
            reviewed_by_id=admin_user.id,
            reviewed_at=now_dt,
            resolution_note=payload.resolution_note,
        )
    )
    result = await db.execute(update_stmt)
    resolved_count = result.rowcount

    # If the target report was not 'open', update it directly
    if report.status != "open":
        report.status = target_status
        report.reviewed_by_id = admin_user.id
        report.reviewed_at = now_dt
        report.resolution_note = payload.resolution_note
        resolved_count = max(resolved_count, 1)

    await db.commit()

    return ModerateReportResponse(
        report_id=report.id,
        short_code=report.short_code,
        action_taken=payload.action,
        resolved_sibling_count=resolved_count,
        link_status=link_status,
    )


async def list_blocked_domains(
    db: AsyncSession,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> PaginatedBlockedDomainsResponse:
    """Return paginated blocked domains list with optional search."""
    limit = max(1, min(limit, 100))
    offset = max(0, offset)

    stmt = select(BlockedDomain)
    count_stmt = select(func.count(BlockedDomain.id))

    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        cond = or_(
            BlockedDomain.domain.ilike(term),
            BlockedDomain.reason.ilike(term),
        )
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total = (await db.execute(count_stmt)).scalar_one() or 0
    stmt = stmt.order_by(BlockedDomain.created_at.desc()).limit(limit).offset(offset)
    items = (await db.execute(stmt)).scalars().all()

    return PaginatedBlockedDomainsResponse(
        items=[BlockedDomainItem.model_validate(b) for b in items],
        total=total,
        limit=limit,
        offset=offset,
    )


async def add_blocked_domain(
    db: AsyncSession,
    redis_client: Any,
    payload: AddBlockedDomainRequest,
) -> AddBlockedDomainResponse:
    """Add a domain pattern to the blocklist with optional retroactive link pausing."""
    domain = normalize_domain(payload.domain)

    chk = select(BlockedDomain).where(BlockedDomain.domain == domain)
    if (await db.execute(chk)).scalar_one_or_none() is not None:
        raise APIBadRequest(
            MESSAGE_ERROR_DOMAIN_ALREADY_BLOCKED,
            error_code="DOMAIN_ALREADY_BLOCKED",
        )

    now_dt = utc_now()
    blocked = BlockedDomain(domain=domain, reason=payload.reason, created_at=now_dt)
    db.add(blocked)
    await db.flush()

    paused_count = 0
    if payload.pause_existing_links:
        links_stmt = select(ShortUrl).where(
            ShortUrl.deleted.is_not(True),
            ShortUrl.is_active.is_(True),
        )
        active_links = (await db.execute(links_stmt)).scalars().all()
        for link in active_links:
            try:
                parsed = urlsplit(link.original_url)
                if parsed.hostname and host_matches_domain(parsed.hostname, domain):
                    link.is_active = False
                    link.updated_at = now_dt
                    paused_count += 1
                    await cache_delete_key(
                        redis_client,
                        link_cache_key(link.short_code, domain_id=link.domain_id),
                    )
                    if link.user_id:
                        await invalidate_user_analytics_cache(redis_client, link.user_id)
            except Exception as exc:
                Log.warning(
                    "Could not check link host for domain block",
                    extra={"link_id": link.id, "error": str(exc)},
                )
                continue

        # Also deactivate any matching CustomDomain entries and evict host cache
        domains_stmt = select(CustomDomain).where(CustomDomain.deleted.is_not(True))
        custom_domains = (await db.execute(domains_stmt)).scalars().all()
        for cd in custom_domains:
            if host_matches_domain(cd.domain, domain):
                cd.is_active = False
                cd.updated_at = now_dt
                await cache_delete_key(redis_client, f"domain:{cd.domain}")

    await db.commit()
    await cache_delete_key(redis_client, BLOCKED_DOMAINS_CACHE_KEY)

    return AddBlockedDomainResponse(
        domain=BlockedDomainItem.model_validate(blocked),
        paused_links_count=paused_count,
    )


async def remove_blocked_domain(
    db: AsyncSession,
    domain_id: int,
    redis_client: Any = None,
) -> None:
    """Remove a blocked domain record by ID."""
    stmt = select(BlockedDomain).where(BlockedDomain.id == domain_id)
    blocked = (await db.execute(stmt)).scalar_one_or_none()
    if blocked is None:
        raise APINotFound(MESSAGE_ERROR_DOMAIN_NOT_FOUND, error_code="DOMAIN_NOT_FOUND")

    await db.delete(blocked)
    await db.commit()
    await cache_delete_key(redis_client, BLOCKED_DOMAINS_CACHE_KEY)


async def run_safety_scan(
    db: AsyncSession,
    redis_client: Any,
    payload: SafetyScanRequest,
) -> SafetyScanResponse:
    """Inspect a URL or report target URL against all safety filters."""
    target_url: str | None = None

    if payload.url and payload.url.strip():
        target_url = payload.url.strip()
    elif payload.report_id is not None:
        rep_stmt = select(AbuseReport).where(AbuseReport.id == payload.report_id)
        report = (await db.execute(rep_stmt)).scalar_one_or_none()
        if report is None:
            raise APINotFound(MESSAGE_ERROR_REPORT_NOT_FOUND, error_code="REPORT_NOT_FOUND")

        link_stmt = select(ShortUrl.original_url).where(
            ShortUrl.short_code == report.short_code,
            ShortUrl.deleted.is_not(True),
        )
        orig = (await db.execute(link_stmt)).scalar_one_or_none()
        if not orig:
            raise APIBadRequest(
                MESSAGE_ERROR_SCAN_TARGET_REQUIRED,
                error_code="TARGET_URL_MISSING",
            )
        target_url = orig
    else:
        raise APIBadRequest(
            MESSAGE_ERROR_SCAN_TARGET_REQUIRED,
            error_code="SCAN_TARGET_REQUIRED",
        )

    try:
        parsed = urlsplit(target_url)
    except ValueError as exc:
        raise APIBadRequest(MESSAGE_ERROR_URL_INVALID, error_code="INVALID_URL") from exc

    if not parsed.scheme or parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise APIBadRequest(MESSAGE_ERROR_URL_INVALID, error_code="INVALID_URL")

    host = parsed.hostname.rstrip(".").lower()

    result = await inspect_url_reputation(
        normalized_url=target_url,
        host=host,
        db=db,
        redis_client=redis_client,
        bypass_cache=payload.bypass_cache,
    )

    return SafetyScanResponse(
        target_url=target_url,
        host=host,
        safe=result.safe,
        blocked_by=result.blocked_by,
        matched_domain=result.matched_domain,
        threat_types=result.threat_types,
        safe_browsing_configured=result.safe_browsing_configured,
        safe_browsing_status=result.safe_browsing_status,
        details=result.details,
    )
