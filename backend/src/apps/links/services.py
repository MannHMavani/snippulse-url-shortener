"""Link CRUD, claiming, CSV export, QR Studio, abuse reports, and redirect services."""

import re
import secrets
from datetime import datetime
from typing import Any

from fastapi import BackgroundTasks, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from apps.analytics.helpers import render_csv_bytes
from apps.analytics.services import invalidate_user_analytics_cache, record_click
from apps.analytics.stream_buffer import enqueue_click_event, publish_live_click
from apps.domains.helpers import custom_domain_cache_key, is_primary_host
from apps.links.helpers import (
    build_short_url,
    compute_cache_ttl,
    generate_qr_bytes,
    link_cache_key,
    negative_cache_key,
    serialize_short_url,
)
from apps.links.schemas import (
    AbuseReportRequest,
    BulkLinksRequest,
    ClaimLinksRequest,
    CreateLinkRequest,
    LinkStatusFilter,
    PaginatedLinksResponse,
    PublicLinkCreatedResponse,
    QrEccLevel,
    QrFormat,
    UpdateLinkRequest,
)
from core.config import settings
from core.constants.messages.server_errors.links import MESSAGE_SERVER_SHORTCODE_EXHAUSTED
from core.constants.messages.success.links import (
    MESSAGE_SUCCESS_ABUSE_REPORTED,
    MESSAGE_SUCCESS_LINK_CREATED,
    MESSAGE_SUCCESS_LINK_DELETED,
    MESSAGE_SUCCESS_LINK_FETCHED,
    MESSAGE_SUCCESS_LINK_UPDATED,
    MESSAGE_SUCCESS_LINKS_BULK_UPDATED,
    MESSAGE_SUCCESS_LINKS_CLAIMED,
    MESSAGE_SUCCESS_LINKS_FETCHED,
)
from core.constants.messages.validation_errors.links import (
    MESSAGE_ERROR_ALIAS_AUTH_REQUIRED,
    MESSAGE_ERROR_ALIAS_TAKEN,
    MESSAGE_ERROR_CLAIM_INVALID,
    MESSAGE_ERROR_EXPIRATION_PAST,
    MESSAGE_ERROR_LINK_EXPIRED,
    MESSAGE_ERROR_LINK_LIMIT_REACHED,
    MESSAGE_ERROR_LINK_NOT_FOUND,
    MESSAGE_ERROR_LINK_PAUSED,
    MESSAGE_ERROR_LINK_SCHEDULED,
    MESSAGE_ERROR_SCHEDULE_INVALID,
    MESSAGE_ERROR_TURNSTILE_FAILED,
)
from core.constants.reserved_slugs import RESERVED_SLUGS, STRING_JSON
from core.helpers.base import ensure_utc, extract_client_ip, extract_request_host, utc_now
from core.helpers.security import hash_ip, sha256_hex
from core.helpers.shortcode import generate_short_code, normalize_and_validate_alias
from core.helpers.turnstile import verify_turnstile_token
from core.helpers.url_validator import validate_and_normalize_url
from core.logging_config import Log
from core.models import AbuseReport, CustomDomain, ShortUrl, User
from core.redis import cache_delete_key, cache_get_json, cache_get_many_json, cache_set_json
from core.response import (
    APIBadRequest,
    APIConflict,
    APIForbidden,
    APIGone,
    APIInternalServerError,
    APINotFound,
    APIResponse,
)

MAX_SHORTCODE_ATTEMPTS = 5
_SHORT_CODE_SYNTAX = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _escape_like(term: str) -> str:
    """Escape SQL LIKE/ILIKE wildcards to avoid unintended pattern matching."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def _get_owned_link_or_404(
    db: AsyncSession,
    link_id: int,
    user_id: int,
) -> ShortUrl:
    """Fetch a non-deleted ShortUrl strictly scoped to the owning user_id."""
    stmt = select(ShortUrl).where(
        ShortUrl.id == link_id,
        ShortUrl.user_id == user_id,
        ShortUrl.deleted.is_(False),
    )
    link = (await db.execute(stmt)).scalar_one_or_none()
    if link is None:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")
    return link


def _validate_schedule_window(
    activates_at: datetime | None,
    expires_at: datetime | None,
    *,
    require_future_expiry: bool = True,
) -> tuple[datetime | None, datetime | None]:
    act = ensure_utc(activates_at)
    exp = ensure_utc(expires_at)
    if exp is not None and require_future_expiry and exp <= utc_now():
        raise APIBadRequest(MESSAGE_ERROR_EXPIRATION_PAST, error_code="EXPIRATION_IN_PAST")
    if act is not None and exp is not None and exp <= act:
        raise APIBadRequest(MESSAGE_ERROR_SCHEDULE_INVALID, error_code="INVALID_SCHEDULE_WINDOW")
    return act, exp


async def create_short_link(
    db: AsyncSession,
    redis_client: Any,
    payload: CreateLinkRequest,
    current_user: User | None,
    client_ip: str,
) -> APIResponse:
    """Validate URL + reputation, enforce alias/bot policies, and persist a new short link."""
    if current_user is None:
        if payload.domain_id is not None:
            raise APIForbidden(
                "Custom domains require an authenticated account",
                error_code="CUSTOM_DOMAIN_AUTH_REQUIRED",
            )
        if payload.custom_alias is not None:
            raise APIForbidden(
                MESSAGE_ERROR_ALIAS_AUTH_REQUIRED,
                error_code="ALIAS_AUTH_REQUIRED",
            )
        turnstile_ok = await verify_turnstile_token(payload.turnstile_token, client_ip)
        if not turnstile_ok:
            raise APIBadRequest(MESSAGE_ERROR_TURNSTILE_FAILED, error_code="TURNSTILE_FAILED")

    domain_name: str | None = None
    if payload.domain_id is not None and current_user is not None:
        domain_stmt = select(CustomDomain).where(
            CustomDomain.id == payload.domain_id,
            CustomDomain.user_id == current_user.id,
            CustomDomain.is_verified.is_(True),
            CustomDomain.is_active.is_(True),
            CustomDomain.deleted.is_not(True),
        )
        cd_row = (await db.execute(domain_stmt)).scalar_one_or_none()
        if cd_row is None:
            raise APIBadRequest(
                "Selected custom domain is not active or verified",
                error_code="INVALID_CUSTOM_DOMAIN",
            )
        domain_name = cd_row.domain

    normalized_url = await validate_and_normalize_url(
        payload.original_url,
        db=db,
        redis_client=redis_client,
    )
    activates_at, expires_at = _validate_schedule_window(
        payload.activates_at,
        payload.expires_at,
        require_future_expiry=True,
    )

    raw_claim_token: str | None = None
    claim_token_hash: str | None = None
    if current_user is None:
        raw_claim_token = secrets.token_urlsafe(24)
        claim_token_hash = sha256_hex(raw_claim_token)

    if payload.custom_alias is not None:
        alias = normalize_and_validate_alias(payload.custom_alias)
        domain_cond = (
            ShortUrl.domain_id == payload.domain_id
            if payload.domain_id is not None
            else ShortUrl.domain_id.is_(None)
        )
        chk_alias = select(ShortUrl.id).where(
            ShortUrl.short_code == alias,
            domain_cond,
            ShortUrl.deleted.is_(False),
        )
        if (await db.execute(chk_alias)).scalar_one_or_none() is not None:
            raise APIConflict(MESSAGE_ERROR_ALIAS_TAKEN, error_code="ALIAS_ALREADY_EXISTS")

        link = ShortUrl(
            short_code=alias,
            domain_id=payload.domain_id,
            original_url=normalized_url,
            title=payload.title,
            is_custom_alias=True,
            user_id=current_user.id if current_user else None,
            is_active=True,
            activates_at=activates_at,
            expires_at=expires_at,
            max_clicks=payload.max_clicks,
            claim_token_hash=claim_token_hash,
        )
        db.add(link)
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise APIConflict(MESSAGE_ERROR_ALIAS_TAKEN, error_code="ALIAS_ALREADY_EXISTS") from exc
    else:
        link = None
        for _ in range(MAX_SHORTCODE_ATTEMPTS):
            candidate = generate_short_code()
            if candidate.lower() in RESERVED_SLUGS:
                continue

            attempt = ShortUrl(
                short_code=candidate,
                domain_id=payload.domain_id,
                original_url=normalized_url,
                title=payload.title if current_user else None,
                is_custom_alias=False,
                user_id=current_user.id if current_user else None,
                is_active=True,
                activates_at=activates_at,
                expires_at=expires_at,
                max_clicks=payload.max_clicks,
                claim_token_hash=claim_token_hash,
            )
            db.add(attempt)
            try:
                await db.commit()
                link = attempt
                break
            except IntegrityError:
                await db.rollback()

        if link is None:
            raise APIInternalServerError(
                MESSAGE_SERVER_SHORTCODE_EXHAUSTED,
                error_code="SHORTCODE_EXHAUSTED",
            )

    await cache_delete_key(
        redis_client,
        negative_cache_key(link.short_code, domain_id=link.domain_id),
    )
    if current_user is not None:
        await invalidate_user_analytics_cache(redis_client, current_user.id)
    Log.info(
        "Short link created",
        extra={
            "short_code": link.short_code,
            "authenticated": current_user is not None,
            "domain_id": link.domain_id,
        },
    )

    response_model = PublicLinkCreatedResponse(
        id=link.id if current_user is not None else None,
        short_code=link.short_code,
        domain_id=link.domain_id,
        domain=domain_name,
        short_url=build_short_url(link.short_code, custom_domain=domain_name),
        original_url=link.original_url,
        title=link.title,
        is_custom_alias=link.is_custom_alias,
        activates_at=link.activates_at,
        expires_at=link.expires_at,
        max_clicks=link.max_clicks,
        claim_token=raw_claim_token,
        created_at=link.created_at,
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_LINK_CREATED,
        data=response_model.model_dump(mode=STRING_JSON),
        status_code=201,
    )


async def list_user_links(
    db: AsyncSession,
    user_id: int,
    limit: int = 20,
    offset: int = 0,
    search: str | None = None,
    status_filter: LinkStatusFilter = "all",
) -> APIResponse:
    """List paginated links strictly owned by user_id with optional filtering."""
    now = utc_now()
    filters: list[Any] = [ShortUrl.user_id == user_id, ShortUrl.deleted.is_(False)]

    if search and search.strip():
        escaped = f"%{_escape_like(search.strip())}%"
        filters.append(
            or_(
                ShortUrl.short_code.ilike(escaped, escape="\\"),
                ShortUrl.original_url.ilike(escaped, escape="\\"),
                ShortUrl.title.ilike(escaped, escape="\\"),
            )
        )

    if status_filter == "active":
        filters.extend(
            [
                ShortUrl.is_active.is_(True),
                or_(ShortUrl.activates_at.is_(None), ShortUrl.activates_at <= now),
                or_(ShortUrl.expires_at.is_(None), ShortUrl.expires_at > now),
                or_(ShortUrl.max_clicks.is_(None), ShortUrl.click_count < ShortUrl.max_clicks),
            ]
        )
    elif status_filter == "paused":
        filters.append(ShortUrl.is_active.is_(False))
    elif status_filter == "scheduled":
        filters.extend(
            [
                ShortUrl.is_active.is_(True),
                ShortUrl.activates_at.is_not(None),
                ShortUrl.activates_at > now,
            ]
        )
    elif status_filter == "expired":
        filters.append(
            or_(
                (ShortUrl.expires_at.is_not(None)) & (ShortUrl.expires_at <= now),
                (ShortUrl.max_clicks.is_not(None)) & (ShortUrl.click_count >= ShortUrl.max_clicks),
            )
        )

    total_col = func.count(ShortUrl.id).over().label("_total_count")
    list_stmt = (
        select(ShortUrl, CustomDomain.domain, total_col)
        .outerjoin(
            CustomDomain,
            (ShortUrl.domain_id == CustomDomain.id) & (CustomDomain.deleted.is_(False)),
        )
        .where(*filters)
        .order_by(ShortUrl.created_at.desc(), ShortUrl.id.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(list_stmt)).all()
    if rows:
        total = int(rows[0][2] or 0)
    elif offset == 0:
        total = 0
    else:
        count_stmt = select(func.count(ShortUrl.id)).where(*filters)
        total = int((await db.execute(count_stmt)).scalar_one() or 0)

    payload = PaginatedLinksResponse(
        items=[serialize_short_url(row[0], domain_name=row[1]) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_LINKS_FETCHED,
        data=payload.model_dump(mode=STRING_JSON),
    )


async def export_user_links_csv(db: AsyncSession, user_id: int) -> Response:
    """Export all non-deleted links owned by user_id as formula-injection-safe CSV."""
    stmt = (
        select(ShortUrl)
        .where(ShortUrl.user_id == user_id, ShortUrl.deleted.is_not(True))
        .order_by(ShortUrl.created_at.desc(), ShortUrl.id.desc())
        .limit(5000)
    )
    links = (await db.execute(stmt)).scalars().all()
    headers = [
        "short_code",
        "short_url",
        "original_url",
        "title",
        "is_active",
        "click_count",
        "max_clicks",
        "activates_at",
        "expires_at",
        "created_at",
    ]
    rows = [
        [
            link.short_code,
            build_short_url(link.short_code),
            link.original_url,
            link.title or "",
            link.is_active,
            link.click_count,
            link.max_clicks if link.max_clicks is not None else "",
            link.activates_at.isoformat() if link.activates_at else "",
            link.expires_at.isoformat() if link.expires_at else "",
            link.created_at.isoformat(),
        ]
        for link in links
    ]
    csv_bytes = render_csv_bytes(headers, rows)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="snippulse-links.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


async def get_user_link(db: AsyncSession, link_id: int, user_id: int) -> APIResponse:
    """Fetch a single short link owned by user_id."""
    stmt = (
        select(ShortUrl, CustomDomain.domain)
        .outerjoin(
            CustomDomain,
            (ShortUrl.domain_id == CustomDomain.id) & (CustomDomain.deleted.is_not(True)),
        )
        .where(
            ShortUrl.id == link_id,
            ShortUrl.user_id == user_id,
            ShortUrl.deleted.is_not(True),
        )
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")
    link, domain_name = row
    return APIResponse(
        message=MESSAGE_SUCCESS_LINK_FETCHED,
        data=serialize_short_url(link, domain_name=domain_name).model_dump(mode=STRING_JSON),
    )


async def update_user_link(
    db: AsyncSession,
    redis_client: Any,
    link_id: int,
    user_id: int,
    payload: UpdateLinkRequest,
) -> APIResponse:
    """Update an owned link, re-validating destination URLs and invalidating cache."""
    link = await _get_owned_link_or_404(db, link_id, user_id)

    if payload.original_url is not None:
        link.original_url = await validate_and_normalize_url(
            payload.original_url,
            db=db,
            redis_client=redis_client,
        )

    if "title" in payload.model_fields_set:
        link.title = payload.title

    if payload.is_active is not None:
        link.is_active = payload.is_active

    next_activates = (
        None
        if payload.clear_activates_at
        else (payload.activates_at if payload.activates_at is not None else link.activates_at)
    )
    next_expires = (
        None
        if payload.clear_expires_at
        else (payload.expires_at if payload.expires_at is not None else link.expires_at)
    )
    act, exp = _validate_schedule_window(
        next_activates,
        next_expires,
        require_future_expiry=payload.expires_at is not None and not payload.clear_expires_at,
    )
    link.activates_at = act
    link.expires_at = exp

    if payload.clear_max_clicks:
        link.max_clicks = None
    elif payload.max_clicks is not None:
        link.max_clicks = payload.max_clicks

    db.add(link)
    await db.commit()
    await db.refresh(link)

    await cache_delete_key(redis_client, link_cache_key(link.short_code, domain_id=link.domain_id))
    await invalidate_user_analytics_cache(redis_client, user_id)
    domain_name: str | None = None
    if link.domain_id:
        dom_stmt = select(CustomDomain.domain).where(CustomDomain.id == link.domain_id)
        domain_name = (await db.execute(dom_stmt)).scalar_one_or_none()

    Log.info("Short link updated", extra={"link_id": link.id, "short_code": link.short_code})

    return APIResponse(
        message=MESSAGE_SUCCESS_LINK_UPDATED,
        data=serialize_short_url(link, domain_name=domain_name).model_dump(mode=STRING_JSON),
    )


async def delete_user_link(
    db: AsyncSession,
    redis_client: Any,
    link_id: int,
    user_id: int,
) -> APIResponse:
    """Soft-delete an owned short link and evict it from Redis cache."""
    link = await _get_owned_link_or_404(db, link_id, user_id)
    link.deleted = True
    link.is_active = False
    db.add(link)
    await db.commit()

    await cache_delete_key(redis_client, link_cache_key(link.short_code, domain_id=link.domain_id))
    await invalidate_user_analytics_cache(redis_client, user_id)
    Log.info("Short link deleted", extra={"link_id": link.id, "short_code": link.short_code})

    return APIResponse(message=MESSAGE_SUCCESS_LINK_DELETED, data=None)


_BULK_ACTION_UPDATES: dict[str, dict[str, bool]] = {
    "pause": {"is_active": False},
    "resume": {"is_active": True},
    "delete": {"deleted": True, "is_active": False},
}


async def bulk_update_user_links(
    db: AsyncSession,
    redis_client: Any,
    user_id: int,
    payload: BulkLinksRequest,
) -> APIResponse:
    """Apply atomic bulk pause, resume, or soft-delete strictly scoped to owned links."""
    values = _BULK_ACTION_UPDATES[payload.action]
    stmt = (
        update(ShortUrl)
        .where(
            ShortUrl.id.in_(payload.link_ids),
            ShortUrl.user_id == user_id,
            ShortUrl.deleted.is_not(True),
        )
        .values(**values)
        .returning(ShortUrl.short_code, ShortUrl.domain_id)
    )
    affected_rows = list((await db.execute(stmt)).all())
    await db.commit()

    for code, did in affected_rows:
        await cache_delete_key(redis_client, link_cache_key(code, domain_id=did))
    await invalidate_user_analytics_cache(redis_client, user_id)

    Log.info(
        "Bulk link action applied",
        extra={"user_id": user_id, "action": payload.action, "updated_count": len(affected_rows)},
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_LINKS_BULK_UPDATED,
        data={"action": payload.action, "updated_count": len(affected_rows)},
    )


async def claim_anonymous_links(
    db: AsyncSession,
    user_id: int,
    payload: ClaimLinksRequest,
    redis_client: Any = None,
) -> APIResponse:
    """Transfer ownership of unclaimed anonymous links matching single-use claim tokens."""
    codes = [item.short_code.strip() for item in payload.claims]
    stmt = select(ShortUrl).where(
        ShortUrl.short_code.in_(codes),
        ShortUrl.user_id.is_(None),
        ShortUrl.deleted.is_(False),
        ShortUrl.claim_token_hash.is_not(None),
    )
    candidates = {row.short_code: row for row in (await db.execute(stmt)).scalars().all()}

    claimed_codes: list[str] = []
    for item in payload.claims:
        link = candidates.get(item.short_code.strip())
        if link is None or link.claim_token_hash != sha256_hex(item.claim_token.strip()):
            continue
        link.user_id = user_id
        link.claim_token_hash = None
        db.add(link)
        claimed_codes.append(link.short_code)

    if not claimed_codes:
        raise APIBadRequest(MESSAGE_ERROR_CLAIM_INVALID, error_code="NO_LINKS_CLAIMED")

    await db.commit()
    await invalidate_user_analytics_cache(redis_client, user_id)
    Log.info("Claimed anonymous links", extra={"user_id": user_id, "count": len(claimed_codes)})
    return APIResponse(
        message=MESSAGE_SUCCESS_LINKS_CLAIMED,
        data={"claimed_count": len(claimed_codes), "claimed_codes": claimed_codes},
    )


async def submit_abuse_report(
    db: AsyncSession,
    payload: AbuseReportRequest,
    client_ip: str,
) -> APIResponse:
    """Record a public abuse/phishing report against a short code."""
    code = payload.short_code.strip()
    link_stmt = select(ShortUrl.id).where(
        ShortUrl.short_code == code,
        ShortUrl.deleted.is_not(True),
    )
    short_url_id = (await db.execute(link_stmt)).scalar_one_or_none()

    report = AbuseReport(
        short_url_id=short_url_id,
        short_code=code,
        reason=payload.reason,
        details=payload.details,
        reporter_ip_hash=hash_ip(client_ip),
        status="open",
    )
    db.add(report)
    await db.commit()
    Log.warning("Abuse report submitted", extra={"short_code": code, "reason": payload.reason})
    return APIResponse(
        message=MESSAGE_SUCCESS_ABUSE_REPORTED,
        data={"reported": True},
        status_code=201,
    )


def _qr_file_response(
    short_code: str,
    fmt: QrFormat,
    *,
    size: int = 10,
    fg_color: str = "#0F172A",
    bg_color: str = "#FFFFFF",
    ecc: QrEccLevel = "M",
    custom_domain: str | None = None,
) -> Response:
    """Render customized QR bytes into a hardened downloadable HTTP response."""
    content, media_type, filename = generate_qr_bytes(
        short_code,
        fmt,
        box_size=size,
        fg_color=fg_color,
        bg_color=bg_color,
        ecc=ecc,
        custom_domain=custom_domain,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


async def get_owned_link_qr(
    db: AsyncSession,
    link_id: int,
    user_id: int,
    fmt: QrFormat,
    *,
    size: int = 10,
    fg_color: str = "#0F172A",
    bg_color: str = "#FFFFFF",
    ecc: QrEccLevel = "M",
) -> Response:
    """Generate customized downloadable QR code for an owned link."""
    link = await _get_owned_link_or_404(db, link_id, user_id)
    domain_name: str | None = None
    if link.domain_id:
        dom_stmt = select(CustomDomain.domain).where(CustomDomain.id == link.domain_id)
        domain_name = (await db.execute(dom_stmt)).scalar_one_or_none()

    return _qr_file_response(
        link.short_code,
        fmt,
        size=size,
        fg_color=fg_color,
        bg_color=bg_color,
        ecc=ecc,
        custom_domain=domain_name,
    )


async def get_public_link_qr(
    db: AsyncSession,
    short_code: str,
    fmt: QrFormat,
    *,
    size: int = 10,
    fg_color: str = "#0F172A",
    bg_color: str = "#FFFFFF",
    ecc: QrEccLevel = "M",
) -> Response:
    """Generate customized downloadable QR code for an active public short code."""
    if not _SHORT_CODE_SYNTAX.match(short_code) or short_code.lower() in RESERVED_SLUGS:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    stmt = select(ShortUrl).where(
        ShortUrl.short_code == short_code,
        ShortUrl.deleted.is_not(True),
        ShortUrl.is_active.is_(True),
    )
    link = (await db.execute(stmt)).scalar_one_or_none()
    if link is None:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    # Finding 4: block public QR before activates_at, consistent with redirect behaviour.
    act = ensure_utc(link.activates_at)
    if act is not None and act > utc_now():
        raise APIGone(
            MESSAGE_ERROR_LINK_SCHEDULED,
            error_code="SCHEDULED",
            data={"reason": "scheduled", "activates_at": act.isoformat()},
        )

    exp = ensure_utc(link.expires_at)
    if exp is not None and exp <= utc_now():
        raise APIGone(
            MESSAGE_ERROR_LINK_EXPIRED,
            error_code="EXPIRED",
            data={"reason": "expired"},
        )

    if link.max_clicks is not None and link.click_count >= link.max_clicks:
        raise APIGone(
            MESSAGE_ERROR_LINK_LIMIT_REACHED,
            error_code="LIMIT_REACHED",
            data={"reason": "limit_reached"},
        )

    return _qr_file_response(
        link.short_code,
        fmt,
        size=size,
        fg_color=fg_color,
        bg_color=bg_color,
        ecc=ecc,
    )


def _serialize_cache_entry(link: ShortUrl) -> dict[str, Any]:
    """Serialize minimal redirect fields for Redis storage."""
    return {
        "id": link.id,
        "domain_id": link.domain_id,
        "user_id": link.user_id,
        "short_code": link.short_code,
        "title": link.title,
        "original_url": link.original_url,
        "is_active": link.is_active,
        "activates_at": link.activates_at.isoformat() if link.activates_at else None,
        "expires_at": link.expires_at.isoformat() if link.expires_at else None,
        "max_clicks": link.max_clicks,
    }


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return ensure_utc(datetime.fromisoformat(value))


async def resolve_and_redirect(
    short_code: str,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession,
    redis_client: Any,
    session_factory: async_sessionmaker[AsyncSession],
) -> RedirectResponse:
    """Resolve short code via Redis/DB, enforce schedules/limits, queue telemetry, and 302."""
    if not _SHORT_CODE_SYNTAX.match(short_code) or short_code.lower() in RESERVED_SLUGS:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    host = extract_request_host(request)
    domain_id: int | None = None
    resolved_domain: str | None = None
    custom_404_url: str | None = None

    if not is_primary_host(host):
        dom_key = custom_domain_cache_key(host or "")
        dom_cached = await cache_get_json(redis_client, dom_key)
        if dom_cached is not None:
            if dom_cached.get("missing") or not dom_cached.get("is_active"):
                raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")
            domain_id = int(dom_cached["id"])
            resolved_domain = str(dom_cached.get("domain") or host or "")
            custom_404_url = dom_cached.get("custom_404_url")
        else:
            dom_stmt = select(CustomDomain).where(
                CustomDomain.domain == (host or "").lower(),
                CustomDomain.is_verified.is_(True),
                CustomDomain.is_active.is_(True),
                CustomDomain.deleted.is_not(True),
            )
            dom = (await db.execute(dom_stmt)).scalar_one_or_none()
            if dom is None:
                await cache_set_json(
                    redis_client,
                    dom_key,
                    {"missing": True},
                    settings.REDIS_NEGATIVE_TTL_SECONDS,
                )
                raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")
            domain_id = dom.id
            resolved_domain = dom.domain
            custom_404_url = dom.custom_404_url
            await cache_set_json(
                redis_client,
                dom_key,
                {
                    "id": dom.id,
                    "domain": dom.domain,
                    "root_redirect_url": dom.root_redirect_url,
                    "custom_404_url": dom.custom_404_url,
                    "is_active": dom.is_active,
                },
                settings.CUSTOM_DOMAIN_CACHE_TTL_SECONDS,
            )

    neg_key = negative_cache_key(short_code, domain_id=domain_id)
    cache_key = link_cache_key(short_code, domain_id=domain_id)
    neg_cached, cached = await cache_get_many_json(redis_client, [neg_key, cache_key])

    if neg_cached is not None:
        if custom_404_url:
            raise APINotFound(
                MESSAGE_ERROR_LINK_NOT_FOUND,
                error_code="LINK_NOT_FOUND",
                data={"reason": "not_found", "custom_404_url": custom_404_url},
            )
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    if cached is not None:
        link_id = int(cached["id"])
        owner_user_id = int(cached["user_id"]) if cached.get("user_id") is not None else None
        link_title = str(cached["title"]) if cached.get("title") is not None else None
        original_url = str(cached["original_url"])
        is_active = bool(cached["is_active"])
        activates_at = _parse_iso_datetime(cached.get("activates_at"))
        expires_at = _parse_iso_datetime(cached.get("expires_at"))
        max_clicks = int(cached["max_clicks"]) if cached.get("max_clicks") is not None else None
    else:
        domain_cond = (
            ShortUrl.domain_id == domain_id
            if domain_id is not None
            else ShortUrl.domain_id.is_(None)
        )
        stmt = select(ShortUrl).where(
            ShortUrl.short_code == short_code,
            domain_cond,
            ShortUrl.deleted.is_(False),
        )
        link = (await db.execute(stmt)).scalar_one_or_none()
        if link is None:
            await cache_set_json(
                redis_client,
                neg_key,
                {"missing": True},
                settings.REDIS_NEGATIVE_TTL_SECONDS,
            )
            if custom_404_url:
                raise APINotFound(
                    MESSAGE_ERROR_LINK_NOT_FOUND,
                    error_code="LINK_NOT_FOUND",
                    data={"reason": "not_found", "custom_404_url": custom_404_url},
                )
            raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

        link_id = link.id
        owner_user_id = link.user_id
        link_title = link.title
        original_url = link.original_url
        is_active = link.is_active
        activates_at = ensure_utc(link.activates_at)
        expires_at = ensure_utc(link.expires_at)
        max_clicks = link.max_clicks

        if is_active:
            ttl = compute_cache_ttl(expires_at)
            if ttl > 0:
                await cache_set_json(redis_client, cache_key, _serialize_cache_entry(link), ttl)

    if not is_active:
        raise APIGone(
            MESSAGE_ERROR_LINK_PAUSED,
            error_code="PAUSED",
            data={"reason": "paused"},
        )

    now = utc_now()
    if activates_at is not None and activates_at > now:
        raise APIGone(
            MESSAGE_ERROR_LINK_SCHEDULED,
            error_code="SCHEDULED",
            data={"reason": "scheduled", "activates_at": activates_at.isoformat()},
        )

    if expires_at is not None and expires_at <= now:
        await cache_delete_key(redis_client, cache_key)
        raise APIGone(
            MESSAGE_ERROR_LINK_EXPIRED,
            error_code="EXPIRED",
            data={"reason": "expired"},
        )

    if not original_url.lower().startswith(("http://", "https://")):
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="INVALID_DESTINATION")

    increment_in_background = True
    if max_clicks is not None:
        # Atomic check-and-increment prevents concurrent redirects from exceeding max_clicks.
        atomic_stmt = (
            update(ShortUrl)
            .where(
                ShortUrl.id == link_id,
                ShortUrl.deleted.is_not(True),
                ShortUrl.is_active.is_(True),
                ShortUrl.click_count < max_clicks,
            )
            .values(click_count=ShortUrl.click_count + 1, last_clicked_at=now)
            .returning(ShortUrl.click_count)
        )
        new_count = (await db.execute(atomic_stmt)).scalar_one_or_none()
        if new_count is None:
            await db.rollback()
            await cache_delete_key(redis_client, cache_key)
            raise APIGone(
                MESSAGE_ERROR_LINK_LIMIT_REACHED,
                error_code="LIMIT_REACHED",
                data={"reason": "limit_reached"},
            )
        await db.commit()
        if int(new_count) >= max_clicks:
            await cache_delete_key(redis_client, cache_key)
        increment_in_background = False

    user_agent = request.headers.get("User-Agent")
    referer = request.headers.get("Referer")
    client_ip = extract_client_ip(request)
    raw_upstream_country = (
        request.headers.get("X-Vercel-IP-Country") or request.headers.get("X-Country-Code")
    )
    has_valid_upstream_geo = bool(
        raw_upstream_country
        and len(raw_upstream_country.strip()) == 2
        and raw_upstream_country.strip().isalpha()
        and raw_upstream_country.strip().upper() not in {"XX", "T1"}
    )
    cf_country = None if has_valid_upstream_geo else request.headers.get("CF-IPCountry")
    x_country = raw_upstream_country if has_valid_upstream_geo else None
    cf_city = None if has_valid_upstream_geo else request.headers.get("CF-IPCity")
    cf_lat = None if has_valid_upstream_geo else request.headers.get("CF-IPLatitude")
    cf_lon = None if has_valid_upstream_geo else request.headers.get("CF-IPLongitude")
    x_city = request.headers.get("X-Vercel-IP-City") or request.headers.get("X-Geo-City")
    x_lat = request.headers.get("X-Vercel-IP-Latitude") or request.headers.get("X-Geo-Lat")
    x_lon = request.headers.get("X-Vercel-IP-Longitude") or request.headers.get("X-Geo-Lon")

    queued = await enqueue_click_event(
        redis_client,
        short_url_id=link_id,
        user_agent=user_agent,
        referer=referer,
        client_ip=client_ip,
        cf_country=cf_country,
        x_country=x_country,
        increment_counter=increment_in_background,
    )
    await publish_live_click(
        redis_client,
        owner_user_id=owner_user_id,
        short_url_id=link_id,
        short_code=short_code,
        domain_id=domain_id,
        domain=resolved_domain,
        title=link_title,
        user_agent=user_agent,
        referer=referer,
        client_ip=client_ip,
        cf_country=cf_country,
        x_country=x_country,
        cf_city=cf_city,
        x_city=x_city,
        cf_lat=cf_lat,
        cf_lon=cf_lon,
        x_lat=x_lat,
        x_lon=x_lon,
        clicked_at=now,
    )
    if not queued:
        background_tasks.add_task(
            record_click,
            session_factory,
            link_id,
            user_agent,
            referer,
            client_ip,
            cf_country,
            x_country,
            increment_in_background,
        )

    return RedirectResponse(
        url=original_url,
        status_code=302,
        headers={"Cache-Control": "no-store"},
    )
