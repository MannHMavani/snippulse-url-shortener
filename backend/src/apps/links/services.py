"""Link CRUD, claiming, CSV export, QR Studio, abuse reports, and redirect services."""

import io
import re
import secrets
from datetime import datetime
from typing import Any

from fastapi import BackgroundTasks, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from PIL import Image, UnidentifiedImageError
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
    is_social_preview_bot,
    link_cache_key,
    negative_cache_key,
    render_og_html_response,
    serialize_short_url,
)
from apps.links.schemas import (
    AbuseReportRequest,
    BulkLinksRequest,
    ClaimLinksRequest,
    CreateLinkRequest,
    FetchMetadataRequest,
    LinkConsumeRequest,
    LinkStatusFilter,
    LinkUnlockRequest,
    PaginatedLinksResponse,
    PublicLinkCreatedResponse,
    QrEccLevel,
    QrFormat,
    QrPresetLogo,
    UpdateLinkRequest,
    UrlMetadataResponse,
)
from core.config import settings
from core.constants.messages.server_errors.links import MESSAGE_SERVER_SHORTCODE_EXHAUSTED
from core.constants.messages.success.links import (
    MESSAGE_SUCCESS_ABUSE_REPORTED,
    MESSAGE_SUCCESS_GATE_INFO_FETCHED,
    MESSAGE_SUCCESS_LINK_CONSUMED,
    MESSAGE_SUCCESS_LINK_CREATED,
    MESSAGE_SUCCESS_LINK_DELETED,
    MESSAGE_SUCCESS_LINK_FETCHED,
    MESSAGE_SUCCESS_LINK_UNLOCKED,
    MESSAGE_SUCCESS_LINK_UPDATED,
    MESSAGE_SUCCESS_LINKS_BULK_UPDATED,
    MESSAGE_SUCCESS_LINKS_CLAIMED,
    MESSAGE_SUCCESS_LINKS_FETCHED,
    MESSAGE_SUCCESS_METADATA_FETCHED,
)
from core.constants.messages.validation_errors.links import (
    MESSAGE_ERROR_ALIAS_AUTH_REQUIRED,
    MESSAGE_ERROR_ALIAS_TAKEN,
    MESSAGE_ERROR_CLAIM_INVALID,
    MESSAGE_ERROR_EXPIRATION_PAST,
    MESSAGE_ERROR_LINK_EXPIRED,
    MESSAGE_ERROR_LINK_LIMIT_REACHED,
    MESSAGE_ERROR_LINK_NOT_FOUND,
    MESSAGE_ERROR_LINK_PASSWORD_INVALID,
    MESSAGE_ERROR_LINK_PASSWORD_LENGTH,
    MESSAGE_ERROR_LINK_PASSWORD_REQUIRED,
    MESSAGE_ERROR_LINK_PAUSED,
    MESSAGE_ERROR_LINK_SCHEDULED,
    MESSAGE_ERROR_OG_AUTH_REQUIRED,
    MESSAGE_ERROR_OG_IMAGE_INVALID,
    MESSAGE_ERROR_ONE_TIME_AUTH_REQUIRED,
    MESSAGE_ERROR_PASSWORD_AUTH_REQUIRED,
    MESSAGE_ERROR_QR_LOGO_INVALID,
    MESSAGE_ERROR_QR_LOGO_TOO_LARGE,
    MESSAGE_ERROR_SCHEDULE_INVALID,
    MESSAGE_ERROR_TURNSTILE_FAILED,
)
from core.constants.reserved_slugs import RESERVED_SLUGS, STRING_JSON
from core.dependencies.rate_limit import (
    check_unlock_failure_rate_limit,
    record_unlock_failure,
)
from core.helpers.base import ensure_utc, extract_client_ip, extract_request_host, utc_now
from core.helpers.jwt import create_link_unlock_token, verify_link_unlock_token
from core.helpers.security import hash_ip, hash_password, sha256_hex, verify_password
from core.helpers.shortcode import generate_short_code, normalize_and_validate_alias
from core.helpers.turnstile import verify_turnstile_token
from core.helpers.url_validator import fetch_safe_url_metadata, validate_and_normalize_url
from core.logging_config import Log
from core.models import AbuseReport, CustomDomain, ShortUrl, User
from core.redis import cache_delete_key, cache_get_json, cache_get_many_json, cache_set_json
from core.response import (
    APIBadRequest,
    APIConflict,
    APIForbidden,
    APIGone,
    APIInternalServerError,
    APILocked,
    APINotFound,
    APIResponse,
)

MAX_SHORTCODE_ATTEMPTS = 5
_SHORT_CODE_SYNTAX = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_MAX_LOGO_BYTES = 512 * 1024  # 512 KB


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
        if payload.password is not None:
            raise APIForbidden(
                MESSAGE_ERROR_PASSWORD_AUTH_REQUIRED,
                error_code="PASSWORD_AUTH_REQUIRED",
            )
        if payload.is_one_time:
            raise APIForbidden(
                MESSAGE_ERROR_ONE_TIME_AUTH_REQUIRED,
                error_code="ONE_TIME_AUTH_REQUIRED",
            )
        if payload.og_title or payload.og_description or payload.og_image_url:
            raise APIForbidden(
                MESSAGE_ERROR_OG_AUTH_REQUIRED,
                error_code="OG_AUTH_REQUIRED",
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

    # Password hashing and validation
    password_hash: str | None = None
    if payload.password is not None:
        pwd = payload.password.strip()
        if len(pwd) < 4 or len(pwd) > 128:
            raise APIBadRequest(
                MESSAGE_ERROR_LINK_PASSWORD_LENGTH,
                error_code="INVALID_PASSWORD_LENGTH",
            )
        password_hash = hash_password(pwd)

    # Validate OG image URL if provided
    normalized_og_image: str | None = None
    if payload.og_image_url is not None:
        try:
            normalized_og_image = await validate_and_normalize_url(
                payload.og_image_url,
                db=db,
                redis_client=redis_client,
            )
        except Exception as exc:
            raise APIBadRequest(
                MESSAGE_ERROR_OG_IMAGE_INVALID,
                error_code="INVALID_OG_IMAGE_URL",
            ) from exc

    # One-time links auto-set max_clicks = 1
    max_clicks = 1 if payload.is_one_time else payload.max_clicks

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
            max_clicks=max_clicks,
            claim_token_hash=claim_token_hash,
            password_hash=password_hash,
            password_version=0,
            is_one_time=payload.is_one_time,
            og_title=payload.og_title,
            og_description=payload.og_description,
            og_image_url=normalized_og_image,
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
                max_clicks=max_clicks,
                claim_token_hash=claim_token_hash,
                password_hash=password_hash,
                password_version=0,
                is_one_time=payload.is_one_time,
                og_title=payload.og_title if current_user else None,
                og_description=payload.og_description if current_user else None,
                og_image_url=normalized_og_image if current_user else None,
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
            "has_password": bool(link.password_hash),
            "is_one_time": link.is_one_time,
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
        has_password=bool(link.password_hash),
        is_one_time=link.is_one_time,
        og_title=link.og_title,
        og_description=link.og_description,
        og_image_url=link.og_image_url,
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
                ShortUrl.short_code.ilike(escaped),
                ShortUrl.title.ilike(escaped),
                ShortUrl.original_url.ilike(escaped),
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
        filters.extend(
            [
                ShortUrl.expires_at.is_not(None),
                ShortUrl.expires_at <= now,
            ]
        )

    count_stmt = select(func.count(ShortUrl.id)).where(*filters)
    total_count = int((await db.execute(count_stmt)).scalar() or 0)

    stmt = (
        select(ShortUrl, CustomDomain.domain)
        .outerjoin(
            CustomDomain,
            (ShortUrl.domain_id == CustomDomain.id) & (CustomDomain.deleted.is_not(True)),
        )
        .where(*filters)
        .order_by(ShortUrl.created_at.desc(), ShortUrl.id.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(stmt)).all()
    links = [serialize_short_url(link, domain_name=domain_name) for link, domain_name in rows]

    paginated = PaginatedLinksResponse(
        items=links,
        total=total_count,
        limit=limit,
        offset=offset,
        has_more=(offset + len(links)) < total_count,
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_LINKS_FETCHED,
        data=paginated.model_dump(mode=STRING_JSON),
    )


async def export_user_links_csv(db: AsyncSession, user_id: int) -> Response:
    """Export all non-deleted links owned by user_id as sanitized CSV."""
    stmt = (
        select(ShortUrl, CustomDomain.domain)
        .outerjoin(
            CustomDomain,
            (ShortUrl.domain_id == CustomDomain.id) & (CustomDomain.deleted.is_not(True)),
        )
        .where(ShortUrl.user_id == user_id, ShortUrl.deleted.is_(False))
        .order_by(ShortUrl.created_at.desc())
    )
    rows = (await db.execute(stmt)).all()
    links = [serialize_short_url(link, domain_name=domain_name) for link, domain_name in rows]

    headers = [
        "short_code",
        "short_url",
        "original_url",
        "title",
        "domain",
        "is_active",
        "has_password",
        "is_one_time",
        "og_title",
        "click_count",
        "max_clicks",
        "activates_at",
        "expires_at",
        "created_at",
    ]
    csv_rows = [
        [
            link.short_code,
            link.short_url,
            link.original_url,
            link.title or "",
            link.domain or "",
            link.is_active,
            link.has_password,
            link.is_one_time,
            link.og_title or "",
            link.click_count,
            link.max_clicks if link.max_clicks is not None else "",
            link.activates_at.isoformat() if link.activates_at else "",
            link.expires_at.isoformat() if link.expires_at else "",
            link.created_at.isoformat() if link.created_at else "",
        ]
        for link in links
    ]
    csv_bytes = render_csv_bytes(headers, csv_rows)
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

    # Password management
    if payload.clear_password:
        if link.password_hash is not None:
            link.password_hash = None
            link.password_version += 1
    elif payload.password is not None:
        pwd = payload.password.strip()
        if len(pwd) < 4 or len(pwd) > 128:
            raise APIBadRequest(
                MESSAGE_ERROR_LINK_PASSWORD_LENGTH,
                error_code="INVALID_PASSWORD_LENGTH",
            )
        link.password_hash = hash_password(pwd)
        link.password_version += 1

    # One-time link toggle
    if payload.is_one_time is not None:
        link.is_one_time = payload.is_one_time
        if payload.is_one_time:
            link.max_clicks = 1

    # Max clicks management
    if not link.is_one_time:
        if payload.clear_max_clicks:
            link.max_clicks = None
        elif payload.max_clicks is not None:
            link.max_clicks = payload.max_clicks

    # OG fields management
    if payload.clear_og_title:
        link.og_title = None
    elif payload.og_title is not None:
        link.og_title = payload.og_title

    if payload.clear_og_description:
        link.og_description = None
    elif payload.og_description is not None:
        link.og_description = payload.og_description

    if payload.clear_og_image_url:
        link.og_image_url = None
    elif payload.og_image_url is not None:
        try:
            link.og_image_url = await validate_and_normalize_url(
                payload.og_image_url,
                db=db,
                redis_client=redis_client,
            )
        except Exception as exc:
            raise APIBadRequest(
                MESSAGE_ERROR_OG_IMAGE_INVALID,
                error_code="INVALID_OG_IMAGE_URL",
            ) from exc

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
    """Record a public abuse report against a short code."""
    code = payload.short_code.strip()
    link_stmt = select(ShortUrl.id).where(
        ShortUrl.short_code == code,
        ShortUrl.deleted.is_not(True),
    )
    link_id = (await db.execute(link_stmt)).scalar_one_or_none()
    if link_id is None:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    ip_digest = hash_ip(client_ip)
    report = AbuseReport(
        short_url_id=link_id,
        short_code=code,
        reason=payload.reason,
        details=payload.details,
        reporter_ip_hash=ip_digest,
    )
    db.add(report)
    await db.commit()
    Log.info("Abuse report submitted", extra={"short_code": code, "reason": payload.reason})
    return APIResponse(message=MESSAGE_SUCCESS_ABUSE_REPORTED, data=None, status_code=201)


async def _validate_logo_upload(logo_file: UploadFile | None) -> bytes | None:
    """Validate uploaded QR center logo bytes (PNG/JPEG/WebP <= 512KB)."""
    if logo_file is None:
        return None

    raw_bytes = await logo_file.read(_MAX_LOGO_BYTES + 1)
    if len(raw_bytes) > _MAX_LOGO_BYTES:
        raise APIBadRequest(
            MESSAGE_ERROR_QR_LOGO_TOO_LARGE,
            error_code="QR_LOGO_TOO_LARGE",
        )

    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img.verify()
        if img.format not in {"PNG", "JPEG", "WEBP"}:
            raise APIBadRequest(
                MESSAGE_ERROR_QR_LOGO_INVALID,
                error_code="INVALID_QR_LOGO_FORMAT",
            )
    except (UnidentifiedImageError, Exception) as exc:
        raise APIBadRequest(
            MESSAGE_ERROR_QR_LOGO_INVALID,
            error_code="INVALID_QR_LOGO",
        ) from exc

    return raw_bytes


def _qr_file_response(
    short_code: str,
    fmt: QrFormat,
    *,
    size: int = 10,
    fg_color: str = "#0F172A",
    bg_color: str = "#FFFFFF",
    ecc: QrEccLevel = "M",
    preset_logo: QrPresetLogo = "none",
    logo_bytes: bytes | None = None,
    custom_domain: str | None = None,
) -> Response:
    content, media_type, filename = generate_qr_bytes(
        short_code,
        fmt,
        size=size,
        fg_color=fg_color,
        bg_color=bg_color,
        ecc=ecc,
        preset_logo=preset_logo,
        logo_bytes=logo_bytes,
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
    preset_logo: QrPresetLogo = "none",
    logo_bytes: bytes | None = None,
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
        preset_logo=preset_logo,
        logo_bytes=logo_bytes,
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
    preset_logo: QrPresetLogo = "none",
    logo_bytes: bytes | None = None,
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
        preset_logo=preset_logo,
        logo_bytes=logo_bytes,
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
        "password_hash": link.password_hash,
        "password_version": link.password_version,
        "is_one_time": link.is_one_time,
        "og_title": link.og_title,
        "og_description": link.og_description,
        "og_image_url": link.og_image_url,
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
) -> Response:
    """Resolve short code via Redis/DB, enforce bot/pwd/burn gates, queue telemetry, and 302."""
    if not _SHORT_CODE_SYNTAX.match(short_code) or short_code.lower() in RESERVED_SLUGS:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    click_source = "qr" if request.query_params.get("s") == "qr" else "direct"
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
        password_hash = cached.get("password_hash")
        password_version = int(cached.get("password_version") or 0)
        is_one_time = bool(cached.get("is_one_time"))
        og_title = cached.get("og_title")
        og_description = cached.get("og_description")
        og_image_url = cached.get("og_image_url")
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
        password_hash = link.password_hash
        password_version = link.password_version
        is_one_time = link.is_one_time
        og_title = link.og_title
        og_description = link.og_description
        og_image_url = link.og_image_url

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

    if max_clicks is not None and cached is None and link.click_count >= max_clicks:
        raise APIGone(
            MESSAGE_ERROR_LINK_LIMIT_REACHED,
            error_code="LIMIT_REACHED",
            data={"reason": "limit_reached"},
        )

    if not original_url.lower().startswith(("http://", "https://")):
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="INVALID_DESTINATION")

    # 1. Social Preview Bot Handling
    user_agent = request.headers.get("User-Agent")
    if is_social_preview_bot(user_agent):
        has_custom_og = bool(og_title or og_description or og_image_url)
        if has_custom_og or bool(password_hash) or is_one_time:
            doc, media_type = render_og_html_response(
                title=og_title or link_title or "SnipPulse Link",
                description=og_description,
                image_url=og_image_url,
                short_url=build_short_url(short_code, custom_domain=resolved_domain),
            )
            return HTMLResponse(
                content=doc,
                media_type=media_type,
                headers={"Cache-Control": "no-store"},
            )
        return RedirectResponse(
            url=original_url,
            status_code=302,
            headers={"Cache-Control": "no-store"},
        )

    # 2. Password Gate Check
    is_unlocked = False
    if password_hash is not None:
        cookie_name = f"link_unlock_{link_id}"
        cookie_token = request.cookies.get(cookie_name)
        if cookie_token and verify_link_unlock_token(cookie_token, link_id, password_version):
            is_unlocked = True
        else:
            raise APILocked(
                MESSAGE_ERROR_LINK_PASSWORD_REQUIRED,
                error_code="PASSWORD_REQUIRED",
                data={"reason": "password_required", "short_code": short_code},
            )

    # 3. One-Time / Burn Gate Check
    if is_one_time and not is_unlocked:
        raise APILocked(
            "This is a one-time link requiring confirmation",
            error_code="BURN_CONFIRMATION",
            data={"reason": "burn_confirmation", "short_code": short_code},
        )

    # 4. Atomic Click Count & Limit Enforcement
    increment_in_background = True
    if max_clicks is not None:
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

    # 5. Click Telemetry Queueing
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
        source=click_source,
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
        source=click_source,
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
            source=click_source,
        )

    return RedirectResponse(
        url=original_url,
        status_code=302,
        headers={"Cache-Control": "no-store"},
    )


async def get_link_gate_info(
    short_code: str,
    request: Request,
    db: AsyncSession,
    redis_client: Any = None,
) -> APIResponse:
    """Fetch public gate metadata (title/gate_type) for unlock & burn confirm screens."""
    if not _SHORT_CODE_SYNTAX.match(short_code) or short_code.lower() in RESERVED_SLUGS:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    host = extract_request_host(request)
    domain_id: int | None = None
    if not is_primary_host(host):
        dom_key = custom_domain_cache_key(host or "")
        dom_cached = await cache_get_json(redis_client, dom_key)
        if dom_cached is not None and not dom_cached.get("missing"):
            domain_id = int(dom_cached["id"])
        else:
            dom_stmt = select(CustomDomain.id).where(
                CustomDomain.domain == (host or "").lower(),
                CustomDomain.is_verified.is_(True),
                CustomDomain.is_active.is_(True),
                CustomDomain.deleted.is_not(True),
            )
            did = (await db.execute(dom_stmt)).scalar_one_or_none()
            if did:
                domain_id = did

    domain_cond = (
        ShortUrl.domain_id == domain_id
        if domain_id is not None
        else ShortUrl.domain_id.is_(None)
    )
    stmt = select(ShortUrl).where(
        ShortUrl.short_code == short_code,
        domain_cond,
        ShortUrl.deleted.is_not(True),
    )
    link = (await db.execute(stmt)).scalar_one_or_none()
    if link is None:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    if not link.is_active:
        raise APIGone(
            MESSAGE_ERROR_LINK_PAUSED,
            error_code="PAUSED",
            data={"reason": "paused"},
        )

    now = utc_now()
    act = ensure_utc(link.activates_at)
    if act is not None and act > now:
        raise APIGone(
            MESSAGE_ERROR_LINK_SCHEDULED,
            error_code="SCHEDULED",
            data={"reason": "scheduled", "activates_at": act.isoformat()},
        )

    exp = ensure_utc(link.expires_at)
    if exp is not None and exp <= now:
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

    if link.password_hash is not None:
        gate_type = "password"
    elif link.is_one_time:
        gate_type = "burn"
    else:
        gate_type = "none"

    return APIResponse(
        message=MESSAGE_SUCCESS_GATE_INFO_FETCHED,
        data={
            "short_code": link.short_code,
            "title": link.og_title or link.title or "Protected Link",
            "gate_type": gate_type,
        },
    )


async def unlock_protected_link(
    short_code: str,
    payload: LinkUnlockRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession,
    redis_client: Any,
    session_factory: async_sessionmaker[AsyncSession],
) -> APIResponse:
    """Verify link passphrase with rate limiting, issue 1h unlock cookie, and redirect."""
    if not _SHORT_CODE_SYNTAX.match(short_code) or short_code.lower() in RESERVED_SLUGS:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    client_ip = extract_client_ip(request)
    await check_unlock_failure_rate_limit(
        redis_client,
        client_ip,
        short_code,
        max_failures=settings.RATE_LIMIT_UNLOCK_FAIL_PER_MIN,
    )

    host = extract_request_host(request)
    domain_id: int | None = None
    if not is_primary_host(host):
        dom_key = custom_domain_cache_key(host or "")
        dom_cached = await cache_get_json(redis_client, dom_key)
        if dom_cached is not None and not dom_cached.get("missing"):
            domain_id = int(dom_cached["id"])
        else:
            dom_stmt = select(CustomDomain.id).where(
                CustomDomain.domain == (host or "").lower(),
                CustomDomain.is_verified.is_(True),
                CustomDomain.is_active.is_(True),
                CustomDomain.deleted.is_not(True),
            )
            did = (await db.execute(dom_stmt)).scalar_one_or_none()
            if did:
                domain_id = did

    domain_cond = (
        ShortUrl.domain_id == domain_id
        if domain_id is not None
        else ShortUrl.domain_id.is_(None)
    )
    stmt = select(ShortUrl).where(
        ShortUrl.short_code == short_code,
        domain_cond,
        ShortUrl.deleted.is_not(True),
    )
    link = (await db.execute(stmt)).scalar_one_or_none()
    if link is None:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    if not link.is_active:
        raise APIGone(
            MESSAGE_ERROR_LINK_PAUSED,
            error_code="PAUSED",
            data={"reason": "paused"},
        )

    now = utc_now()
    act = ensure_utc(link.activates_at)
    if act is not None and act > now:
        raise APIGone(
            MESSAGE_ERROR_LINK_SCHEDULED,
            error_code="SCHEDULED",
            data={"reason": "scheduled", "activates_at": act.isoformat()},
        )

    exp = ensure_utc(link.expires_at)
    if exp is not None and exp <= now:
        raise APIGone(
            MESSAGE_ERROR_LINK_EXPIRED,
            error_code="EXPIRED",
            data={"reason": "expired"},
        )

    if link.password_hash is None:
        raise APIBadRequest(
            "This link does not require a password",
            error_code="NOT_PASSWORD_PROTECTED",
        )

    if not verify_password(payload.password, link.password_hash):
        await record_unlock_failure(redis_client, client_ip, short_code)
        raise APIBadRequest(
            MESSAGE_ERROR_LINK_PASSWORD_INVALID,
            error_code="INVALID_PASSWORD",
        )

    cache_key = link_cache_key(link.short_code, domain_id=link.domain_id)
    increment_in_background = True
    if link.max_clicks is not None:
        atomic_stmt = (
            update(ShortUrl)
            .where(
                ShortUrl.id == link.id,
                ShortUrl.deleted.is_not(True),
                ShortUrl.is_active.is_(True),
                ShortUrl.click_count < link.max_clicks,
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
        if int(new_count) >= link.max_clicks:
            await cache_delete_key(redis_client, cache_key)
        increment_in_background = False

    # Issue 1-hour signed HttpOnly unlock cookie bound to password_version
    token = create_link_unlock_token(
        link.id,
        link.password_version,
        ttl_seconds=settings.LINK_UNLOCK_COOKIE_EXPIRE_SECONDS,
    )

    # Queue click telemetry with source attribution
    user_agent = request.headers.get("User-Agent")
    referer = request.headers.get("Referer")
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
        short_url_id=link.id,
        user_agent=user_agent,
        referer=referer,
        client_ip=client_ip,
        cf_country=cf_country,
        x_country=x_country,
        increment_counter=increment_in_background,
        source=payload.source,
    )
    await publish_live_click(
        redis_client,
        owner_user_id=link.user_id,
        short_url_id=link.id,
        short_code=link.short_code,
        domain_id=link.domain_id,
        domain=None,
        title=link.title,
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
        source=payload.source,
        clicked_at=now,
    )
    if not queued:
        background_tasks.add_task(
            record_click,
            session_factory,
            link.id,
            user_agent,
            referer,
            client_ip,
            cf_country,
            x_country,
            increment_in_background,
            source=payload.source,
        )

    api_response = APIResponse(
        message=MESSAGE_SUCCESS_LINK_UNLOCKED,
        data={"redirect_url": link.original_url},
    )
    api_response.set_cookie(
        key=f"link_unlock_{link.id}",
        value=token,
        max_age=settings.LINK_UNLOCK_COOKIE_EXPIRE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    return api_response


async def consume_one_time_link(
    short_code: str,
    payload: LinkConsumeRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession,
    redis_client: Any,
    session_factory: async_sessionmaker[AsyncSession],
) -> APIResponse:
    """Burn and consume a one-time link, incrementing click count to 1 and redirecting."""
    if not _SHORT_CODE_SYNTAX.match(short_code) or short_code.lower() in RESERVED_SLUGS:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    host = extract_request_host(request)
    domain_id: int | None = None
    if not is_primary_host(host):
        dom_key = custom_domain_cache_key(host or "")
        dom_cached = await cache_get_json(redis_client, dom_key)
        if dom_cached is not None and not dom_cached.get("missing"):
            domain_id = int(dom_cached["id"])
        else:
            dom_stmt = select(CustomDomain.id).where(
                CustomDomain.domain == (host or "").lower(),
                CustomDomain.is_verified.is_(True),
                CustomDomain.is_active.is_(True),
                CustomDomain.deleted.is_not(True),
            )
            did = (await db.execute(dom_stmt)).scalar_one_or_none()
            if did:
                domain_id = did

    domain_cond = (
        ShortUrl.domain_id == domain_id
        if domain_id is not None
        else ShortUrl.domain_id.is_(None)
    )
    stmt = select(ShortUrl).where(
        ShortUrl.short_code == short_code,
        domain_cond,
        ShortUrl.deleted.is_not(True),
    )
    link = (await db.execute(stmt)).scalar_one_or_none()
    if link is None:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")

    if not link.is_active:
        raise APIGone(
            MESSAGE_ERROR_LINK_PAUSED,
            error_code="PAUSED",
            data={"reason": "paused"},
        )

    now = utc_now()
    act = ensure_utc(link.activates_at)
    if act is not None and act > now:
        raise APIGone(
            MESSAGE_ERROR_LINK_SCHEDULED,
            error_code="SCHEDULED",
            data={"reason": "scheduled", "activates_at": act.isoformat()},
        )

    exp = ensure_utc(link.expires_at)
    if exp is not None and exp <= now:
        raise APIGone(
            MESSAGE_ERROR_LINK_EXPIRED,
            error_code="EXPIRED",
            data={"reason": "expired"},
        )

    if link.password_hash is not None:
        raise APIBadRequest(
            "Password-protected link must be unlocked through the unlock endpoint",
            error_code="PASSWORD_REQUIRED",
        )

    if not link.is_one_time:
        raise APIBadRequest("This is not a one-time link", error_code="NOT_ONE_TIME")

    cache_key = link_cache_key(link.short_code, domain_id=link.domain_id)
    max_cap = link.max_clicks or 1
    atomic_stmt = (
        update(ShortUrl)
        .where(
            ShortUrl.id == link.id,
            ShortUrl.deleted.is_not(True),
            ShortUrl.is_active.is_(True),
            ShortUrl.click_count < max_cap,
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
    await cache_delete_key(redis_client, cache_key)

    # Queue click telemetry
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
        short_url_id=link.id,
        user_agent=user_agent,
        referer=referer,
        client_ip=client_ip,
        cf_country=cf_country,
        x_country=x_country,
        increment_counter=False,
        source=payload.source,
    )
    await publish_live_click(
        redis_client,
        owner_user_id=link.user_id,
        short_url_id=link.id,
        short_code=link.short_code,
        domain_id=link.domain_id,
        domain=None,
        title=link.title,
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
        source=payload.source,
        clicked_at=now,
    )
    if not queued:
        background_tasks.add_task(
            record_click,
            session_factory,
            link.id,
            user_agent,
            referer,
            client_ip,
            cf_country,
            x_country,
            False,
            source=payload.source,
        )

    return APIResponse(
        message=MESSAGE_SUCCESS_LINK_CONSUMED,
        data={"redirect_url": link.original_url},
    )


async def fetch_link_metadata(
    payload: FetchMetadataRequest,
    db: AsyncSession,
    redis_client: Any = None,
) -> APIResponse:
    """Safely fetch Open Graph metadata (title/desc/image) for a given target URL."""
    meta = await fetch_safe_url_metadata(payload.url, db=db, redis_client=redis_client)
    response_model = UrlMetadataResponse(
        og_title=meta.get("og_title"),
        og_description=meta.get("og_description"),
        og_image_url=meta.get("og_image_url"),
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_METADATA_FETCHED,
        data=response_model.model_dump(mode=STRING_JSON),
    )
