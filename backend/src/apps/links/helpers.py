"""Stateless helpers for URL formatting, caching, and customizable QR code generation."""

import io
import re
from datetime import datetime
from typing import Literal

import qrcode
from qrcode.image.svg import SvgPathImage

from apps.links.schemas import QrEccLevel, ShortUrlResponse
from core.config import settings
from core.constants.messages.validation_errors.links import (
    MESSAGE_ERROR_QR_COLOR,
    MESSAGE_ERROR_QR_FORMAT,
)
from core.helpers.base import ensure_utc, utc_now
from core.models import ShortUrl
from core.response import APIBadRequest

_SAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9_-]")
_HEX_COLOR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")

_ECC_MAP = {
    "L": qrcode.constants.ERROR_CORRECT_L,
    "M": qrcode.constants.ERROR_CORRECT_M,
    "Q": qrcode.constants.ERROR_CORRECT_Q,
    "H": qrcode.constants.ERROR_CORRECT_H,
}


def build_short_url(short_code: str, custom_domain: str | None = None) -> str:
    """Build full public short URL from configured SHORT_BASE_URL or custom domain."""
    if custom_domain:
        return f"https://{custom_domain.strip().lower().rstrip('/')}/{short_code}"
    return f"{settings.SHORT_BASE_URL.rstrip('/')}/{short_code}"


def link_cache_key(short_code: str, domain_id: int | None = None) -> str:
    """Return Redis cache key for an active short code under a domain scope."""
    if domain_id is not None:
        return f"link:{domain_id}:{short_code}"
    return f"link:{short_code}"


def negative_cache_key(short_code: str, domain_id: int | None = None) -> str:
    """Return Redis negative cache key for missing short codes under a domain scope."""
    if domain_id is not None:
        return f"link:404:{domain_id}:{short_code}"
    return f"link:404:{short_code}"


def compute_cache_ttl(expires_at: datetime | None) -> int:
    """Compute bounded Redis TTL honoring link expiration timestamp."""
    default_ttl = settings.REDIS_CACHE_TTL_SECONDS
    exp = ensure_utc(expires_at)
    if exp is None:
        return default_ttl
    remaining = int((exp - utc_now()).total_seconds())
    if remaining <= 0:
        return 0
    return min(default_ttl, remaining)


def serialize_short_url(link: ShortUrl, domain_name: str | None = None) -> ShortUrlResponse:
    """Serialize ShortUrl ORM row into ShortUrlResponse."""
    return ShortUrlResponse(
        id=link.id,
        short_code=link.short_code,
        domain_id=link.domain_id,
        domain=domain_name,
        short_url=build_short_url(link.short_code, custom_domain=domain_name),
        original_url=link.original_url,
        title=link.title,
        is_custom_alias=link.is_custom_alias,
        is_active=link.is_active,
        activates_at=link.activates_at,
        expires_at=link.expires_at,
        max_clicks=link.max_clicks,
        click_count=link.click_count,
        last_clicked_at=link.last_clicked_at,
        created_at=link.created_at,
        updated_at=link.updated_at,
    )


def _validate_hex_color(raw: str) -> str:
    cleaned = raw.strip()
    if not _HEX_COLOR_PATTERN.match(cleaned):
        raise APIBadRequest(MESSAGE_ERROR_QR_COLOR, error_code="INVALID_QR_COLOR")
    return cleaned.upper()


def generate_qr_bytes(
    short_code: str,
    fmt: Literal["png", "svg"],
    *,
    box_size: int = 10,
    fg_color: str = "#0F172A",
    bg_color: str = "#FFFFFF",
    ecc: QrEccLevel = "M",
    custom_domain: str | None = None,
) -> tuple[bytes, str, str]:
    """Generate customized PNG or sanitized vector SVG QR code bytes for a short URL."""
    safe_fg = _validate_hex_color(fg_color)
    safe_bg = _validate_hex_color(bg_color)
    bounded_size = max(4, min(box_size, 20))
    ecc_level = _ECC_MAP.get(ecc, qrcode.constants.ERROR_CORRECT_M)

    target_url = build_short_url(short_code, custom_domain=custom_domain)
    safe_code = _SAFE_FILENAME_CHARS.sub("", short_code) or "link"

    if fmt == "png":
        qr = qrcode.QRCode(
            version=None,
            error_correction=ecc_level,
            box_size=bounded_size,
            border=4,
        )
        qr.add_data(target_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color=safe_fg, back_color=safe_bg)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue(), "image/png", f"qr-{safe_code}.png"

    if fmt == "svg":
        qr = qrcode.QRCode(
            version=None,
            error_correction=ecc_level,
            box_size=bounded_size,
            border=4,
            image_factory=SvgPathImage,
        )
        qr.add_data(target_url)
        qr.make(fit=True)
        img = qr.make_image()
        raw_svg = img.to_string().decode("utf-8")
        # Inject strictly validated 6-digit hex colors into generated QR SVG.
        styled_svg = raw_svg.replace(
            "<path ",
            f'<rect width="100%" height="100%" fill="{safe_bg}"/><path fill="{safe_fg}" ',
            1,
        )
        return styled_svg.encode("utf-8"), "image/svg+xml", f"qr-{safe_code}.svg"

    raise APIBadRequest(MESSAGE_ERROR_QR_FORMAT, error_code="INVALID_QR_FORMAT")
