"""Geographic country and ephemeral city/coordinate resolution from CDN headers or GeoLite2 DB."""

import ipaddress
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.config import settings
from core.logging_config import Log

_ISO_COUNTRY = re.compile(r"^[A-Z]{2}$")
_IGNORED_CODES = frozenset({"XX", "T1"})
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_geoip_reader: Any = None
_geoip_init_attempted = False


@dataclass(frozen=True)
class GeoLocation:
    """Resolved geographic location (country persisted, city/coords ephemeral only)."""

    country: str | None = None
    city: str | None = None
    latitude: float | None = None
    longitude: float | None = None


def _get_geoip_reader() -> Any:
    """Lazily open MaxMind GeoLite2 .mmdb reader when GEOIP_DB_PATH is configured."""
    global _geoip_reader, _geoip_init_attempted
    if _geoip_init_attempted:
        return _geoip_reader
    _geoip_init_attempted = True

    db_path = settings.GEOIP_DB_PATH.strip()
    if not db_path:
        return None
    if not Path(db_path).is_file():
        Log.warning("Configured GEOIP_DB_PATH file does not exist", extra={"path": db_path})
        return None

    try:
        import geoip2.database

        _geoip_reader = geoip2.database.Reader(db_path)
        Log.info("GeoIP database reader initialized")
    except Exception as exc:
        Log.warning("Failed to open GeoIP database", extra={"error": type(exc).__name__})
        _geoip_reader = None
    return _geoip_reader


def close_geoip_reader() -> None:
    """Close GeoIP reader cleanly on shutdown."""
    global _geoip_reader, _geoip_init_attempted
    if _geoip_reader is not None:
        try:
            _geoip_reader.close()
        except Exception as exc:
            Log.warning("Error closing GeoIP reader", extra={"error": type(exc).__name__})
        _geoip_reader = None
    _geoip_init_attempted = False


def resolve_country_code(
    client_ip: str,
    cf_country: str | None = None,
    x_country: str | None = None,
) -> str | None:
    """Resolve 2-letter ISO country code from edge headers or local GeoLite2 DB.

    Prefers x_country (upstream edge proxy like Vercel) over cf_country
    (downstream proxy like Render Cloudflare) to ensure accurate geo attribution.
    """
    for candidate in (x_country, cf_country):
        if candidate:
            code = candidate.strip().upper()
            if _ISO_COUNTRY.match(code) and code not in _IGNORED_CODES:
                return code

    reader = _get_geoip_reader()
    if reader is None:
        return None

    try:
        ip_obj = ipaddress.ip_address(client_ip.split("%")[0])
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
            return None
        response = reader.country(str(ip_obj))
        iso_code = response.country.iso_code
        if iso_code and _ISO_COUNTRY.match(iso_code.upper()):
            return iso_code.upper()
    except Exception:
        return None
    return None


def _sanitize_city(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = _CONTROL_CHARS.sub("", raw).strip()
    if not cleaned:
        return None
    return cleaned[:80]


def _parse_coord(raw: str | float | None, min_val: float, max_val: float) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val) or val < min_val or val > max_val:
        return None
    return round(val, 4)


def resolve_geo_location(
    client_ip: str,
    *,
    cf_country: str | None = None,
    x_country: str | None = None,
    cf_city: str | None = None,
    x_city: str | None = None,
    cf_lat: str | None = None,
    cf_lon: str | None = None,
    x_lat: str | None = None,
    x_lon: str | None = None,
) -> GeoLocation:
    """Resolve country + ephemeral city/coords from CDN headers or GeoLite2 DB."""
    country = resolve_country_code(client_ip, cf_country, x_country)
    city = _sanitize_city(cf_city) or _sanitize_city(x_city)
    lat = _parse_coord(cf_lat, -90.0, 90.0)
    if lat is None:
        lat = _parse_coord(x_lat, -90.0, 90.0)
    lon = _parse_coord(cf_lon, -180.0, 180.0)
    if lon is None:
        lon = _parse_coord(x_lon, -180.0, 180.0)
    # Require both lat and lon together
    if lat is None or lon is None:
        lat = None
        lon = None

    if (city is None or lat is None) and (reader := _get_geoip_reader()) is not None:
        try:
            ip_obj = ipaddress.ip_address(client_ip.split("%")[0])
            if not (ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local):
                if hasattr(reader, "city"):
                    try:
                        resp = reader.city(str(ip_obj))
                        if country is None and resp.country.iso_code:
                            iso = resp.country.iso_code.upper()
                            if _ISO_COUNTRY.match(iso):
                                country = iso
                        if city is None and getattr(resp.city, "name", None):
                            city = _sanitize_city(resp.city.name)
                        if lat is None and resp.location.latitude is not None:
                            c_lat = _parse_coord(resp.location.latitude, -90.0, 90.0)
                            c_lon = _parse_coord(resp.location.longitude, -180.0, 180.0)
                            if c_lat is not None and c_lon is not None:
                                lat, lon = c_lat, c_lon
                    except Exception as exc:
                        Log.debug(
                            "GeoIP city lookup unavailable",
                            extra={"error": type(exc).__name__},
                        )
        except ValueError:
            # Invalid IP address string; skip GeoIP lookup
            return GeoLocation(country=country, city=city, latitude=lat, longitude=lon)

    return GeoLocation(country=country, city=city, latitude=lat, longitude=lon)
