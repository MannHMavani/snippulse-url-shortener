"""Strict URL validation, self-loop protection, and DNS/IP SSRF blocking."""

import asyncio
import html
import ipaddress
import re
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import settings
from core.constants.messages.validation_errors.links import (
    MESSAGE_ERROR_URL_BLOCKED_SAFETY,
    MESSAGE_ERROR_URL_CREDENTIALS,
    MESSAGE_ERROR_URL_INVALID,
    MESSAGE_ERROR_URL_SELF_LOOP,
    MESSAGE_ERROR_URL_TOO_LONG,
    MESSAGE_ERROR_URL_UNSAFE_HOST,
)
from core.helpers.security import sha256_hex
from core.logging_config import Log
from core.models import BlockedDomain
from core.redis import cache_get_json, cache_set_json
from core.response import APIBadRequest

MAX_URL_LENGTH = 2048
BLOCKED_DOMAINS_CACHE_KEY = "blocked_domains:all"
_BLOCKED_DOMAINS_TTL_SECONDS = 300
_DNS_CACHE_TTL_SECONDS = 300
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")

_STATIC_MALICIOUS_DOMAINS = frozenset(
    {
        "malware.testing.google.test",
        "testsafebrowsing.appspot.com",
        "phishing.example.invalid",
    }
)

_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata",
        "metadata.google.internal",
        "169.254.169.254",
    }
)

_BLOCKED_SUFFIXES = (
    ".local",
    ".internal",
    ".localhost",
    ".localdomain",
    ".arpa",
)

DnsResolver = Callable[[str], Awaitable[list[str]]]


def _is_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True strictly for globally routable public IPs."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _is_public_ip(ip.ipv4_mapped)
    if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NETWORK:
        return False
    return (
        ip.is_global
        and not ip.is_private
        and not ip.is_loopback
        and not ip.is_link_local
        and not ip.is_multicast
        and not ip.is_reserved
        and not ip.is_unspecified
    )


async def default_resolve_host_ips(host: str) -> list[str]:
    """Resolve host to IP addresses with a bounded 2-second timeout."""
    loop = asyncio.get_running_loop()
    try:
        infos = await asyncio.wait_for(
            loop.getaddrinfo(host, None, type=socket.SOCK_STREAM),
            timeout=2.0,
        )
    except (OSError, TimeoutError):
        return []

    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr and isinstance(sockaddr[0], str):
            ip_str = sockaddr[0].split("%")[0]  # Strip IPv6 scope ID if present
            if ip_str not in ips:
                ips.append(ip_str)
    return ips


def _validate_host_syntax_and_ip(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Validate hostname rules; return parsed IP if literal, else None."""
    if not host or len(host) > 253:
        raise APIBadRequest(MESSAGE_ERROR_URL_INVALID, error_code="INVALID_URL")

    if host in _BLOCKED_HOSTNAMES or host.endswith(_BLOCKED_SUFFIXES):
        raise APIBadRequest(MESSAGE_ERROR_URL_UNSAFE_HOST, error_code="UNSAFE_HOST")

    if host in settings.internal_hosts:
        raise APIBadRequest(MESSAGE_ERROR_URL_SELF_LOOP, error_code="SELF_LOOP_URL")

    # Reject integer/hex IPv4 obfuscations like 2130706433 or 0x7f000001
    if host.isdigit() or host.startswith("0x"):
        raise APIBadRequest(MESSAGE_ERROR_URL_UNSAFE_HOST, error_code="UNSAFE_HOST")

    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None

    if ip is not None:
        if not _is_public_ip(ip):
            raise APIBadRequest(MESSAGE_ERROR_URL_UNSAFE_HOST, error_code="UNSAFE_HOST")
        return ip

    try:
        ascii_host = host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise APIBadRequest(MESSAGE_ERROR_URL_INVALID, error_code="INVALID_URL") from exc

    if "." not in ascii_host or ".." in ascii_host:
        raise APIBadRequest(MESSAGE_ERROR_URL_INVALID, error_code="INVALID_URL")

    return None


def _domain_candidates(host: str) -> list[str]:
    """Return host and all parent domain suffixes for blocklist matching."""
    parts = host.split(".")
    return [".".join(parts[i:]) for i in range(len(parts)) if "." in ".".join(parts[i:])]


@dataclass
class UrlReputationResult:
    """Reputation inspection breakdown across static, DB blocklist, and Safe Browsing."""

    safe: bool
    blocked_by: Literal["static", "blocklist", "safe_browsing"] | None = None
    matched_domain: str | None = None
    threat_types: list[str] = field(default_factory=list)
    safe_browsing_configured: bool = False
    safe_browsing_status: Literal["clean", "threat", "unconfigured", "error"] = "unconfigured"
    details: str | None = None


async def inspect_url_reputation(
    normalized_url: str,
    host: str,
    db: AsyncSession | None = None,
    redis_client: Any = None,
    bypass_cache: bool = False,
    blocked_domains_override: set[str] | None = None,
) -> UrlReputationResult:
    """Inspect URL against static malicious domains, DB blocklist, and Google Safe Browsing."""
    api_key = settings.SAFE_BROWSING_API_KEY.strip()
    configured = bool(api_key)

    # 1. Static malicious domains check
    candidates = _domain_candidates(host)
    for dom in candidates:
        if dom in _STATIC_MALICIOUS_DOMAINS:
            return UrlReputationResult(
                safe=False,
                blocked_by="static",
                matched_domain=dom,
                threat_types=["MALWARE"],
                safe_browsing_configured=configured,
                safe_browsing_status="threat",
                details=f"Host matches static known-malicious test domain: {dom}",
            )

    # 2. Database custom blocklist check (Redis-cached in non-test environments)
    if blocked_domains_override is not None and candidates:
        for dom in candidates:
            if dom in blocked_domains_override:
                return UrlReputationResult(
                    safe=False,
                    blocked_by="blocklist",
                    matched_domain=dom,
                    threat_types=["BLOCKED_DOMAIN"],
                    safe_browsing_configured=configured,
                    safe_browsing_status="threat",
                    details=f"Host matches administrator blocked domain: {dom}",
                )
    elif db is not None and candidates:
        matched_db_domain: str | None = None
        cached_domains: list[str] | None = None
        use_cache = redis_client is not None and settings.ENVIRONMENT != "test"
        if use_cache:
            cached_payload = await cache_get_json(redis_client, BLOCKED_DOMAINS_CACHE_KEY)
            if isinstance(cached_payload, dict) and isinstance(cached_payload.get("domains"), list):
                cached_domains = cached_payload["domains"]

        if cached_domains is not None:
            blocked_set = set(cached_domains)
            for dom in candidates:
                if dom in blocked_set:
                    matched_db_domain = dom
                    break
        else:
            if use_cache:
                all_domains = list(
                    (await db.execute(select(BlockedDomain.domain))).scalars().all()
                )
                await cache_set_json(
                    redis_client,
                    BLOCKED_DOMAINS_CACHE_KEY,
                    {"domains": all_domains},
                    _BLOCKED_DOMAINS_TTL_SECONDS,
                )
                blocked_set = set(all_domains)
                for dom in candidates:
                    if dom in blocked_set:
                        matched_db_domain = dom
                        break
            else:
                stmt = (
                    select(BlockedDomain.domain)
                    .where(BlockedDomain.domain.in_(candidates))
                    .limit(1)
                )
                matched_db_domain = (await db.execute(stmt)).scalar_one_or_none()

        if matched_db_domain is not None:
            return UrlReputationResult(
                safe=False,
                blocked_by="blocklist",
                matched_domain=matched_db_domain,
                threat_types=["BLOCKED_DOMAIN"],
                safe_browsing_configured=configured,
                safe_browsing_status="threat",
                details=f"Host matches administrator blocked domain: {matched_db_domain}",
            )

    # 3. Google Safe Browsing Lookup
    if not configured:
        return UrlReputationResult(
            safe=True,
            safe_browsing_configured=False,
            safe_browsing_status="unconfigured",
            details="Google Safe Browsing is not configured (API key missing).",
        )

    cache_key = f"sb:{sha256_hex(normalized_url)}"
    if not bypass_cache:
        cached = await cache_get_json(redis_client, cache_key)
        if cached is not None:
            if cached.get("blocked"):
                threat_types = cached.get("threat_types") or ["MALWARE"]
                return UrlReputationResult(
                    safe=False,
                    blocked_by="safe_browsing",
                    threat_types=threat_types,
                    safe_browsing_configured=True,
                    safe_browsing_status="threat",
                    details=f"Matched cached Safe Browsing threats: {', '.join(threat_types)}",
                )
            return UrlReputationResult(
                safe=True,
                safe_browsing_configured=True,
                safe_browsing_status="clean",
                details="Cached Safe Browsing result: clean",
            )

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.post(
                f"https://safebrowsing.googleapis.com/v4/threatMatches:find?key={api_key}",
                json={
                    "client": {"clientId": "snippulse", "clientVersion": "1.0.0"},
                    "threatInfo": {
                        "threatTypes": ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE"],
                        "platformTypes": ["ANY_PLATFORM"],
                        "threatEntryTypes": ["URL"],
                        "threatEntries": [{"url": normalized_url}],
                    },
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                matches = data.get("matches") or []
                threat_types = sorted({m.get("threatType") for m in matches if m.get("threatType")})
                is_blocked = bool(matches)
                await cache_set_json(
                    redis_client,
                    cache_key,
                    {"blocked": is_blocked, "threat_types": threat_types},
                    3600,
                )
                if is_blocked:
                    return UrlReputationResult(
                        safe=False,
                        blocked_by="safe_browsing",
                        threat_types=threat_types,
                        safe_browsing_configured=True,
                        safe_browsing_status="threat",
                        details=f"Safe Browsing matched threats: {', '.join(threat_types)}",
                    )
                return UrlReputationResult(
                    safe=True,
                    safe_browsing_configured=True,
                    safe_browsing_status="clean",
                    details="Safe Browsing verified clean.",
                )
            Log.warning(
                "Safe Browsing API returned non-200",
                extra={"status_code": resp.status_code},
            )
            return UrlReputationResult(
                safe=True,
                safe_browsing_configured=True,
                safe_browsing_status="error",
                details=f"Safe Browsing lookup returned HTTP {resp.status_code}",
            )
    except Exception as exc:
        Log.warning("Safe Browsing check failed", extra={"error": type(exc).__name__})
        return UrlReputationResult(
            safe=True,
            safe_browsing_configured=True,
            safe_browsing_status="error",
            details=f"Safe Browsing error: {type(exc).__name__}",
        )


async def check_url_reputation(
    normalized_url: str,
    host: str,
    db: AsyncSession | None = None,
    redis_client: Any = None,
    blocked_domains_override: set[str] | None = None,
) -> None:
    """Enforce static/DB domain blocklists and optional Safe Browsing threat check."""
    result = await inspect_url_reputation(
        normalized_url=normalized_url,
        host=host,
        db=db,
        redis_client=redis_client,
        bypass_cache=False,
        blocked_domains_override=blocked_domains_override,
    )
    if not result.safe:
        if result.blocked_by == "static":
            raise APIBadRequest(MESSAGE_ERROR_URL_BLOCKED_SAFETY, error_code="UNSAFE_DESTINATION")
        if result.blocked_by == "blocklist":
            raise APIBadRequest(MESSAGE_ERROR_URL_BLOCKED_SAFETY, error_code="BLOCKED_DOMAIN")
        if result.blocked_by == "safe_browsing":
            raise APIBadRequest(MESSAGE_ERROR_URL_BLOCKED_SAFETY, error_code="SAFE_BROWSING_BLOCK")
        raise APIBadRequest(MESSAGE_ERROR_URL_BLOCKED_SAFETY, error_code="UNSAFE_DESTINATION")



async def validate_and_normalize_url(
    raw_url: str,
    resolver: DnsResolver | None = None,
    db: AsyncSession | None = None,
    redis_client: Any = None,
    blocked_domains_override: set[str] | None = None,
) -> str:
    """Validate scheme, length, credentials, self-loops, DNS IPs, and URL reputation."""
    cleaned = (raw_url or "").strip()
    if not cleaned:
        raise APIBadRequest(MESSAGE_ERROR_URL_INVALID, error_code="INVALID_URL")

    if len(cleaned) > MAX_URL_LENGTH:
        raise APIBadRequest(MESSAGE_ERROR_URL_TOO_LONG, error_code="URL_TOO_LONG")

    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise APIBadRequest(MESSAGE_ERROR_URL_INVALID, error_code="INVALID_URL")

    try:
        parsed = urlsplit(cleaned)
    except ValueError as exc:
        raise APIBadRequest(MESSAGE_ERROR_URL_INVALID, error_code="INVALID_URL") from exc

    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
        raise APIBadRequest(MESSAGE_ERROR_URL_INVALID, error_code="INVALID_URL")

    if parsed.username is not None or parsed.password is not None:
        raise APIBadRequest(MESSAGE_ERROR_URL_CREDENTIALS, error_code="URL_CREDENTIALS_FORBIDDEN")

    host = parsed.hostname.rstrip(".").lower()
    ip_literal = _validate_host_syntax_and_ip(host)

    if ip_literal is None:
        dns_key = f"dns:safe:{host}"
        use_dns_cache = (
            resolver is None and redis_client is not None and settings.ENVIRONMENT != "test"
        )
        resolved_ips: list[str] | None = None
        if use_dns_cache:
            cached_dns = await cache_get_json(redis_client, dns_key)
            if isinstance(cached_dns, dict) and isinstance(cached_dns.get("ips"), list):
                resolved_ips = [str(ip) for ip in cached_dns["ips"] if isinstance(ip, str)]

        if resolved_ips is None:
            dns_fn = resolver or default_resolve_host_ips
            resolved_ips = await dns_fn(host)
            if not resolved_ips:
                raise APIBadRequest(MESSAGE_ERROR_URL_UNSAFE_HOST, error_code="UNRESOLVABLE_HOST")

        for ip_str in resolved_ips:
            try:
                resolved_ip = ipaddress.ip_address(ip_str)
            except ValueError as exc:
                raise APIBadRequest(
                    MESSAGE_ERROR_URL_UNSAFE_HOST,
                    error_code="UNSAFE_HOST",
                ) from exc
            if not _is_public_ip(resolved_ip):
                raise APIBadRequest(MESSAGE_ERROR_URL_UNSAFE_HOST, error_code="UNSAFE_HOST")

        if use_dns_cache:
            await cache_set_json(
                redis_client,
                dns_key,
                {"ips": resolved_ips},
                _DNS_CACHE_TTL_SECONDS,
            )

    # Validate port range if explicitly specified
    try:
        _ = parsed.port
    except ValueError as exc:
        raise APIBadRequest(MESSAGE_ERROR_URL_INVALID, error_code="INVALID_URL") from exc

    normalized = urlunsplit(
        (scheme, parsed.netloc, parsed.path or "", parsed.query, parsed.fragment)
    )
    await check_url_reputation(
        normalized,
        host,
        db=db,
        redis_client=redis_client,
        blocked_domains_override=blocked_domains_override,
    )
    return normalized


async def validate_and_normalize_urls_batch(
    raw_urls: list[str],
    *,
    db: AsyncSession | None = None,
    redis_client: Any = None,
    max_concurrency: int = 10,
) -> list[tuple[str | None, str | None]]:
    """Validate a batch of URLs concurrently without sharing AsyncSession across tasks.

    Returns a list of `(normalized_url, error_message)` matching `raw_urls` order.
    """
    if not raw_urls:
        return []

    blocked_set: set[str] | None = None
    if db is not None:
        blocked_set = set((await db.execute(select(BlockedDomain.domain))).scalars().all())

    sem = asyncio.Semaphore(max(1, max_concurrency))

    async def _check_one(url: str) -> tuple[str | None, str | None]:
        async with sem:
            try:
                norm = await validate_and_normalize_url(
                    url,
                    db=None,
                    redis_client=redis_client,
                    blocked_domains_override=blocked_set,
                )
                return (norm, None)
            except APIBadRequest as exc:
                return (None, exc.message)
            except Exception:
                return (None, MESSAGE_ERROR_URL_INVALID)

    return list(await asyncio.gather(*(_check_one(u) for u in raw_urls)))


_TITLE_PATTERN = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_OG_TITLE_PATTERN = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?:og:title|twitter:title)["\'][^>]+content=["\'](.*?)["\']',
    re.IGNORECASE | re.DOTALL,
)
_OG_DESC_PATTERN = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?:og:description|description|twitter:description)["\'][^>]+content=["\'](.*?)["\']',
    re.IGNORECASE | re.DOTALL,
)
_OG_IMAGE_PATTERN = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?:og:image|og:image:url|twitter:image)["\'][^>]+content=["\'](.*?)["\']',
    re.IGNORECASE | re.DOTALL,
)


def _clean_meta_text(raw: str | None, max_len: int) -> str | None:
    if not raw:
        return None
    cleaned = re.sub(r"\s+", " ", html.unescape(raw)).strip()
    return cleaned[:max_len] if cleaned else None


async def fetch_safe_url_metadata(
    raw_url: str,
    db: AsyncSession,
    redis_client: Any = None,
) -> dict[str, str | None]:
    """Fetch Open Graph title, description, and image URL from an SSRF-validated public URL."""
    current_url = await validate_and_normalize_url(raw_url, db=db, redis_client=redis_client)
    headers = {
        "User-Agent": "SnipPulse-Bot/1.0 (+https://snippulse.local/bot)",
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    }

    html_content = ""
    async with httpx.AsyncClient(timeout=3.5, verify=True, follow_redirects=False) as client:
        for _ in range(3):
            try:
                resp = await client.get(current_url, headers=headers)
            except Exception:
                break

            if resp.status_code in (301, 302, 303, 307, 308):
                loc = resp.headers.get("location")
                if not loc:
                    break
                next_url = urljoin(current_url, loc.strip())
                try:
                    current_url = await validate_and_normalize_url(
                        next_url, db=db, redis_client=redis_client
                    )
                except Exception:
                    break
                continue

            if resp.status_code == 200:
                c_type = resp.headers.get("content-type", "").lower()
                if "text/html" in c_type or "xhtml" in c_type:
                    # Read max 256KB to guard memory
                    html_content = resp.text[:262144]
            break

    if not html_content:
        return {"og_title": None, "og_description": None, "og_image_url": None}

    og_title_match = _OG_TITLE_PATTERN.search(html_content)
    title_match = _TITLE_PATTERN.search(html_content)
    og_title = None
    if og_title_match:
        og_title = _clean_meta_text(og_title_match.group(1), 120)
    elif title_match:
        og_title = _clean_meta_text(title_match.group(1), 120)

    og_desc_match = _OG_DESC_PATTERN.search(html_content)
    og_desc = _clean_meta_text(og_desc_match.group(1), 300) if og_desc_match else None

    og_image_match = _OG_IMAGE_PATTERN.search(html_content)
    og_image = None
    if og_image_match:
        raw_img = html.unescape(og_image_match.group(1)).strip()
        if raw_img:
            resolved_img = urljoin(current_url, raw_img)
            # Basic validation of candidate image URL
            if resolved_img.lower().startswith(("http://", "https://")):
                try:
                    parsed_img = urlsplit(resolved_img)
                    if parsed_img.hostname and parsed_img.hostname.rstrip(
                        "."
                    ).lower() not in settings.internal_hosts:
                        og_image = resolved_img[:2048]
                except Exception:
                    og_image = None

    return {
        "og_title": og_title,
        "og_description": og_desc,
        "og_image_url": og_image,
    }

