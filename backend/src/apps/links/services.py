"""Link CRUD, claiming, CSV export, QR Studio, abuse reports, and redirect services."""

import asyncio
import csv
import io
import re
import secrets
from datetime import datetime
from typing import Any
from urllib.parse import quote, unquote

from fastapi import BackgroundTasks, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from apps.analytics.helpers import parse_user_agent, render_csv_bytes
from apps.analytics.services import invalidate_user_analytics_cache, record_click
from apps.analytics.stream_buffer import enqueue_click_event, publish_live_click
from apps.domains.helpers import custom_domain_cache_key, is_primary_host
from apps.links.helpers import (
    build_short_url,
    compute_cache_ttl,
    evaluate_smart_routing_rules,
    generate_qr_bytes,
    generate_qr_zip_bytes,
    is_social_preview_bot,
    link_cache_key,
    negative_cache_key,
    render_og_html_response,
    select_ab_variant,
    serialize_short_url,
)
from apps.links.schemas import (
    AbuseReportRequest,
    AbVariantInput,
    AbVariantResponse,
    BulkCsvImportResponse,
    BulkCsvImportRowError,
    BulkLinksRequest,
    BulkQrZipRequest,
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
    RoutingMode,
    RoutingRuleInput,
    RoutingRuleResponse,
    TagItem,
    UpdateLinkRequest,
    UrlMetadataResponse,
)
from core.config import settings
from core.constants.messages.server_errors.links import MESSAGE_SERVER_SHORTCODE_EXHAUSTED
from core.constants.messages.success.links import (
    MESSAGE_SUCCESS_ABUSE_REPORTED,
    MESSAGE_SUCCESS_CSV_IMPORTED,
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
    MESSAGE_SUCCESS_TAG_DELETED,
    MESSAGE_SUCCESS_TAGS_FETCHED,
)
from core.constants.messages.validation_errors.links import (
    MESSAGE_ERROR_AB_LABELS_UNIQUE,
    MESSAGE_ERROR_AB_VARIANTS_REQUIRED,
    MESSAGE_ERROR_AB_WEIGHTS_SUM,
    MESSAGE_ERROR_ALIAS_AUTH_REQUIRED,
    MESSAGE_ERROR_ALIAS_TAKEN,
    MESSAGE_ERROR_CLAIM_INVALID,
    MESSAGE_ERROR_CSV_INVALID,
    MESSAGE_ERROR_CSV_MISSING_URL_COL,
    MESSAGE_ERROR_CSV_TOO_MANY_ROWS,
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
    MESSAGE_ERROR_QR_ZIP_EMPTY,
    MESSAGE_ERROR_ROUTING_RULES_REQUIRED,
    MESSAGE_ERROR_SCHEDULE_INVALID,
    MESSAGE_ERROR_TAG_NOT_FOUND,
    MESSAGE_ERROR_TAGS_LIMIT,
    MESSAGE_ERROR_TURNSTILE_FAILED,
)
from core.constants.reserved_slugs import RESERVED_SLUGS, STRING_JSON
from core.dependencies.rate_limit import (
    check_unlock_failure_rate_limit,
    record_unlock_failure,
)
from core.helpers.base import ensure_utc, extract_client_ip, extract_request_host, utc_now
from core.helpers.geoip import resolve_country_code
from core.helpers.jwt import create_link_unlock_token, verify_link_unlock_token
from core.helpers.security import hash_ip, hash_password, sha256_hex, verify_password
from core.helpers.shortcode import generate_short_code, normalize_and_validate_alias
from core.helpers.turnstile import verify_turnstile_token
from core.helpers.url_validator import (
    fetch_safe_url_metadata,
    validate_and_normalize_url,
    validate_and_normalize_urls_batch,
)
from core.logging_config import Log
from core.models import (
    AbuseReport,
    CustomDomain,
    LinkAbVariant,
    LinkRoutingRule,
    ShortUrl,
    ShortUrlTag,
    Tag,
    User,
)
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
_MAX_CSV_BYTES = 1024 * 1024  # 1 MB
_MAX_CSV_ROWS = 250
_AB_COOKIE_TTL_SECONDS = 7 * 24 * 3600
_TAG_SLUG_SANITIZER = re.compile(r"[^a-z0-9_-]+")
_TAG_COLORS = ("#6366F1", "#10B981", "#F59E0B", "#EC4899", "#0EA5E9", "#8B5CF6")


def _normalize_tag_names(raw_tags: list[str] | None) -> list[str]:
    if not raw_tags:
        return []
    cleaned: list[str] = []
    for item in raw_tags:
        slug = _TAG_SLUG_SANITIZER.sub("-", str(item).strip().lower()).strip("-")[:40]
        if slug and slug not in cleaned:
            cleaned.append(slug)
    if len(cleaned) > 10:
        raise APIBadRequest(MESSAGE_ERROR_TAGS_LIMIT, error_code="TOO_MANY_TAGS")
    return cleaned


async def _validate_and_prepare_routing(
    db: AsyncSession,
    redis_client: Any,
    routing_mode: RoutingMode,
    routing_rules: list[RoutingRuleInput],
    ab_variants: list[AbVariantInput],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validate routing rules or A/B variants and SSRF-normalize all target URLs."""
    if routing_mode == "standard":
        return [], []

    if routing_mode == "smart":
        if not (1 <= len(routing_rules) <= 20):
            raise APIBadRequest(
                MESSAGE_ERROR_ROUTING_RULES_REQUIRED,
                error_code="INVALID_ROUTING_RULES",
            )
        urls = [r.target_url for r in routing_rules]
        results = await validate_and_normalize_urls_batch(
            urls, db=db, redis_client=redis_client
        )
        prepared_rules: list[dict[str, Any]] = []
        for idx, (rule, (norm_url, err)) in enumerate(zip(routing_rules, results, strict=True)):
            if err or not norm_url:
                raise APIBadRequest(
                    err or "Invalid smart routing target URL.",
                    error_code="INVALID_ROUTING_TARGET_URL",
                )
            prepared_rules.append(
                {
                    "priority": idx,
                    "label": rule.label,
                    "countries": rule.countries,
                    "os_list": rule.os_list,
                    "device_types": rule.device_types,
                    "target_url": norm_url,
                }
            )
        return prepared_rules, []

    if routing_mode == "ab_test":
        if not (2 <= len(ab_variants) <= 5):
            raise APIBadRequest(
                MESSAGE_ERROR_AB_VARIANTS_REQUIRED,
                error_code="INVALID_AB_VARIANTS",
            )
        if sum(v.weight for v in ab_variants) != 100:
            raise APIBadRequest(
                MESSAGE_ERROR_AB_WEIGHTS_SUM,
                error_code="INVALID_AB_WEIGHTS",
            )
        labels_lower = [v.label.strip().lower() for v in ab_variants]
        if len(set(labels_lower)) != len(labels_lower):
            raise APIBadRequest(
                MESSAGE_ERROR_AB_LABELS_UNIQUE,
                error_code="DUPLICATE_AB_LABELS",
            )
        urls = [v.target_url for v in ab_variants]
        results = await validate_and_normalize_urls_batch(
            urls, db=db, redis_client=redis_client
        )
        prepared_variants: list[dict[str, Any]] = []
        for var, (norm_url, err) in zip(ab_variants, results, strict=True):
            if err or not norm_url:
                raise APIBadRequest(
                    err or "Invalid A/B variant target URL.",
                    error_code="INVALID_AB_TARGET_URL",
                )
            prepared_variants.append(
                {
                    "label": var.label,
                    "weight": var.weight,
                    "target_url": norm_url,
                }
            )
        return [], prepared_variants

    return [], []


async def _sync_link_routing_and_variants(
    db: AsyncSession,
    link_id: int,
    routing_mode: RoutingMode,
    rules_data: list[dict[str, Any]],
    variants_data: list[dict[str, Any]],
    *,
    prev_mode: str | None = None,
) -> None:
    if prev_mode is None or prev_mode == "smart" or routing_mode == "smart":
        await db.execute(delete(LinkRoutingRule).where(LinkRoutingRule.short_url_id == link_id))
    if prev_mode is None or prev_mode == "ab_test" or routing_mode == "ab_test":
        await db.execute(delete(LinkAbVariant).where(LinkAbVariant.short_url_id == link_id))

    if routing_mode == "smart":
        for rule in rules_data:
            db.add(LinkRoutingRule(short_url_id=link_id, **rule))
    elif routing_mode == "ab_test":
        for var in variants_data:
            db.add(LinkAbVariant(short_url_id=link_id, **var))


async def _sync_link_tags(
    db: AsyncSession,
    link_id: int,
    user_id: int,
    tag_names: list[str],
) -> list[TagItem]:
    """Upsert user-scoped Tag rows and synchronize ShortUrlTag associations."""
    await db.execute(delete(ShortUrlTag).where(ShortUrlTag.short_url_id == link_id))
    if not tag_names:
        return []

    existing_rows = list(
        (
            await db.execute(
                select(Tag).where(Tag.user_id == user_id, Tag.name.in_(tag_names))
            )
        )
        .scalars()
        .all()
    )
    existing_by_name = {t.name: t for t in existing_rows}

    result_tags: list[Tag] = []
    for idx, name in enumerate(tag_names):
        tag_obj = existing_by_name.get(name)
        if tag_obj is None:
            color = _TAG_COLORS[(abs(hash(name)) + idx) % len(_TAG_COLORS)]
            tag_obj = Tag(user_id=user_id, name=name, color=color)
            db.add(tag_obj)
            await db.flush()
            existing_by_name[name] = tag_obj
        result_tags.append(tag_obj)

    for tag_obj in result_tags:
        db.add(ShortUrlTag(short_url_id=link_id, tag_id=tag_obj.id))

    return [TagItem(id=t.id, name=t.name, color=t.color) for t in result_tags]


async def _hydrate_links_metadata(
    db: AsyncSession,
    link_ids: list[int],
    *,
    smart_ids: list[int] | None = None,
    ab_ids: list[int] | None = None,
    include_tags: bool = True,
) -> tuple[
    dict[int, list[RoutingRuleResponse]],
    dict[int, list[AbVariantResponse]],
    dict[int, list[TagItem]],
]:
    """Batch-fetch routing rules, A/B variants, and tags skipping unused tables."""
    rules_map: dict[int, list[RoutingRuleResponse]] = {lid: [] for lid in link_ids}
    variants_map: dict[int, list[AbVariantResponse]] = {lid: [] for lid in link_ids}
    tags_map: dict[int, list[TagItem]] = {lid: [] for lid in link_ids}
    if not link_ids:
        return rules_map, variants_map, tags_map

    target_smart = link_ids if smart_ids is None else smart_ids
    if target_smart:
        rule_rows = (
            (
                await db.execute(
                    select(LinkRoutingRule)
                    .where(LinkRoutingRule.short_url_id.in_(target_smart))
                    .order_by(LinkRoutingRule.priority.asc(), LinkRoutingRule.id.asc())
                )
            )
            .scalars()
            .all()
        )
        for r in rule_rows:
            rules_map[r.short_url_id].append(
                RoutingRuleResponse(
                    priority=r.priority,
                    label=r.label,
                    countries=list(r.countries or []),
                    os_list=list(r.os_list or []),
                    device_types=list(r.device_types or []),
                    target_url=r.target_url,
                )
            )

    target_ab = link_ids if ab_ids is None else ab_ids
    if target_ab:
        var_rows = (
            (
                await db.execute(
                    select(LinkAbVariant)
                    .where(LinkAbVariant.short_url_id.in_(target_ab))
                    .order_by(LinkAbVariant.id.asc())
                )
            )
            .scalars()
            .all()
        )
        for v in var_rows:
            variants_map[v.short_url_id].append(
                AbVariantResponse(label=v.label, weight=v.weight, target_url=v.target_url)
            )

    if include_tags:
        tag_rows = (
            await db.execute(
                select(ShortUrlTag.short_url_id, Tag)
                .join(Tag, Tag.id == ShortUrlTag.tag_id)
                .where(ShortUrlTag.short_url_id.in_(link_ids))
                .order_by(Tag.name.asc())
            )
        ).all()
        for link_id, tag_obj in tag_rows:
            tags_map[link_id].append(
                TagItem(id=tag_obj.id, name=tag_obj.name, color=tag_obj.color)
            )

    return rules_map, variants_map, tags_map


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
        if payload.routing_mode != "standard" or payload.tags:
            raise APIForbidden(
                "Smart routing, A/B testing, and campaign tags require an authenticated account",
                error_code="ROUTING_AUTH_REQUIRED",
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

    # Tier 2: Smart routing / A/B split testing & campaign tags
    rules_data, variants_data = await _validate_and_prepare_routing(
        db,
        redis_client,
        payload.routing_mode,
        payload.routing_rules,
        payload.ab_variants,
    )
    tag_names = _normalize_tag_names(payload.tags) if current_user is not None else []

    raw_claim_token: str | None = None
    claim_token_hash: str | None = None
    if current_user is None:
        raw_claim_token = secrets.token_urlsafe(24)
        claim_token_hash = sha256_hex(raw_claim_token)

    if payload.custom_alias is not None:
        alias = normalize_and_validate_alias(payload.custom_alias)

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
            routing_mode=payload.routing_mode,
        )
        db.add(link)
        try:
            await db.flush()
            await _sync_link_routing_and_variants(
                db, link.id, payload.routing_mode, rules_data, variants_data
            )
            created_tags = (
                await _sync_link_tags(db, link.id, current_user.id, tag_names)
                if current_user is not None
                else []
            )
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            raise APIConflict(MESSAGE_ERROR_ALIAS_TAKEN, error_code="ALIAS_ALREADY_EXISTS") from exc
    else:
        link = None
        created_tags = []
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
                routing_mode=payload.routing_mode if current_user else "standard",
            )
            db.add(attempt)
            try:
                await db.flush()
                if current_user is not None:
                    await _sync_link_routing_and_variants(
                        db, attempt.id, payload.routing_mode, rules_data, variants_data
                    )
                    created_tags = await _sync_link_tags(
                        db, attempt.id, current_user.id, tag_names
                    )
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

    if current_user is not None:
        await asyncio.gather(
            cache_delete_key(
                redis_client,
                negative_cache_key(link.short_code, domain_id=link.domain_id),
            ),
            invalidate_user_analytics_cache(redis_client, current_user.id),
        )
    else:
        await cache_delete_key(
            redis_client,
            negative_cache_key(link.short_code, domain_id=link.domain_id),
        )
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
        routing_mode=link.routing_mode,
        routing_rules=[RoutingRuleResponse(**r) for r in rules_data],
        ab_variants=[AbVariantResponse(**v) for v in variants_data],
        tags=created_tags,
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
    tag: str | None = None,
) -> APIResponse:
    """List paginated links strictly owned by user_id with optional filtering."""
    now = utc_now()
    filters: list[Any] = [ShortUrl.user_id == user_id, ShortUrl.deleted.is_(False)]

    if tag and tag.strip():
        clean_tag = _TAG_SLUG_SANITIZER.sub("-", tag.strip().lower()).strip("-")[:40]
        if clean_tag:
            filters.append(
                ShortUrl.id.in_(
                    select(ShortUrlTag.short_url_id)
                    .join(Tag, Tag.id == ShortUrlTag.tag_id)
                    .where(Tag.user_id == user_id, Tag.name == clean_tag)
                )
            )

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

    stmt = (
        select(
            ShortUrl,
            CustomDomain.domain,
            func.count(ShortUrl.id).over().label("total_count"),
        )
        .outerjoin(
            CustomDomain,
            (ShortUrl.domain_id == CustomDomain.id) & (CustomDomain.deleted.is_not(True)),
        )
        .where(*filters)
        .order_by(ShortUrl.created_at.desc(), ShortUrl.id.desc())
        .limit(limit)
        .offset(offset)
    )
    raw_rows = (await db.execute(stmt)).all()
    if raw_rows:
        total_count = int(raw_rows[0][2] or 0)
    elif offset > 0:
        count_stmt = select(func.count(ShortUrl.id)).where(*filters)
        total_count = int((await db.execute(count_stmt)).scalar() or 0)
    else:
        total_count = 0

    rows = [(row[0], row[1]) for row in raw_rows]
    link_ids = [link.id for link, _ in rows]
    smart_ids = [link.id for link, _ in rows if link.routing_mode == "smart"]
    ab_ids = [link.id for link, _ in rows if link.routing_mode == "ab_test"]
    rules_map, variants_map, tags_map = await _hydrate_links_metadata(
        db, link_ids, smart_ids=smart_ids, ab_ids=ab_ids
    )
    links = [
        serialize_short_url(
            link,
            domain_name=domain_name,
            routing_rules=rules_map.get(link.id),
            ab_variants=variants_map.get(link.id),
            tags=tags_map.get(link.id),
        )
        for link, domain_name in rows
    ]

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
    link_ids = [link.id for link, _ in rows]
    smart_ids = [link.id for link, _ in rows if link.routing_mode == "smart"]
    ab_ids = [link.id for link, _ in rows if link.routing_mode == "ab_test"]
    rules_map, variants_map, tags_map = await _hydrate_links_metadata(
        db, link_ids, smart_ids=smart_ids, ab_ids=ab_ids
    )
    links = [
        serialize_short_url(
            link,
            domain_name=domain_name,
            routing_rules=rules_map.get(link.id),
            ab_variants=variants_map.get(link.id),
            tags=tags_map.get(link.id),
        )
        for link, domain_name in rows
    ]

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
    rules_map, variants_map, tags_map = await _hydrate_links_metadata(
        db,
        [link.id],
        smart_ids=[link.id] if link.routing_mode == "smart" else [],
        ab_ids=[link.id] if link.routing_mode == "ab_test" else [],
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_LINK_FETCHED,
        data=serialize_short_url(
            link,
            domain_name=domain_name,
            routing_rules=rules_map.get(link.id),
            ab_variants=variants_map.get(link.id),
            tags=tags_map.get(link.id),
        ).model_dump(mode=STRING_JSON),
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

    if payload.original_url is not None and payload.original_url.strip() != link.original_url:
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
    elif (
        payload.og_image_url is not None
        and payload.og_image_url.strip() != (link.og_image_url or "")
    ):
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

    # Tier 2: Routing Mode / Rules / A/B Variants & Tags update
    prev_mode = link.routing_mode or "standard"
    routing_updated = (
        payload.routing_mode is not None
        or payload.routing_rules is not None
        or payload.ab_variants is not None
    )
    updated_rules_resp: list[RoutingRuleResponse] | None = None
    updated_vars_resp: list[AbVariantResponse] | None = None
    if routing_updated:
        next_mode = payload.routing_mode or prev_mode
        if next_mode == "standard":
            link.routing_mode = "standard"
            if prev_mode != "standard":
                await _sync_link_routing_and_variants(
                    db, link.id, "standard", [], [], prev_mode=prev_mode
                )
            updated_rules_resp = []
            updated_vars_resp = []
        else:
            rules_in = payload.routing_rules or []
            variants_in = payload.ab_variants or []
            if next_mode == "smart" and payload.routing_rules is None:
                existing_rules = (
                    (
                        await db.execute(
                            select(LinkRoutingRule)
                            .where(LinkRoutingRule.short_url_id == link.id)
                            .order_by(LinkRoutingRule.priority.asc())
                        )
                    )
                    .scalars()
                    .all()
                )
                rules_in = [
                    RoutingRuleInput(
                        label=r.label,
                        countries=list(r.countries or []),
                        os_list=list(r.os_list or []),
                        device_types=list(r.device_types or []),
                        target_url=r.target_url,
                    )
                    for r in existing_rules
                ]
            if next_mode == "ab_test" and payload.ab_variants is None:
                existing_vars = (
                    (
                        await db.execute(
                            select(LinkAbVariant)
                            .where(LinkAbVariant.short_url_id == link.id)
                            .order_by(LinkAbVariant.id.asc())
                        )
                    )
                    .scalars()
                    .all()
                )
                variants_in = [
                    AbVariantInput(label=v.label, weight=v.weight, target_url=v.target_url)
                    for v in existing_vars
                ]
            rules_data, variants_data = await _validate_and_prepare_routing(
                db, redis_client, next_mode, rules_in, variants_in
            )
            link.routing_mode = next_mode
            await _sync_link_routing_and_variants(
                db, link.id, next_mode, rules_data, variants_data, prev_mode=prev_mode
            )
            updated_rules_resp = [RoutingRuleResponse(**r) for r in rules_data]
            updated_vars_resp = [AbVariantResponse(**v) for v in variants_data]

    synced_tags: list[TagItem] | None = None
    if payload.tags is not None:
        tag_names = _normalize_tag_names(payload.tags)
        synced_tags = await _sync_link_tags(db, link.id, user_id, tag_names)

    link.updated_at = utc_now()
    db.add(link)
    await db.commit()

    await asyncio.gather(
        cache_delete_key(redis_client, link_cache_key(link.short_code, domain_id=link.domain_id)),
        invalidate_user_analytics_cache(redis_client, user_id),
    )

    domain_name: str | None = None
    if link.domain_id:
        dom_stmt = select(CustomDomain.domain).where(CustomDomain.id == link.domain_id)
        domain_name = (await db.execute(dom_stmt)).scalar_one_or_none()

    need_rules = updated_rules_resp is None and (link.routing_mode == "smart")
    need_vars = updated_vars_resp is None and (link.routing_mode == "ab_test")
    need_tags = synced_tags is None

    if need_rules or need_vars or need_tags:
        rules_map, variants_map, tags_map = await _hydrate_links_metadata(
            db,
            [link.id],
            smart_ids=[link.id] if need_rules else [],
            ab_ids=[link.id] if need_vars else [],
            include_tags=need_tags,
        )
        final_rules = (
            updated_rules_resp if updated_rules_resp is not None else rules_map.get(link.id, [])
        )
        final_vars = (
            updated_vars_resp if updated_vars_resp is not None else variants_map.get(link.id, [])
        )
        final_tags = synced_tags if synced_tags is not None else tags_map.get(link.id, [])
    else:
        final_rules = updated_rules_resp or []
        final_vars = updated_vars_resp or []
        final_tags = synced_tags or []

    Log.info("Short link updated", extra={"link_id": link.id, "short_code": link.short_code})

    return APIResponse(
        message=MESSAGE_SUCCESS_LINK_UPDATED,
        data=serialize_short_url(
            link,
            domain_name=domain_name,
            routing_rules=final_rules,
            ab_variants=final_vars,
            tags=final_tags,
        ).model_dump(mode=STRING_JSON),
    )


async def delete_user_link(
    db: AsyncSession,
    redis_client: Any,
    link_id: int,
    user_id: int,
) -> APIResponse:
    """Soft-delete an owned short link and evict it from Redis cache."""
    stmt = (
        update(ShortUrl)
        .where(
            ShortUrl.id == link_id,
            ShortUrl.user_id == user_id,
            ShortUrl.deleted.is_(False),
        )
        .values(deleted=True, is_active=False, updated_at=utc_now())
        .returning(ShortUrl.short_code, ShortUrl.domain_id)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise APINotFound(MESSAGE_ERROR_LINK_NOT_FOUND, error_code="LINK_NOT_FOUND")
    await db.commit()

    short_code, domain_id = row[0], row[1]
    await asyncio.gather(
        cache_delete_key(redis_client, link_cache_key(short_code, domain_id=domain_id)),
        invalidate_user_analytics_cache(redis_client, user_id),
    )
    Log.info("Short link deleted", extra={"link_id": link_id, "short_code": short_code})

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


def _serialize_cache_entry(
    link: ShortUrl,
    *,
    routing_rules: list[dict[str, Any]] | None = None,
    ab_variants: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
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
        "routing_mode": link.routing_mode or "standard",
        "routing_rules": routing_rules or [],
        "ab_variants": ab_variants or [],
    }


async def _load_link_routing_dicts(
    db: AsyncSession,
    link: ShortUrl,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load routing rules or A/B variants only when routing_mode is non-standard."""
    mode = link.routing_mode or "standard"
    if mode == "smart":
        rows = (
            (
                await db.execute(
                    select(LinkRoutingRule)
                    .where(LinkRoutingRule.short_url_id == link.id)
                    .order_by(LinkRoutingRule.priority.asc(), LinkRoutingRule.id.asc())
                )
            )
            .scalars()
            .all()
        )
        return [r.to_cache_dict() for r in rows], []
    if mode == "ab_test":
        rows = (
            (
                await db.execute(
                    select(LinkAbVariant)
                    .where(LinkAbVariant.short_url_id == link.id)
                    .order_by(LinkAbVariant.id.asc())
                )
            )
            .scalars()
            .all()
        )
        return [], [v.to_cache_dict() for v in rows]
    return [], []


def _extract_geo_and_ua_headers(request: Request) -> dict[str, Any]:
    """Extract normalized client IP, User-Agent, Referer, and geo headers."""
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
    return {
        "user_agent": user_agent,
        "referer": referer,
        "client_ip": client_ip,
        "cf_country": None if has_valid_upstream_geo else request.headers.get("CF-IPCountry"),
        "x_country": raw_upstream_country if has_valid_upstream_geo else None,
        "cf_city": None if has_valid_upstream_geo else request.headers.get("CF-IPCity"),
        "cf_lat": None if has_valid_upstream_geo else request.headers.get("CF-IPLatitude"),
        "cf_lon": None if has_valid_upstream_geo else request.headers.get("CF-IPLongitude"),
        "x_city": request.headers.get("X-Vercel-IP-City") or request.headers.get("X-Geo-City"),
        "x_lat": request.headers.get("X-Vercel-IP-Latitude") or request.headers.get("X-Geo-Lat"),
        "x_lon": request.headers.get("X-Vercel-IP-Longitude") or request.headers.get("X-Geo-Lon"),
    }


def _resolve_destination_for_request(
    *,
    link_id: int,
    original_url: str,
    routing_mode: str,
    routing_rules: list[dict[str, Any]],
    ab_variants: list[dict[str, Any]],
    request: Request,
    geo_ctx: dict[str, Any],
) -> tuple[str, str | None, bool]:
    """Compute final redirect destination, route_label, and A/B cookie flag."""
    if routing_mode == "smart" and routing_rules:
        _, os_name, device_type = parse_user_agent(geo_ctx["user_agent"])
        country = resolve_country_code(
            geo_ctx["client_ip"],
            geo_ctx["cf_country"],
            geo_ctx["x_country"],
        )
        matched_url, matched_label = evaluate_smart_routing_rules(
            routing_rules,
            country=country,
            os_name=os_name,
            device_type=device_type,
        )
        if matched_url:
            return matched_url, matched_label, False
        return original_url, None, False

    if routing_mode == "ab_test" and ab_variants:
        raw_cookie = request.cookies.get(f"ab_var_{link_id}")
        existing_var = unquote(raw_cookie.strip('"')) if raw_cookie else None
        var_url, var_label, should_set_cookie = select_ab_variant(
            ab_variants,
            existing_cookie_label=existing_var,
        )
        if var_url:
            return var_url, var_label, should_set_cookie

    return original_url, None, False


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
        routing_mode = str(cached.get("routing_mode") or "standard")
        routing_rules = list(cached.get("routing_rules") or [])
        ab_variants = list(cached.get("ab_variants") or [])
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
        routing_mode = link.routing_mode or "standard"
        routing_rules, ab_variants = await _load_link_routing_dicts(db, link)

        if is_active:
            ttl = compute_cache_ttl(expires_at)
            if ttl > 0:
                await cache_set_json(
                    redis_client,
                    cache_key,
                    _serialize_cache_entry(
                        link,
                        routing_rules=routing_rules,
                        ab_variants=ab_variants,
                    ),
                    ttl,
                )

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

    # 5. Resolve Smart Routing / A/B Split Variant & Queue Telemetry
    geo_ctx = _extract_geo_and_ua_headers(request)
    target_url, route_label, should_set_ab_cookie = _resolve_destination_for_request(
        link_id=link_id,
        original_url=original_url,
        routing_mode=routing_mode,
        routing_rules=routing_rules,
        ab_variants=ab_variants,
        request=request,
        geo_ctx=geo_ctx,
    )

    queued = await enqueue_click_event(
        redis_client,
        short_url_id=link_id,
        user_agent=geo_ctx["user_agent"],
        referer=geo_ctx["referer"],
        client_ip=geo_ctx["client_ip"],
        cf_country=geo_ctx["cf_country"],
        x_country=geo_ctx["x_country"],
        increment_counter=increment_in_background,
        source=click_source,
        route_label=route_label,
    )
    await publish_live_click(
        redis_client,
        owner_user_id=owner_user_id,
        short_url_id=link_id,
        short_code=short_code,
        domain_id=domain_id,
        domain=resolved_domain,
        title=link_title,
        user_agent=geo_ctx["user_agent"],
        referer=geo_ctx["referer"],
        client_ip=geo_ctx["client_ip"],
        cf_country=geo_ctx["cf_country"],
        x_country=geo_ctx["x_country"],
        cf_city=geo_ctx["cf_city"],
        x_city=geo_ctx["x_city"],
        cf_lat=geo_ctx["cf_lat"],
        cf_lon=geo_ctx["cf_lon"],
        x_lat=geo_ctx["x_lat"],
        x_lon=geo_ctx["x_lon"],
        source=click_source,
        route_label=route_label,
        clicked_at=now,
    )
    if not queued:
        background_tasks.add_task(
            record_click,
            session_factory,
            link_id,
            geo_ctx["user_agent"],
            geo_ctx["referer"],
            geo_ctx["client_ip"],
            geo_ctx["cf_country"],
            geo_ctx["x_country"],
            increment_in_background,
            source=click_source,
            route_label=route_label,
        )

    redirect_res = RedirectResponse(
        url=target_url,
        status_code=302,
        headers={"Cache-Control": "no-store"},
    )
    if should_set_ab_cookie and route_label:
        redirect_res.set_cookie(
            key=f"ab_var_{link_id}",
            value=quote(route_label, safe=""),
            max_age=_AB_COOKIE_TTL_SECONDS,
            httponly=True,
            samesite="lax",
            secure=settings.cookie_secure,
        )
    return redirect_res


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

    # Resolve Smart Routing / A/B Split Variant & Queue telemetry
    routing_rules, ab_variants = await _load_link_routing_dicts(db, link)
    geo_ctx = _extract_geo_and_ua_headers(request)
    target_url, route_label, should_set_ab_cookie = _resolve_destination_for_request(
        link_id=link.id,
        original_url=link.original_url,
        routing_mode=link.routing_mode or "standard",
        routing_rules=routing_rules,
        ab_variants=ab_variants,
        request=request,
        geo_ctx=geo_ctx,
    )

    queued = await enqueue_click_event(
        redis_client,
        short_url_id=link.id,
        user_agent=geo_ctx["user_agent"],
        referer=geo_ctx["referer"],
        client_ip=geo_ctx["client_ip"],
        cf_country=geo_ctx["cf_country"],
        x_country=geo_ctx["x_country"],
        increment_counter=increment_in_background,
        source=payload.source,
        route_label=route_label,
    )
    await publish_live_click(
        redis_client,
        owner_user_id=link.user_id,
        short_url_id=link.id,
        short_code=link.short_code,
        domain_id=link.domain_id,
        domain=None,
        title=link.title,
        user_agent=geo_ctx["user_agent"],
        referer=geo_ctx["referer"],
        client_ip=geo_ctx["client_ip"],
        cf_country=geo_ctx["cf_country"],
        x_country=geo_ctx["x_country"],
        cf_city=geo_ctx["cf_city"],
        x_city=geo_ctx["x_city"],
        cf_lat=geo_ctx["cf_lat"],
        cf_lon=geo_ctx["cf_lon"],
        x_lat=geo_ctx["x_lat"],
        x_lon=geo_ctx["x_lon"],
        source=payload.source,
        route_label=route_label,
        clicked_at=now,
    )
    if not queued:
        background_tasks.add_task(
            record_click,
            session_factory,
            link.id,
            geo_ctx["user_agent"],
            geo_ctx["referer"],
            geo_ctx["client_ip"],
            geo_ctx["cf_country"],
            geo_ctx["x_country"],
            increment_in_background,
            source=payload.source,
            route_label=route_label,
        )

    api_response = APIResponse(
        message=MESSAGE_SUCCESS_LINK_UNLOCKED,
        data={"redirect_url": target_url},
    )
    api_response.set_cookie(
        key=f"link_unlock_{link.id}",
        value=token,
        max_age=settings.LINK_UNLOCK_COOKIE_EXPIRE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    if should_set_ab_cookie and route_label:
        api_response.set_cookie(
            key=f"ab_var_{link.id}",
            value=quote(route_label, safe=""),
            max_age=_AB_COOKIE_TTL_SECONDS,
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

    # Resolve Smart Routing / A/B Split Variant & Queue click telemetry
    routing_rules, ab_variants = await _load_link_routing_dicts(db, link)
    geo_ctx = _extract_geo_and_ua_headers(request)
    target_url, route_label, _should_set_ab_cookie = _resolve_destination_for_request(
        link_id=link.id,
        original_url=link.original_url,
        routing_mode=link.routing_mode or "standard",
        routing_rules=routing_rules,
        ab_variants=ab_variants,
        request=request,
        geo_ctx=geo_ctx,
    )

    queued = await enqueue_click_event(
        redis_client,
        short_url_id=link.id,
        user_agent=geo_ctx["user_agent"],
        referer=geo_ctx["referer"],
        client_ip=geo_ctx["client_ip"],
        cf_country=geo_ctx["cf_country"],
        x_country=geo_ctx["x_country"],
        increment_counter=False,
        source=payload.source,
        route_label=route_label,
    )
    await publish_live_click(
        redis_client,
        owner_user_id=link.user_id,
        short_url_id=link.id,
        short_code=link.short_code,
        domain_id=link.domain_id,
        domain=None,
        title=link.title,
        user_agent=geo_ctx["user_agent"],
        referer=geo_ctx["referer"],
        client_ip=geo_ctx["client_ip"],
        cf_country=geo_ctx["cf_country"],
        x_country=geo_ctx["x_country"],
        cf_city=geo_ctx["cf_city"],
        x_city=geo_ctx["x_city"],
        cf_lat=geo_ctx["cf_lat"],
        cf_lon=geo_ctx["cf_lon"],
        x_lat=geo_ctx["x_lat"],
        x_lon=geo_ctx["x_lon"],
        source=payload.source,
        route_label=route_label,
        clicked_at=now,
    )
    if not queued:
        background_tasks.add_task(
            record_click,
            session_factory,
            link.id,
            geo_ctx["user_agent"],
            geo_ctx["referer"],
            geo_ctx["client_ip"],
            geo_ctx["cf_country"],
            geo_ctx["x_country"],
            False,
            source=payload.source,
            route_label=route_label,
        )

    return APIResponse(
        message=MESSAGE_SUCCESS_LINK_CONSUMED,
        data={"redirect_url": target_url},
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


async def import_links_csv(
    db: AsyncSession,
    redis_client: Any,
    user_id: int,
    file: UploadFile,
) -> APIResponse:
    """Batch-create up to 250 short links from a CSV file with partial-success reporting."""
    raw_bytes = await file.read(_MAX_CSV_BYTES + 1)
    if not raw_bytes or len(raw_bytes) > _MAX_CSV_BYTES:
        raise APIBadRequest(MESSAGE_ERROR_CSV_INVALID, error_code="CSV_INVALID")

    try:
        text_data = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise APIBadRequest(MESSAGE_ERROR_CSV_INVALID, error_code="CSV_INVALID") from exc

    reader = csv.DictReader(io.StringIO(text_data))
    if not reader.fieldnames:
        raise APIBadRequest(MESSAGE_ERROR_CSV_INVALID, error_code="CSV_INVALID")

    norm_fields = {f.strip().lower(): f for f in reader.fieldnames if f}
    url_col = norm_fields.get("original_url") or norm_fields.get("url")
    if not url_col:
        raise APIBadRequest(MESSAGE_ERROR_CSV_MISSING_URL_COL, error_code="CSV_MISSING_URL_COL")

    alias_col = norm_fields.get("custom_alias") or norm_fields.get("alias")
    title_col = norm_fields.get("title")
    tags_col = norm_fields.get("tags")
    max_clicks_col = norm_fields.get("max_clicks")

    raw_rows = list(reader)
    if len(raw_rows) > _MAX_CSV_ROWS:
        raise APIBadRequest(MESSAGE_ERROR_CSV_TOO_MANY_ROWS, error_code="CSV_TOO_MANY_ROWS")

    urls_to_validate = [str(r.get(url_col) or "").strip() for r in raw_rows]
    url_results = await validate_and_normalize_urls_batch(
        urls_to_validate, db=db, redis_client=redis_client
    )

    # Check alias syntax & DB collisions in one query
    candidate_aliases: list[str] = []
    for row in raw_rows:
        raw_alias = str(row.get(alias_col) or "").strip() if alias_col else ""
        if raw_alias:
            candidate_aliases.append(raw_alias.lower())

    taken_aliases: set[str] = set()
    if candidate_aliases:
        taken_rows = (
            await db.execute(
                select(ShortUrl.short_code).where(
                    ShortUrl.domain_id.is_(None),
                    ShortUrl.short_code.in_(candidate_aliases),
                    ShortUrl.deleted.is_(False),
                )
            )
        ).scalars().all()
        taken_aliases = {str(c).lower() for c in taken_rows}

    errors: list[BulkCsvImportRowError] = []
    pending_items: list[tuple[ShortUrl, list[str]]] = []
    seen_codes_in_batch: set[str] = set(taken_aliases)

    for idx, (row, (norm_url, url_err)) in enumerate(
        zip(raw_rows, url_results, strict=True), start=2
    ):
        raw_url = str(row.get(url_col) or "").strip()
        if url_err or not norm_url:
            errors.append(
                BulkCsvImportRowError(
                    row_number=idx,
                    original_url=raw_url[:200],
                    error=url_err or "Invalid destination URL.",
                )
            )
            continue

        raw_alias = str(row.get(alias_col) or "").strip() if alias_col else ""
        short_code: str
        is_custom = False
        if raw_alias:
            try:
                short_code = normalize_and_validate_alias(raw_alias)
            except APIBadRequest as exc:
                errors.append(
                    BulkCsvImportRowError(
                        row_number=idx, original_url=raw_url[:200], error=exc.message
                    )
                )
                continue
            if short_code.lower() in seen_codes_in_batch:
                errors.append(
                    BulkCsvImportRowError(
                        row_number=idx,
                        original_url=raw_url[:200],
                        error=MESSAGE_ERROR_ALIAS_TAKEN,
                    )
                )
                continue
            is_custom = True
        else:
            short_code = ""
            for _ in range(MAX_SHORTCODE_ATTEMPTS):
                cand = generate_short_code()
                if cand.lower() not in RESERVED_SLUGS and cand.lower() not in seen_codes_in_batch:
                    short_code = cand
                    break
            if not short_code:
                errors.append(
                    BulkCsvImportRowError(
                        row_number=idx,
                        original_url=raw_url[:200],
                        error="Could not allocate unique short code.",
                    )
                )
                continue

        seen_codes_in_batch.add(short_code.lower())

        parsed_max: int | None = None
        if max_clicks_col and str(row.get(max_clicks_col) or "").strip():
            try:
                val = int(str(row.get(max_clicks_col)).strip())
                if val < 1:
                    raise ValueError
                parsed_max = val
            except ValueError:
                errors.append(
                    BulkCsvImportRowError(
                        row_number=idx,
                        original_url=raw_url[:200],
                        error="max_clicks must be a positive integer.",
                    )
                )
                continue

        raw_tags_str = str(row.get(tags_col) or "").strip() if tags_col else ""
        try:
            row_tags = _normalize_tag_names(
                [t for t in re.split(r"[;|,]", raw_tags_str) if t.strip()]
            )
        except APIBadRequest as exc:
            errors.append(
                BulkCsvImportRowError(
                    row_number=idx, original_url=raw_url[:200], error=exc.message
                )
            )
            continue

        row_title = (str(row.get(title_col) or "").strip()[:200] or None) if title_col else None
        link_obj = ShortUrl(
            short_code=short_code,
            domain_id=None,
            original_url=norm_url,
            title=row_title,
            is_custom_alias=is_custom,
            user_id=user_id,
            is_active=True,
            max_clicks=parsed_max,
        )
        pending_items.append((link_obj, row_tags))

    created_responses: list[Any] = []
    if pending_items:
        for link_obj, _ in pending_items:
            db.add(link_obj)
        await db.flush()

        for link_obj, row_tags in pending_items:
            tag_items = (
                await _sync_link_tags(db, link_obj.id, user_id, row_tags) if row_tags else []
            )
            created_responses.append(serialize_short_url(link_obj, tags=tag_items))

        await db.commit()
        for link_obj, _ in pending_items:
            await cache_delete_key(redis_client, negative_cache_key(link_obj.short_code))
        await invalidate_user_analytics_cache(redis_client, user_id)

    payload = BulkCsvImportResponse(
        created_count=len(created_responses),
        failed_count=len(errors),
        created_links=created_responses,
        errors=errors,
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_CSV_IMPORTED,
        data=payload.model_dump(mode=STRING_JSON),
    )


async def export_bulk_qr_zip(
    db: AsyncSession,
    user_id: int,
    payload: BulkQrZipRequest,
) -> Response:
    """Generate and return a ZIP archive of QR codes for selected owned links."""
    stmt = (
        select(ShortUrl.short_code, CustomDomain.domain)
        .outerjoin(
            CustomDomain,
            (ShortUrl.domain_id == CustomDomain.id) & (CustomDomain.deleted.is_not(True)),
        )
        .where(
            ShortUrl.id.in_(payload.link_ids),
            ShortUrl.user_id == user_id,
            ShortUrl.deleted.is_not(True),
        )
        .order_by(ShortUrl.created_at.desc())
    )
    rows = list((await db.execute(stmt)).all())
    if not rows:
        raise APIBadRequest(MESSAGE_ERROR_QR_ZIP_EMPTY, error_code="QR_ZIP_EMPTY")

    zip_bytes = generate_qr_zip_bytes(
        [(str(code), str(dom) if dom else None) for code, dom in rows],
        fmt=payload.format,
        size=payload.size,
        fg_color=payload.fg,
        bg_color=payload.bg,
        ecc=payload.ecc,
        preset_logo=payload.preset_logo,
    )
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="snippulse-qrcodes.zip"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


async def list_user_tags(db: AsyncSession, user_id: int) -> APIResponse:
    """List all campaign tags belonging to user_id."""
    stmt = select(Tag).where(Tag.user_id == user_id).order_by(Tag.name.asc())
    tags = (await db.execute(stmt)).scalars().all()
    items = [
        TagItem(id=t.id, name=t.name, color=t.color).model_dump(mode=STRING_JSON)
        for t in tags
    ]
    return APIResponse(message=MESSAGE_SUCCESS_TAGS_FETCHED, data=items)


async def delete_user_tag(
    db: AsyncSession,
    redis_client: Any,
    tag_id: int,
    user_id: int,
) -> APIResponse:
    """Delete an owned campaign tag (cascades ShortUrlTag associations)."""
    stmt = select(Tag).where(Tag.id == tag_id, Tag.user_id == user_id)
    tag = (await db.execute(stmt)).scalar_one_or_none()
    if tag is None:
        raise APINotFound(MESSAGE_ERROR_TAG_NOT_FOUND, error_code="TAG_NOT_FOUND")
    await db.delete(tag)
    await db.commit()
    await invalidate_user_analytics_cache(redis_client, user_id)
    return APIResponse(message=MESSAGE_SUCCESS_TAG_DELETED, data=None)
