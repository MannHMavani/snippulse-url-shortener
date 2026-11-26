"""Stateless DNS, caching, and host-matching helpers for custom domains."""

from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlsplit

import httpx

from core.config import settings
from core.logging_config import Log
from core.redis import cache_delete_key

DnsLookupFn = Callable[[str, str], Awaitable[list[str]]]


def custom_domain_cache_key(host: str) -> str:
    """Return Redis cache key for custom domain config."""
    return f"domain:{host.strip().lower()}"


async def evict_domain_cache(redis_client: Any, host: str) -> None:
    """Evict cached custom domain routing config."""
    await cache_delete_key(redis_client, custom_domain_cache_key(host))


def is_primary_host(host: str | None) -> bool:
    """Return True if host is SnipPulse's default application/shortener host."""
    if not host:
        return True

    cleaned = host.strip().lower()
    primary_hosts: set[str] = {
        "localhost",
        "127.0.0.1",
        "::1",
        "testserver",
        "snippulse.com",
        "snippulse.local",
    }

    cname_target_host = settings.CUSTOM_DOMAIN_CNAME_TARGET.lower().strip().rstrip(".")
    if cname_target_host:
        primary_hosts.add(cname_target_host)
        parts = cname_target_host.split(".")
        if len(parts) >= 2:
            primary_hosts.add(".".join(parts[-2:]))

    for origin in [*settings.CORS_ORIGINS, settings.FRONTEND_URL, settings.SHORT_BASE_URL]:
        try:
            parsed = urlsplit(origin)
            if parsed.hostname:
                primary_hosts.add(parsed.hostname.lower())
        except ValueError:
            continue

    if cleaned in primary_hosts:
        return True
    if cleaned.endswith((".vercel.app", ".onrender.com")):
        return True
    return False


async def default_doh_lookup(name: str, qtype: str) -> list[str]:
    """Perform async DNS-over-HTTPS lookup via Cloudflare DNS."""
    url = "https://cloudflare-dns.com/dns-query"
    params = {"name": name, "type": qtype}
    headers = {"Accept": "application/dns-json"}

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code != 200:
                Log.warning(
                    "DoH lookup non-200",
                    extra={"name": name, "qtype": qtype, "status": resp.status_code},
                )
                return []
            data = resp.json()
            answers = data.get("Answer", [])
            records: list[str] = []
            for ans in answers:
                val = str(ans.get("data", "")).strip().strip('"')
                if val:
                    records.append(val)
            return records
    except Exception as exc:
        Log.warning("DoH lookup exception", extra={"name": name, "qtype": qtype, "error": str(exc)})
        return []
