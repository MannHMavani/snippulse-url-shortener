"""Stateless helpers for URL formatting, caching, bot detection, and customizable QR generation."""

import base64
import html
import io
import re
import secrets
import zipfile
from datetime import datetime
from typing import Any, Literal

import qrcode
from PIL import Image, ImageDraw
from qrcode.image.svg import SvgPathImage
from user_agents import parse as parse_ua

from apps.links.schemas import (
    AbVariantResponse,
    QrEccLevel,
    QrPresetLogo,
    RoutingRuleResponse,
    ShortUrlResponse,
    TagItem,
)
from core.config import settings
from core.constants.messages.validation_errors.links import (
    MESSAGE_ERROR_QR_COLOR,
    MESSAGE_ERROR_QR_FORMAT,
    MESSAGE_ERROR_QR_LOGO_INVALID,
    MESSAGE_ERROR_QR_LOGO_TOO_LARGE,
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

_KNOWN_BOT_FRAGMENTS = (
    "whatsapp",
    "slackbot",
    "discordbot",
    "twitterbot",
    "facebookexternalhit",
    "facebot",
    "linkedinbot",
    "telegrambot",
    "applebot",
    "skypeuripreview",
    "pinterestbot",
    "redditbot",
    "snapchat",
    "viber",
    "line/",
)


def build_short_url(
    short_code: str,
    custom_domain: str | None = None,
    source_param: bool = False,
) -> str:
    """Build full public short URL from configured SHORT_BASE_URL or custom domain."""
    base = (
        f"https://{custom_domain.strip().lower().rstrip('/')}/{short_code}"
        if custom_domain
        else f"{settings.SHORT_BASE_URL.rstrip('/')}/{short_code}"
    )
    if source_param:
        return f"{base}?s=qr"
    return base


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


def serialize_short_url(
    link: ShortUrl,
    domain_name: str | None = None,
    *,
    routing_rules: list[RoutingRuleResponse] | None = None,
    ab_variants: list[AbVariantResponse] | None = None,
    tags: list[TagItem] | None = None,
) -> ShortUrlResponse:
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
        has_password=bool(link.password_hash),
        is_one_time=bool(link.is_one_time),
        og_title=link.og_title,
        og_description=link.og_description,
        og_image_url=link.og_image_url,
        routing_mode=getattr(link, "routing_mode", "standard") or "standard",
        routing_rules=routing_rules or [],
        ab_variants=ab_variants or [],
        tags=tags or [],
        click_count=link.click_count,
        last_clicked_at=link.last_clicked_at,
        created_at=link.created_at,
        updated_at=link.updated_at,
    )


def is_social_preview_bot(user_agent: str | None) -> bool:
    """Return True if User-Agent matches known social preview bots or link unfurlers."""
    if not user_agent:
        return False
    ua_lower = user_agent.lower()
    if any(frag in ua_lower for frag in _KNOWN_BOT_FRAGMENTS):
        return True
    try:
        parsed = parse_ua(user_agent[:512])
        return parsed.is_bot
    except Exception:
        return False


def render_og_html_response(
    title: str | None,
    description: str | None,
    image_url: str | None,
    short_url: str,
) -> tuple[str, str]:
    """Render hardened HTML document with Open Graph & Twitter meta tags for crawlers."""
    safe_title = html.escape(title or "SnipPulse Short Link")
    safe_desc = html.escape(description or "A secure shortened link powered by SnipPulse.")
    safe_url = html.escape(short_url)
    img_tags = ""
    if image_url:
        escaped_img = html.escape(image_url)
        img_tags = (
            f'<meta property="og:image" content="{escaped_img}" />\n'
            f'  <meta name="twitter:image" content="{escaped_img}" />\n'
        )

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>{safe_title}</title>
  <meta name="description" content="{safe_desc}" />
  <meta property="og:type" content="website" />
  <meta property="og:url" content="{safe_url}" />
  <meta property="og:title" content="{safe_title}" />
  <meta property="og:description" content="{safe_desc}" />
  {img_tags}  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{safe_title}" />
  <meta name="twitter:description" content="{safe_desc}" />
</head>
<body>
  <h1>{safe_title}</h1>
  <p>{safe_desc}</p>
</body>
</html>"""
    return doc, "text/html; charset=utf-8"


def _validate_hex_color(raw: str) -> str:
    cleaned = raw.strip()
    if not _HEX_COLOR_PATTERN.match(cleaned):
        raise APIBadRequest(MESSAGE_ERROR_QR_COLOR, error_code="INVALID_QR_COLOR")
    return cleaned.upper()


def _draw_preset_badge(
    preset: QrPresetLogo,
    badge_size: int,
    fg_color: str,
    bg_color: str,
) -> Image.Image:
    """Render a clean centered preset icon on an RGBA surface."""
    badge = Image.new("RGBA", (badge_size, badge_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge)
    pad = int(badge_size * 0.08)
    draw.rounded_rectangle(
        [(0, 0), (badge_size - 1, badge_size - 1)],
        radius=int(badge_size * 0.25),
        fill=bg_color,
    )

    inner = badge_size - (2 * pad)
    if preset == "snippulse":
        # Rounded emblem with 'S'
        cx, cy = badge_size / 2, badge_size / 2
        r = inner * 0.45
        draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill=fg_color)
        draw.rectangle(
            [(cx - r * 0.5, cy - r * 0.15), (cx + r * 0.5, cy + r * 0.15)],
            fill=bg_color,
        )
    elif preset == "sparkles":
        cx, cy = badge_size / 2, badge_size / 2
        r = inner * 0.42
        pts = [
            (cx, cy - r),
            (cx + r * 0.3, cy - r * 0.3),
            (cx + r, cy),
            (cx + r * 0.3, cy + r * 0.3),
            (cx, cy + r),
            (cx - r * 0.3, cy + r * 0.3),
            (cx - r, cy),
            (cx - r * 0.3, cy - r * 0.3),
        ]
        draw.polygon(pts, fill=fg_color)
    elif preset == "shopping_bag":
        x0, y0 = pad + inner * 0.2, pad + inner * 0.28
        x1, y1 = pad + inner * 0.8, pad + inner * 0.82
        draw.rounded_rectangle([(x0, y0), (x1, y1)], radius=4, fill=fg_color)
        handle_x0, handle_x1 = pad + inner * 0.32, pad + inner * 0.68
        draw.arc(
            [(handle_x0, pad + inner * 0.12), (handle_x1, pad + inner * 0.42)],
            start=180,
            end=0,
            fill=fg_color,
            width=max(2, int(inner * 0.08)),
        )
    elif preset == "shield":
        cx, cy = badge_size / 2, pad + inner * 0.15
        w, h = inner * 0.7, inner * 0.75
        pts = [
            (cx - w / 2, cy),
            (cx + w / 2, cy),
            (cx + w / 2, cy + h * 0.45),
            (cx, cy + h),
            (cx - w / 2, cy + h * 0.45),
        ]
        draw.polygon(pts, fill=fg_color)

    return badge


def _composite_center_logo(
    qr_img: Image.Image,
    logo_img: Image.Image,
    bg_color: str,
) -> Image.Image:
    """Center and composite a logo over a padded badge on the QR code."""
    qr_rgba = qr_img.convert("RGBA")
    w, h = qr_rgba.size
    badge_dim = int(min(w, h) * 0.26)
    pad = int(badge_dim * 0.12)

    badge = Image.new("RGBA", (badge_dim, badge_dim), (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge)
    draw.rounded_rectangle(
        [(0, 0), (badge_dim - 1, badge_dim - 1)],
        radius=int(badge_dim * 0.22),
        fill=bg_color,
    )

    logo_dim = badge_dim - (2 * pad)
    resized_logo = logo_img.convert("RGBA").resize(
        (logo_dim, logo_dim), Image.Resampling.LANCZOS
    )
    badge.paste(resized_logo, (pad, pad), mask=resized_logo)

    pos_x = (w - badge_dim) // 2
    pos_y = (h - badge_dim) // 2
    qr_rgba.paste(badge, (pos_x, pos_y), mask=badge)
    return qr_rgba


def generate_qr_bytes(
    short_code: str,
    fmt: Literal["png", "svg"],
    *,
    box_size: int = 10,
    size: int | None = None,
    fg_color: str = "#0F172A",
    bg_color: str = "#FFFFFF",
    ecc: QrEccLevel = "M",
    custom_domain: str | None = None,
    source_tracked: bool = True,
    preset_logo: QrPresetLogo = "none",
    logo_bytes: bytes | None = None,
) -> tuple[bytes, str, str]:
    """Generate customized PNG or vector SVG QR code bytes with optional center logo."""
    if size is not None:
        box_size = size
    safe_fg = _validate_hex_color(fg_color)
    safe_bg = _validate_hex_color(bg_color)
    bounded_size = max(4, min(box_size, 20))

    has_logo = preset_logo != "none" or (logo_bytes is not None and len(logo_bytes) > 0)
    effective_ecc = "H" if has_logo else ecc
    ecc_level = _ECC_MAP.get(effective_ecc, qrcode.constants.ERROR_CORRECT_M)

    target_url = build_short_url(
        short_code, custom_domain=custom_domain, source_param=source_tracked
    )
    safe_code = _SAFE_FILENAME_CHARS.sub("", short_code) or "link"

    # Validate uploaded logo if present
    custom_img: Image.Image | None = None
    if logo_bytes:
        if len(logo_bytes) > 512 * 1024:
            raise APIBadRequest(MESSAGE_ERROR_QR_LOGO_TOO_LARGE, error_code="QR_LOGO_TOO_LARGE")
        try:
            custom_img = Image.open(io.BytesIO(logo_bytes))
            if custom_img.format not in ("PNG", "JPEG", "WEBP"):
                raise APIBadRequest(MESSAGE_ERROR_QR_LOGO_INVALID, error_code="INVALID_QR_LOGO")
            custom_img.load()
        except APIBadRequest:
            raise
        except Exception as exc:
            raise APIBadRequest(
                MESSAGE_ERROR_QR_LOGO_INVALID, error_code="INVALID_QR_LOGO"
            ) from exc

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

        if custom_img:
            img = _composite_center_logo(img, custom_img, safe_bg)
        elif preset_logo != "none":
            badge_dim = int(min(img.size) * 0.26)
            preset_badge = _draw_preset_badge(preset_logo, badge_dim, safe_fg, safe_bg)
            img = _composite_center_logo(img, preset_badge, safe_bg)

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

        styled_svg = raw_svg.replace(
            "<path ",
            f'<rect width="100%" height="100%" fill="{safe_bg}"/><path fill="{safe_fg}" ',
            1,
        )

        if has_logo:
            badge_img: Image.Image | None = None
            if custom_img:
                badge_img = custom_img
            elif preset_logo != "none":
                badge_img = _draw_preset_badge(preset_logo, 160, safe_fg, safe_bg)

            if badge_img:
                # Render badge to PNG in memory and embed as data URI in SVG center
                png_buf = io.BytesIO()
                badge_canvas = Image.new("RGBA", (180, 180), (0, 0, 0, 0))
                draw = ImageDraw.Draw(badge_canvas)
                draw.rounded_rectangle([(0, 0), (179, 179)], radius=36, fill=safe_bg)
                resized = badge_img.convert("RGBA").resize((136, 136), Image.Resampling.LANCZOS)
                badge_canvas.paste(resized, (22, 22), mask=resized)
                badge_canvas.save(png_buf, format="PNG")
                b64_data = base64.b64encode(png_buf.getvalue()).decode("ascii")

                # Insert image overlay before </svg>
                dim_match = re.search(r'viewBox="0 0 (\d+) (\d+)"', styled_svg)
                if dim_match:
                    vb_w, vb_h = float(dim_match.group(1)), float(dim_match.group(2))
                    center_size = min(vb_w, vb_h) * 0.26
                    cx = (vb_w - center_size) / 2
                    cy = (vb_h - center_size) / 2
                    overlay_tag = (
                        f'<image x="{cx:.2f}" y="{cy:.2f}" width="{center_size:.2f}" '
                        f'height="{center_size:.2f}" '
                        f'href="data:image/png;base64,{b64_data}" />\n</svg>'
                    )
                    styled_svg = styled_svg.replace("</svg>", overlay_tag, 1)

        return styled_svg.encode("utf-8"), "image/svg+xml", f"qr-{safe_code}.svg"

    raise APIBadRequest(MESSAGE_ERROR_QR_FORMAT, error_code="INVALID_QR_FORMAT")


def evaluate_smart_routing_rules(
    rules: list[dict[str, Any]],
    *,
    country: str | None,
    os_name: str,
    device_type: str,
) -> tuple[str | None, str | None]:
    """Evaluate ordered smart routing rules (AND across non-empty conditions, first match wins).

    Returns `(target_url, rule_label)` or `(None, None)` if no rule matches.
    """
    norm_country = (country or "").strip().upper()
    norm_os = (os_name or "").strip().lower()
    norm_device = (device_type or "").strip().lower()

    ordered = sorted(rules, key=lambda r: int(r.get("priority", 0)))
    for rule in ordered:
        countries = [str(c).strip().upper() for c in (rule.get("countries") or []) if c]
        os_list = [str(o).strip().lower() for o in (rule.get("os_list") or []) if o]
        devices = [str(d).strip().lower() for d in (rule.get("device_types") or []) if d]

        if countries and norm_country not in countries:
            continue
        if os_list and norm_os not in os_list:
            continue
        if devices and norm_device not in devices:
            continue

        target_url = str(rule.get("target_url") or "").strip()
        label = str(rule.get("label") or "").strip()[:80]
        if target_url:
            return target_url, (label or None)

    return None, None


def select_ab_variant(
    variants: list[dict[str, Any]],
    *,
    existing_cookie_label: str | None = None,
) -> tuple[str | None, str | None, bool]:
    """Select an A/B split test variant honoring sticky cookie or weighted random pick.

    Returns `(target_url, variant_label, should_set_cookie)`.
    """
    if not variants:
        return None, None, False

    if existing_cookie_label:
        for var in variants:
            if str(var.get("label")) == existing_cookie_label:
                target_url = str(var.get("target_url") or "").strip()
                if target_url:
                    return target_url, existing_cookie_label, False

    weights = [max(1, int(var.get("weight", 1))) for var in variants]
    total_weight = sum(weights)
    roll = secrets.randbelow(total_weight)
    cumulative = 0
    chosen = variants[-1]
    for var, w in zip(variants, weights, strict=True):
        cumulative += w
        if roll < cumulative:
            chosen = var
            break
    target_url = str(chosen.get("target_url") or "").strip()
    label = str(chosen.get("label") or "").strip()[:80]
    if not target_url:
        return None, None, False
    return target_url, (label or None), True


def generate_qr_zip_bytes(
    items: list[tuple[str, str | None]],
    *,
    fmt: Literal["png", "svg"] = "png",
    size: int = 10,
    fg_color: str = "#0F172A",
    bg_color: str = "#FFFFFF",
    ecc: QrEccLevel = "M",
    preset_logo: QrPresetLogo = "none",
) -> bytes:
    """Package QR codes for `(short_code, custom_domain)` pairs into an in-memory ZIP archive."""
    buf = io.BytesIO()
    seen_names: set[str] = set()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, (short_code, custom_domain) in enumerate(items, start=1):
            content, _mime, filename = generate_qr_bytes(
                short_code,
                fmt,
                size=size,
                fg_color=fg_color,
                bg_color=bg_color,
                ecc=ecc,
                custom_domain=custom_domain,
                source_tracked=True,
                preset_logo=preset_logo,
            )
            entry_name = filename
            if entry_name in seen_names:
                stem, ext = entry_name.rsplit(".", 1)
                entry_name = f"{stem}-{idx}.{ext}"
            seen_names.add(entry_name)
            zf.writestr(entry_name, content)

    return buf.getvalue()
