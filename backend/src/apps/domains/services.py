"""Core business logic for custom domains."""

import ipaddress
import re
import secrets
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.admin.helpers import host_matches_domain
from apps.domains import helpers as domain_helpers
from apps.domains.helpers import (
    DnsLookupFn,
    custom_domain_cache_key,
    evict_domain_cache,
    is_primary_host,
)
from apps.domains.schemas import (
    CreateCustomDomainRequest,
    CustomDomainResponse,
    ResolveRootResponse,
    UpdateCustomDomainRequest,
    VerifyCustomDomainResponse,
)
from apps.links.helpers import link_cache_key
from core.config import settings
from core.constants.messages.success.domains import (
    MESSAGE_SUCCESS_DOMAIN_CREATED,
    MESSAGE_SUCCESS_DOMAIN_DELETED,
    MESSAGE_SUCCESS_DOMAIN_ROOT_RESOLVED,
    MESSAGE_SUCCESS_DOMAIN_UPDATED,
    MESSAGE_SUCCESS_DOMAIN_VERIFIED,
    MESSAGE_SUCCESS_DOMAINS_LISTED,
)
from core.constants.messages.validation_errors.domains import (
    MESSAGE_ERROR_DOMAIN_BLOCKED,
    MESSAGE_ERROR_DOMAIN_DISALLOWED,
    MESSAGE_ERROR_DOMAIN_EXISTS,
    MESSAGE_ERROR_DOMAIN_INVALID,
    MESSAGE_ERROR_DOMAIN_NOT_FOUND,
    MESSAGE_ERROR_DOMAIN_QUOTA_EXCEEDED,
    MESSAGE_ERROR_DOMAIN_TAKEN,
    MESSAGE_ERROR_FALLBACK_URL_LOOP,
)
from core.constants.reserved_slugs import STRING_JSON
from core.helpers.base import utc_now
from core.helpers.url_validator import validate_and_normalize_url
from core.logging_config import Log
from core.models import BlockedDomain, CustomDomain, ShortUrl, User
from core.redis import cache_delete_key, cache_get_json, cache_set_json
from core.response import APIBadRequest, APINotFound, APIResponse

_DOMAIN_LABEL_REGEX = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


def normalize_domain_name(raw: str) -> str:
    """Validate and normalize FQDN format, rejecting IPs, invalid chars, or primary hosts."""
    cleaned = raw.strip().rstrip(".").lower()
    if not cleaned or len(cleaned) > 253 or "." not in cleaned:
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")

    # Reject IPv4 / IPv6 addresses
    try:
        ipaddress.ip_address(cleaned)
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")
    except ValueError:
        pass

    # Validate IDNA / Punycode labels
    try:
        ascii_domain = cleaned.encode("idna").decode("ascii")
    except Exception as exc:
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN") from exc

    labels = ascii_domain.split(".")
    if len(labels) < 2:
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")

    for label in labels:
        if not label or len(label) > 63 or not _DOMAIN_LABEL_REGEX.match(label):
            raise APIBadRequest(MESSAGE_ERROR_DOMAIN_INVALID, error_code="INVALID_DOMAIN")

    if is_primary_host(ascii_domain):
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_DISALLOWED, error_code="DOMAIN_DISALLOWED")

    return ascii_domain


async def _validate_fallback_url(
    url: str | None,
    domain: str,
    db: AsyncSession,
    redis_client: Any,
) -> str | None:
    """Validate fallback destination URL and prevent self-referential redirect loops."""
    if not url or not url.strip():
        return None

    normalized = await validate_and_normalize_url(url.strip(), db=db, redis_client=redis_client)
    parsed = urlsplit(normalized)
    hostname = (parsed.hostname or "").lower().rstrip(".")

    if hostname == domain or hostname.endswith(f".{domain}"):
        raise APIBadRequest(MESSAGE_ERROR_FALLBACK_URL_LOOP, error_code="FALLBACK_REDIRECT_LOOP")

    return normalized


def serialize_custom_domain(
    domain: CustomDomain,
    links_count: int = 0,
) -> CustomDomainResponse:
    """Serialize CustomDomain entity with copyable DNS configuration records."""
    return CustomDomainResponse(
        id=domain.id,
        domain=domain.domain,
        is_verified=domain.is_verified,
        verified_at=domain.verified_at,
        last_checked_at=domain.last_checked_at,
        last_check_error=domain.last_check_error,
        is_active=domain.is_active,
        root_redirect_url=domain.root_redirect_url,
        custom_404_url=domain.custom_404_url,
        links_count=links_count,
        created_at=domain.created_at,
        updated_at=domain.updated_at,
        cname_target=settings.CUSTOM_DOMAIN_CNAME_TARGET,
        txt_host=f"_snippulse-verify.{domain.domain}",
        txt_value=domain.verification_token,
    )


async def create_custom_domain(
    db: AsyncSession,
    redis_client: Any,
    current_user: User,
    payload: CreateCustomDomainRequest,
) -> APIResponse:
    """Register a new custom domain under the authenticated user with verification token."""
    # 1. Enforce quota
    count_stmt = select(func.count(CustomDomain.id)).where(
        CustomDomain.user_id == current_user.id,
        CustomDomain.deleted.is_not(True),
    )
    current_count = (await db.execute(count_stmt)).scalar_one() or 0
    if current_count >= settings.MAX_CUSTOM_DOMAINS_PER_USER:
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_QUOTA_EXCEEDED, error_code="DOMAIN_QUOTA_EXCEEDED")

    domain = normalize_domain_name(payload.domain)

    # 2. Check blocklist
    blocked_stmt = select(BlockedDomain)
    blocked_domains = (await db.execute(blocked_stmt)).scalars().all()
    for b in blocked_domains:
        if host_matches_domain(domain, b.domain):
            raise APIBadRequest(MESSAGE_ERROR_DOMAIN_BLOCKED, error_code="DOMAIN_BLOCKED")

    # 3. Check duplicate for caller
    chk_own = select(CustomDomain).where(
        CustomDomain.user_id == current_user.id,
        CustomDomain.domain == domain,
        CustomDomain.deleted.is_not(True),
    )
    if (await db.execute(chk_own)).scalar_one_or_none() is not None:
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_EXISTS, error_code="DOMAIN_ALREADY_EXISTS")

    # 4. Check if verified by another user
    chk_other = select(CustomDomain).where(
        CustomDomain.domain == domain,
        CustomDomain.is_verified.is_(True),
        CustomDomain.deleted.is_not(True),
    )
    if (await db.execute(chk_other)).scalar_one_or_none() is not None:
        raise APIBadRequest(MESSAGE_ERROR_DOMAIN_TAKEN, error_code="DOMAIN_ALREADY_CLAIMED")

    root_redirect_url = await _validate_fallback_url(
        payload.root_redirect_url, domain, db, redis_client
    )
    custom_404_url = await _validate_fallback_url(payload.custom_404_url, domain, db, redis_client)

    verification_token = f"sp-verify={secrets.token_hex(20)}"
    new_domain = CustomDomain(
        user_id=current_user.id,
        domain=domain,
        verification_token=verification_token,
        is_verified=False,
        is_active=True,
        root_redirect_url=root_redirect_url,
        custom_404_url=custom_404_url,
    )
    db.add(new_domain)
    await db.commit()
    await db.refresh(new_domain)

    Log.info("Custom domain created", extra={"user_id": current_user.id, "domain": domain})
    response_data = serialize_custom_domain(new_domain, links_count=0)
    return APIResponse(
        message=MESSAGE_SUCCESS_DOMAIN_CREATED,
        data=response_data.model_dump(mode=STRING_JSON),
        status_code=201,
    )


async def list_custom_domains(
    db: AsyncSession,
    current_user: User,
    verified_only: bool = False,
) -> APIResponse:
    """Fetch user's custom domains with active link counts."""
    stmt = (
        select(CustomDomain, func.count(ShortUrl.id).label("links_count"))
        .outerjoin(
            ShortUrl,
            (ShortUrl.domain_id == CustomDomain.id) & (ShortUrl.deleted.is_not(True)),
        )
        .where(
            CustomDomain.user_id == current_user.id,
            CustomDomain.deleted.is_not(True),
        )
        .group_by(CustomDomain.id)
        .order_by(CustomDomain.created_at.desc())
    )

    if verified_only:
        stmt = stmt.where(CustomDomain.is_verified.is_(True))

    rows = (await db.execute(stmt)).all()
    domains: list[dict[str, Any]] = [
        serialize_custom_domain(row[0], links_count=row[1] or 0).model_dump(mode=STRING_JSON)
        for row in rows
    ]

    return APIResponse(
        message=MESSAGE_SUCCESS_DOMAINS_LISTED,
        data=domains,
    )


async def verify_custom_domain(
    db: AsyncSession,
    redis_client: Any,
    current_user: User,
    domain_id: int,
    dns_lookup_fn: DnsLookupFn | None = None,
) -> APIResponse:
    """Verify TXT and CNAME DNS configuration for custom domain."""
    stmt = select(CustomDomain).where(
        CustomDomain.id == domain_id,
        CustomDomain.user_id == current_user.id,
        CustomDomain.deleted.is_not(True),
    )
    domain = (await db.execute(stmt)).scalar_one_or_none()
    if domain is None:
        raise APINotFound(MESSAGE_ERROR_DOMAIN_NOT_FOUND, error_code="DOMAIN_NOT_FOUND")

    lookup = dns_lookup_fn or domain_helpers.default_doh_lookup

    txt_host = f"_snippulse-verify.{domain.domain}"
    txt_records = await lookup(txt_host, "TXT")
    cname_records = await lookup(domain.domain, "CNAME")

    txt_verified = any(domain.verification_token in r for r in txt_records)
    cname_target = settings.CUSTOM_DOMAIN_CNAME_TARGET.lower().rstrip(".")
    cname_verified = any(cname_target in r.lower().rstrip(".") for r in cname_records)

    now_dt = utc_now()
    domain.last_checked_at = now_dt

    if txt_verified and cname_verified:
        # Re-check race condition against another user claiming it
        chk_other = select(CustomDomain).where(
            CustomDomain.domain == domain.domain,
            CustomDomain.is_verified.is_(True),
            CustomDomain.id != domain.id,
            CustomDomain.deleted.is_not(True),
        )
        if (await db.execute(chk_other)).scalar_one_or_none() is not None:
            domain.last_check_error = MESSAGE_ERROR_DOMAIN_TAKEN
            await db.commit()
            result = VerifyCustomDomainResponse(
                verified=False,
                txt_verified=txt_verified,
                cname_verified=cname_verified,
                message=MESSAGE_ERROR_DOMAIN_TAKEN,
                domain=domain.domain,
            )
            return APIResponse(
                message=MESSAGE_ERROR_DOMAIN_TAKEN,
                data=result.model_dump(mode=STRING_JSON),
            )

        domain.is_verified = True
        domain.verified_at = now_dt
        domain.last_check_error = None
        await db.commit()
        await db.refresh(domain)

        # Cache routing info in Redis
        cache_data = {
            "id": domain.id,
            "domain": domain.domain,
            "root_redirect_url": domain.root_redirect_url,
            "custom_404_url": domain.custom_404_url,
            "is_active": domain.is_active,
        }
        await cache_set_json(
            redis_client,
            custom_domain_cache_key(domain.domain),
            cache_data,
            settings.CUSTOM_DOMAIN_CACHE_TTL_SECONDS,
        )

        Log.info("Custom domain verified", extra={"domain_id": domain.id, "domain": domain.domain})
        result = VerifyCustomDomainResponse(
            verified=True,
            txt_verified=True,
            cname_verified=True,
            message=MESSAGE_SUCCESS_DOMAIN_VERIFIED,
            domain=domain.domain,
        )
        return APIResponse(
            message=MESSAGE_SUCCESS_DOMAIN_VERIFIED,
            data=result.model_dump(mode=STRING_JSON),
        )

    # Verification failure
    if not txt_verified and not cname_verified:
        err_msg = "Both TXT verification record and CNAME record are missing or incorrect"
    elif not txt_verified:
        err_msg = f"TXT record {txt_host} did not match verification token"
    else:
        target = settings.CUSTOM_DOMAIN_CNAME_TARGET
        err_msg = f"CNAME record {domain.domain} did not point to {target}"

    domain.last_check_error = err_msg
    await db.commit()

    Log.warning(
        "Custom domain verification failed",
        extra={"domain_id": domain.id, "error": err_msg},
    )
    result = VerifyCustomDomainResponse(
        verified=False,
        txt_verified=txt_verified,
        cname_verified=cname_verified,
        message=err_msg,
        domain=domain.domain,
    )
    return APIResponse(message=err_msg, data=result.model_dump(mode=STRING_JSON))


async def update_custom_domain(
    db: AsyncSession,
    redis_client: Any,
    current_user: User,
    domain_id: int,
    payload: UpdateCustomDomainRequest,
) -> APIResponse:
    """Update custom domain configuration and invalidate routing caches."""
    stmt = select(CustomDomain).where(
        CustomDomain.id == domain_id,
        CustomDomain.user_id == current_user.id,
        CustomDomain.deleted.is_not(True),
    )
    domain = (await db.execute(stmt)).scalar_one_or_none()
    if domain is None:
        raise APINotFound(MESSAGE_ERROR_DOMAIN_NOT_FOUND, error_code="DOMAIN_NOT_FOUND")

    if payload.is_active is not None:
        domain.is_active = payload.is_active

    if payload.root_redirect_url is not None:
        if not payload.root_redirect_url.strip():
            domain.root_redirect_url = None
        else:
            domain.root_redirect_url = await _validate_fallback_url(
                payload.root_redirect_url, domain.domain, db, redis_client
            )

    if payload.custom_404_url is not None:
        if not payload.custom_404_url.strip():
            domain.custom_404_url = None
        else:
            domain.custom_404_url = await _validate_fallback_url(
                payload.custom_404_url, domain.domain, db, redis_client
            )

    await db.commit()
    await db.refresh(domain)
    await evict_domain_cache(redis_client, domain.domain)

    # Re-fetch link count
    count_stmt = select(func.count(ShortUrl.id)).where(
        ShortUrl.domain_id == domain.id,
        ShortUrl.deleted.is_not(True),
    )
    links_count = (await db.execute(count_stmt)).scalar_one() or 0

    return APIResponse(
        message=MESSAGE_SUCCESS_DOMAIN_UPDATED,
        data=serialize_custom_domain(domain, links_count=links_count).model_dump(mode=STRING_JSON),
    )


async def delete_custom_domain(
    db: AsyncSession,
    redis_client: Any,
    current_user: User,
    domain_id: int,
) -> APIResponse:
    """Soft-delete custom domain, archive attached links, and evict all associated caches."""
    stmt = select(CustomDomain).where(
        CustomDomain.id == domain_id,
        CustomDomain.user_id == current_user.id,
        CustomDomain.deleted.is_not(True),
    )
    domain = (await db.execute(stmt)).scalar_one_or_none()
    if domain is None:
        raise APINotFound(MESSAGE_ERROR_DOMAIN_NOT_FOUND, error_code="DOMAIN_NOT_FOUND")

    now_dt = utc_now()
    domain.deleted = True
    domain.is_active = False
    domain.updated_at = now_dt

    # Archive attached links without clearing domain_id (prevents leaking to default domain)
    links_stmt = select(ShortUrl).where(
        ShortUrl.domain_id == domain.id,
        ShortUrl.deleted.is_not(True),
    )
    attached_links = (await db.execute(links_stmt)).scalars().all()
    for link in attached_links:
        link.deleted = True
        link.is_active = False
        link.updated_at = now_dt
        await cache_delete_key(redis_client, link_cache_key(link.short_code, domain_id=domain.id))

    await db.commit()
    await evict_domain_cache(redis_client, domain.domain)

    Log.info(
        "Custom domain deleted and attached links archived",
        extra={
            "domain_id": domain.id,
            "domain": domain.domain,
            "archived_links_count": len(attached_links),
        },
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_DOMAIN_DELETED,
        data={"archived_links_count": len(attached_links)},
    )


async def resolve_custom_domain_root(
    db: AsyncSession,
    redis_client: Any,
    host: str,
) -> APIResponse:
    """Resolve custom domain root redirect and custom 404 configurations for edge routing."""
    cleaned = host.strip().lower().rstrip(".")
    if is_primary_host(cleaned):
        res = ResolveRootResponse(found=False)
        return APIResponse(
            message=MESSAGE_SUCCESS_DOMAIN_ROOT_RESOLVED,
            data=res.model_dump(mode=STRING_JSON),
        )

    # Check cache
    cache_key = custom_domain_cache_key(cleaned)
    cached = await cache_get_json(redis_client, cache_key)
    if cached is not None:
        if cached.get("missing"):
            res = ResolveRootResponse(found=False)
            return APIResponse(
                message=MESSAGE_SUCCESS_DOMAIN_ROOT_RESOLVED,
                data=res.model_dump(mode=STRING_JSON),
            )
        res = ResolveRootResponse(
            found=True,
            root_redirect_url=cached.get("root_redirect_url"),
            custom_404_url=cached.get("custom_404_url"),
        )
        return APIResponse(
            message=MESSAGE_SUCCESS_DOMAIN_ROOT_RESOLVED,
            data=res.model_dump(mode=STRING_JSON),
        )

    stmt = select(CustomDomain).where(
        CustomDomain.domain == cleaned,
        CustomDomain.is_verified.is_(True),
        CustomDomain.is_active.is_(True),
        CustomDomain.deleted.is_not(True),
    )
    domain = (await db.execute(stmt)).scalar_one_or_none()
    if domain is None:
        await cache_set_json(
            redis_client,
            cache_key,
            {"missing": True},
            settings.REDIS_NEGATIVE_TTL_SECONDS,
        )
        res = ResolveRootResponse(found=False)
        return APIResponse(
            message=MESSAGE_SUCCESS_DOMAIN_ROOT_RESOLVED,
            data=res.model_dump(mode=STRING_JSON),
        )

    cache_data = {
        "id": domain.id,
        "domain": domain.domain,
        "root_redirect_url": domain.root_redirect_url,
        "custom_404_url": domain.custom_404_url,
        "is_active": domain.is_active,
    }
    await cache_set_json(
        redis_client,
        cache_key,
        cache_data,
        settings.CUSTOM_DOMAIN_CACHE_TTL_SECONDS,
    )

    res = ResolveRootResponse(
        found=True,
        root_redirect_url=domain.root_redirect_url,
        custom_404_url=domain.custom_404_url,
    )
    return APIResponse(
        message=MESSAGE_SUCCESS_DOMAIN_ROOT_RESOLVED,
        data=res.model_dump(mode=STRING_JSON),
    )
