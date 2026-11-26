"""Base date/time and trusted-proxy client IP extraction helpers."""

import ipaddress
from datetime import UTC, datetime

from fastapi import Request

from core.config import settings


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Normalize naive datetimes (e.g. from SQLite) to UTC-aware datetimes."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _trusted_networks() -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    """Parse configured TRUSTED_PROXIES CIDRs safely."""
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for raw in settings.TRUSTED_PROXIES:
        try:
            networks.append(ipaddress.ip_network(raw.strip(), strict=False))
        except ValueError:
            continue
    return networks


def _is_trusted_proxy(
    ip_str: str,
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network],
) -> bool:
    """Return True if ip_str belongs to a configured trusted proxy CIDR."""
    try:
        parsed = ipaddress.ip_address(ip_str.split("%")[0])
    except ValueError:
        return False
    return any(parsed in net for net in networks)


def _parse_valid_ip(raw_ip: str) -> str | None:
    cleaned = raw_ip.strip()[:64]
    if not cleaned:
        return None
    try:
        return str(ipaddress.ip_address(cleaned.split("%")[0]))
    except ValueError:
        return None


def extract_client_ip(request: Request) -> str:
    """Extract client IP, honoring forwarded headers strictly from trusted proxy CIDRs."""
    peer_host = request.client.host if (request.client and request.client.host) else "127.0.0.1"
    peer_ip = _parse_valid_ip(peer_host) or "127.0.0.1"

    networks = _trusted_networks()
    if not settings.TRUST_PROXY_HEADERS or not _is_trusted_proxy(peer_ip, networks):
        return peer_ip

    forwarded_for = request.headers.get("X-Forwarded-For", "").strip()
    if forwarded_for:
        hops = [ip for part in forwarded_for.split(",") if (ip := _parse_valid_ip(part))]
        # Walk right-to-left skipping trusted proxies to find the true edge client IP.
        for hop in reversed(hops):
            if not _is_trusted_proxy(hop, networks):
                return hop
        if hops:
            return hops[0]

    real_ip = _parse_valid_ip(request.headers.get("X-Real-IP", ""))
    if real_ip:
        return real_ip

    return peer_ip


def extract_request_host(request: Request) -> str | None:
    """Extract and normalize request hostname (lowercase, stripped port and trailing dot).

    Honors X-Forwarded-Host strictly when request arrives from a configured trusted proxy,
    otherwise falls back to Host header.
    """
    peer_host = request.client.host if (request.client and request.client.host) else "127.0.0.1"
    peer_ip = _parse_valid_ip(peer_host) or "127.0.0.1"

    raw_host = ""
    networks = _trusted_networks()
    if settings.TRUST_PROXY_HEADERS and _is_trusted_proxy(peer_ip, networks):
        forwarded_host = request.headers.get("X-Forwarded-Host", "").strip()
        if forwarded_host:
            raw_host = forwarded_host.split(",")[0].strip()

    if not raw_host:
        raw_host = request.headers.get("Host", "").strip()

    if not raw_host:
        return None

    # Remove port if present (handling IPv6 brackets e.g. [::1]:8000)
    if raw_host.startswith("["):
        bracket_end = raw_host.find("]")
        if bracket_end != -1:
            raw_host = raw_host[1:bracket_end]
    elif ":" in raw_host:
        raw_host = raw_host.split(":")[0]

    normalized = raw_host.strip().rstrip(".").lower()
    return normalized or None

