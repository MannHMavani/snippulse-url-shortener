"""Stateless helpers for User-Agent parsing, referrer sanitization, CSV escaping, and series."""

import csv
import io
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import urlsplit

from user_agents import parse as parse_ua

from apps.analytics.schemas import DailyClickPoint
from core.constants.messages.validation_errors.analytics import (
    MESSAGE_ERROR_DATE_RANGE_FUTURE,
    MESSAGE_ERROR_DATE_RANGE_INCOMPLETE,
    MESSAGE_ERROR_DATE_RANGE_ORDER,
    MESSAGE_ERROR_DATE_RANGE_TOO_LARGE,
)
from core.helpers.base import utc_now
from core.response import APIBadRequest

MAX_CUSTOM_RANGE_DAYS = 365
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def resolve_date_window(
    days: int,
    start_date: date | None,
    end_date: date | None,
) -> tuple[date, date, datetime, datetime, int, bool]:
    """Resolve either custom [start_date, end_date] or trailing `days` into half-open UTC bounds.

    Returns (start_day, end_day, start_dt_utc, end_dt_utc_exclusive, span_days, is_custom).
    """
    today = utc_now().date()
    if (start_date is None) ^ (end_date is None):
        raise APIBadRequest(
            MESSAGE_ERROR_DATE_RANGE_INCOMPLETE,
            error_code="INVALID_DATE_RANGE",
        )

    if start_date is not None and end_date is not None:
        if start_date > today:
            raise APIBadRequest(
                MESSAGE_ERROR_DATE_RANGE_FUTURE,
                error_code="INVALID_DATE_RANGE",
            )
        if start_date > end_date:
            raise APIBadRequest(
                MESSAGE_ERROR_DATE_RANGE_ORDER,
                error_code="INVALID_DATE_RANGE",
            )
        span_days = (end_date - start_date).days + 1
        if span_days > MAX_CUSTOM_RANGE_DAYS:
            raise APIBadRequest(
                MESSAGE_ERROR_DATE_RANGE_TOO_LARGE,
                error_code="INVALID_DATE_RANGE",
            )
        start_dt = datetime.combine(start_date, time.min, tzinfo=UTC)
        end_dt = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC)
        return start_date, end_date, start_dt, end_dt, span_days, True

    end_day = today
    start_day = end_day - timedelta(days=days - 1)
    start_dt = datetime.combine(start_day, time.min, tzinfo=UTC)
    end_dt = datetime.combine(end_day + timedelta(days=1), time.min, tzinfo=UTC)
    return start_day, end_day, start_dt, end_dt, days, False


def parse_user_agent(ua_string: str | None) -> tuple[str, str, str]:
    """Extract normalized (browser, os, device_type) from a User-Agent header."""
    raw = (ua_string or "").strip()
    if not raw:
        return ("Unknown", "Unknown", "Other")

    ua = parse_ua(raw[:512])
    browser = (ua.browser.family or "Unknown")[:64]
    os_name = (ua.os.family or "Unknown")[:64]

    if ua.is_bot:
        device_type = "Bot"
    elif ua.is_mobile:
        device_type = "Mobile"
    elif ua.is_tablet:
        device_type = "Tablet"
    elif ua.is_pc:
        device_type = "Desktop"
    else:
        device_type = "Other"

    return (browser, os_name, device_type)


def extract_referrer_domain(referer: str | None) -> str | None:
    """Extract safe hostname only from Referer header, stripping paths and query strings."""
    raw = (referer or "").strip()
    if not raw:
        return None
    try:
        parsed = urlsplit(raw[:1024])
    except ValueError:
        return None
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        return None
    return parsed.hostname.lower()[:255]


def fill_daily_series(
    start_day: date,
    end_day: date,
    counts_by_day: dict[str, tuple[int, ...]],
) -> list[DailyClickPoint]:
    """Generate a continuous daily series filling zero-click days cleanly."""
    series: list[DailyClickPoint] = []
    cursor = start_day
    while cursor <= end_day:
        key = cursor.isoformat()
        tup = counts_by_day.get(key, (0, 0))
        clicks = tup[0]
        unique_count = tup[1]
        qr_count = tup[2] if len(tup) > 2 else 0
        direct_count = tup[3] if len(tup) > 3 else max(0, clicks - qr_count)
        series.append(
            DailyClickPoint(
                date=key,
                clicks=clicks,
                unique_visitors=unique_count,
                qr_clicks=qr_count,
                direct_clicks=direct_count,
            )
        )
        cursor += timedelta(days=1)
    return series


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (CWE-1236) before CSV serialization."""
    if value is None:
        return ""
    text = str(value)
    stripped = text.lstrip(" ")
    if stripped.startswith(_CSV_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def render_csv_bytes(headers: list[str], rows: list[list[Any]]) -> bytes:
    """Serialize sanitized tabular rows into UTF-8 RFC-4180 CSV bytes."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return buf.getvalue().encode("utf-8")
