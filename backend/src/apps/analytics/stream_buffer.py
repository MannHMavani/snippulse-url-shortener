"""Redis Stream click buffer and lifespan batch flusher."""

import asyncio
import json
from datetime import datetime
from typing import Any

from redis.exceptions import RedisError, ResponseError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from apps.analytics.helpers import extract_referrer_domain, parse_user_agent
from apps.analytics.services import ClickEventData, record_clicks_batch
from core.config import settings
from core.helpers.base import utc_now
from core.helpers.geoip import resolve_country_code, resolve_geo_location
from core.logging_config import Log
from core.redis import get_redis

CLICKS_STREAM_KEY = "clicks:stream"
CLICKS_GROUP_NAME = "click_workers"
CLICKS_CONSUMER_NAME = "worker-1"
LIVE_CHANNEL_PREFIX = "analytics:live:user:"

_consumer_group_ensured = False


def live_channel_for_user(user_id: int) -> str:
    """Return Redis Pub/Sub channel scoped strictly to a link owner's user ID."""
    return f"{LIVE_CHANNEL_PREFIX}{user_id}"


async def publish_live_click(
    redis_client: Any,
    *,
    owner_user_id: int | None,
    short_url_id: int,
    short_code: str,
    domain_id: int | None = None,
    domain: str | None = None,
    title: str | None,
    user_agent: str | None,
    referer: str | None,
    client_ip: str,
    cf_country: str | None,
    x_country: str | None,
    cf_city: str | None = None,
    x_city: str | None = None,
    cf_lat: str | None = None,
    cf_lon: str | None = None,
    x_lat: str | None = None,
    x_lon: str | None = None,
    source: str = "direct",
    route_label: str | None = None,
    clicked_at: datetime | None = None,
) -> None:
    """Broadcast anonymized live click metadata on Redis Pub/Sub for SSE listeners."""
    if owner_user_id is None or redis_client is None or not hasattr(redis_client, "publish"):
        return

    geo = resolve_geo_location(
        client_ip,
        cf_country=cf_country,
        x_country=x_country,
        cf_city=cf_city,
        x_city=x_city,
        cf_lat=cf_lat,
        cf_lon=cf_lon,
        x_lat=x_lat,
        x_lon=x_lon,
    )
    browser, os_name, device_type = parse_user_agent(user_agent)
    referrer_domain = extract_referrer_domain(referer)
    ts = (clicked_at or utc_now()).isoformat()

    payload = {
        "short_url_id": short_url_id,
        "short_code": short_code,
        "domain_id": domain_id,
        "domain": domain,
        "title": title,
        "country": geo.country,
        "city": geo.city,
        "latitude": geo.latitude,
        "longitude": geo.longitude,
        "browser": browser,
        "os": os_name,
        "device_type": device_type,
        "referrer_domain": referrer_domain,
        "source": source,
        "route_label": route_label,
        "clicked_at": ts,
    }
    try:
        await redis_client.publish(live_channel_for_user(owner_user_id), json.dumps(payload))
    except RedisError as exc:
        Log.warning(
            "Redis live click publish failed",
            extra={"error": str(exc)},
        )


async def enqueue_click_event(
    redis_client: Any,
    *,
    short_url_id: int,
    user_agent: str | None,
    referer: str | None,
    client_ip: str,
    cf_country: str | None,
    x_country: str | None,
    increment_counter: bool,
    source: str = "direct",
    route_label: str | None = None,
) -> bool:
    """Push click telemetry onto Redis Stream; return False if fallback to direct DB is needed."""
    if redis_client is None or not hasattr(redis_client, "xadd"):
        return False

    country = resolve_country_code(client_ip, cf_country, x_country) or ""
    fields = {
        "short_url_id": str(short_url_id),
        "user_agent": (user_agent or "")[:512],
        "referer": (referer or "")[:1024],
        "client_ip": client_ip[:64],
        "country": country,
        "increment_counter": "1" if increment_counter else "0",
        "source": source[:16],
        "route_label": (route_label or "")[:80],
        "clicked_at": utc_now().isoformat(),
    }

    try:
        await redis_client.xadd(CLICKS_STREAM_KEY, fields, maxlen=50000, approximate=True)
        return True
    except RedisError as exc:
        Log.warning(
            "Redis stream xadd failed; falling back to direct click write",
            extra={"error": str(exc)},
        )
        return False


async def _ensure_consumer_group(redis_client: Any) -> None:
    global _consumer_group_ensured
    if _consumer_group_ensured:
        return
    try:
        await redis_client.xgroup_create(
            CLICKS_STREAM_KEY,
            CLICKS_GROUP_NAME,
            id="0",
            mkstream=True,
        )
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise
    _consumer_group_ensured = True


async def flush_click_batch(
    redis_client: Any,
    session_factory: async_sessionmaker[AsyncSession],
    batch_size: int = 100,
) -> int:
    """Drain up to batch_size buffered click events from Redis Stream into PostgreSQL."""
    global _consumer_group_ensured
    if redis_client is None or not hasattr(redis_client, "xreadgroup"):
        return 0

    await _ensure_consumer_group(redis_client)
    try:
        entries = await redis_client.xreadgroup(
            CLICKS_GROUP_NAME,
            CLICKS_CONSUMER_NAME,
            {CLICKS_STREAM_KEY: ">"},
            count=batch_size,
        )
    except ResponseError as exc:
        if "NOGROUP" in str(exc):
            _consumer_group_ensured = False
            await _ensure_consumer_group(redis_client)
            entries = await redis_client.xreadgroup(
                CLICKS_GROUP_NAME,
                CLICKS_CONSUMER_NAME,
                {CLICKS_STREAM_KEY: ">"},
                count=batch_size,
            )
        else:
            raise
    if not entries:
        return 0

    events: list[ClickEventData] = []
    message_ids: list[str] = []

    for _stream_name, messages in entries:
        for msg_id, fields in messages:
            message_ids.append(msg_id)
            try:
                events.append(
                    ClickEventData(
                        short_url_id=int(fields["short_url_id"]),
                        user_agent=fields.get("user_agent") or None,
                        referer=fields.get("referer") or None,
                        client_ip=fields.get("client_ip") or "127.0.0.1",
                        country=fields.get("country") or None,
                        increment_counter=fields.get("increment_counter") == "1",
                        source=fields.get("source") or "direct",
                        route_label=(fields.get("route_label") or None),
                        clicked_at=datetime.fromisoformat(fields["clicked_at"]),
                    )
                )
            except (KeyError, ValueError):
                continue

    if events:
        # Finding 2: re-raise on DB failure so message_ids remain in PEL (pending entry list)
        # and are automatically retried on the next flush cycle. xack is only called on success.
        await record_clicks_batch(session_factory, events, redis_client=redis_client)

    if message_ids:
        await redis_client.xack(CLICKS_STREAM_KEY, CLICKS_GROUP_NAME, *message_ids)

    return len(events)

async def run_click_stream_worker(
    session_factory: async_sessionmaker[AsyncSession],
    stop_event: asyncio.Event,
) -> None:
    """Periodically flush buffered Redis Stream click events until shutdown."""
    while not stop_event.is_set():
        try:
            redis_client = await get_redis()
            await flush_click_batch(
                redis_client,
                session_factory,
                batch_size=settings.CLICK_STREAM_BATCH_SIZE,
            )
        except Exception as exc:
            Log.warning(
                "Click stream worker iteration error",
                extra={"error": type(exc).__name__},
            )
        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=settings.CLICK_STREAM_FLUSH_INTERVAL_SECONDS,
            )
        except TimeoutError:
            continue

    # Final drain on graceful shutdown
    try:
        redis_client = await get_redis()
        await flush_click_batch(
            redis_client,
            session_factory,
            batch_size=settings.CLICK_STREAM_BATCH_SIZE,
        )
    except Exception as exc:
        Log.warning("Final click stream drain failed", extra={"error": type(exc).__name__})
