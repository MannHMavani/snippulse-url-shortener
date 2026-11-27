"""Analytics FastAPI routes (custom date ranges, breakdowns, CSV, and live SSE)."""

import asyncio
import json
from collections.abc import AsyncGenerator
from datetime import date

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.responses import StreamingResponse
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from apps.analytics.services import (
    export_link_analytics_csv,
    get_campaign_analytics,
    get_link_analytics,
    get_overview,
    get_recent_live_snapshot,
    list_campaigns_summary,
)
from apps.analytics.stream_buffer import live_channel_for_user
from core.config import settings
from core.database import get_async_db
from core.dependencies.auth import require_user_or_api_key
from core.dependencies.rate_limit import rate_limit
from core.logging_config import Log
from core.models import User
from core.redis import get_redis
from core.response import APIResponse

router = APIRouter(tags=["Analytics"])

_INT64_MAX = 9_223_372_036_854_775_807
_SSE_HEARTBEAT_SECONDS = 15.0
_SSE_MAX_LIFETIME_SECONDS = 600.0


@router.get("/analytics/overview", include_in_schema=settings.openapi_enabled)
async def analytics_overview(
    days: int = Query(default=30, ge=1, le=90),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(require_user_or_api_key("analytics:read")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Get aggregated KPIs and daily click series for the signed-in user."""
    return await get_overview(
        db,
        current_user.id,
        days=days,
        start_date=start_date,
        end_date=end_date,
        redis_client=redis_client,
    )


@router.get("/analytics/campaigns", include_in_schema=settings.openapi_enabled)
async def analytics_campaigns(
    days: int = Query(default=30, ge=1, le=90),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(require_user_or_api_key("analytics:read")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """List campaign tags with aggregated link and click KPIs."""
    return await list_campaigns_summary(
        db,
        current_user.id,
        days=days,
        start_date=start_date,
        end_date=end_date,
        redis_client=redis_client,
    )


@router.get("/analytics/campaigns/{tag_name}", include_in_schema=settings.openapi_enabled)
async def analytics_campaign_detail(
    tag_name: str = Path(min_length=1, max_length=40),
    days: int = Query(default=30, ge=1, le=90),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(require_user_or_api_key("analytics:read")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Get combined multi-link analytics for a specific campaign tag."""
    return await get_campaign_analytics(
        db,
        current_user.id,
        tag_name,
        days=days,
        start_date=start_date,
        end_date=end_date,
        redis_client=redis_client,
    )


@router.get(
    "/analytics/live",
    include_in_schema=settings.openapi_enabled,
    dependencies=[Depends(rate_limit("live_stream", 30, 60))],
)
async def live_click_stream(
    request: Request,
    link_id: int | None = Query(default=None, ge=1, le=_INT64_MAX),
    domain_id: int | None = Query(default=None, ge=0, le=_INT64_MAX),
    once: bool = Query(default=False, include_in_schema=False),
    max_events: int | None = Query(default=None, ge=1, le=50, include_in_schema=False),
    current_user: User = Depends(require_user_or_api_key("analytics:read")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> StreamingResponse:
    """Stream real-time anonymized click events via Server-Sent Events (Redis Pub/Sub)."""
    snapshot = await get_recent_live_snapshot(
        db,
        current_user.id,
        link_id=link_id,
        domain_id=domain_id,
    )
    # Release DB connection immediately before entering the long-lived SSE loop.
    await db.close()

    channel = live_channel_for_user(current_user.id)
    snapshot_json = snapshot.model_dump_json()

    async def _event_generator() -> AsyncGenerator[str]:
        yield f"retry: 3000\nevent: snapshot\ndata: {snapshot_json}\n\n"
        if once:
            return

        if redis_client is None or not hasattr(redis_client, "pubsub"):
            return

        pubsub = redis_client.pubsub()
        loop = asyncio.get_running_loop()
        started_at = loop.time()
        last_heartbeat = started_at
        emitted_events = 0

        try:
            await pubsub.subscribe(channel)
            while (loop.time() - started_at) < _SSE_MAX_LIFETIME_SECONDS:
                if await request.is_disconnected():
                    break

                try:
                    message = await pubsub.get_message(
                        ignore_subscribe_messages=True,
                        timeout=1.0,
                    )
                except RedisError as exc:
                    Log.warning("Live stream pubsub error", extra={"error": str(exc)})
                    break

                now_ts = loop.time()
                if message and message.get("type") == "message":
                    raw_data = message.get("data")
                    if isinstance(raw_data, bytes):
                        raw_data = raw_data.decode("utf-8", errors="ignore")
                    if isinstance(raw_data, str):
                        if link_id is not None or domain_id is not None:
                            try:
                                parsed = json.loads(raw_data)
                                if (
                                    link_id is not None
                                    and int(parsed.get("short_url_id", -1)) != link_id
                                ):
                                    continue
                                if domain_id is not None:
                                    ev_dom = parsed.get("domain_id")
                                    if domain_id == 0 and ev_dom is not None:
                                        continue
                                    if domain_id > 0 and (
                                        ev_dom is None or int(ev_dom) != domain_id
                                    ):
                                        continue
                            except (ValueError, TypeError):
                                continue
                        yield f"event: click\ndata: {raw_data}\n\n"
                        emitted_events += 1
                        if max_events is not None and emitted_events >= max_events:
                            break
                        last_heartbeat = now_ts
                        continue

                if (now_ts - last_heartbeat) >= _SSE_HEARTBEAT_SECONDS:
                    yield ": ping\n\n"
                    last_heartbeat = now_ts
        finally:
            try:
                await pubsub.aclose()
            except Exception as exc:
                Log.warning("Failed to close pubsub cleanly", extra={"error": type(exc).__name__})

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/links/{link_id}/analytics", include_in_schema=settings.openapi_enabled)
async def link_analytics(
    link_id: int = Path(ge=1, le=_INT64_MAX),
    days: int = Query(default=30, ge=1, le=90),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(require_user_or_api_key("analytics:read")),
    db: AsyncSession = Depends(get_async_db),
    redis_client=Depends(get_redis),
) -> APIResponse:
    """Get detailed time-series and client/country breakdowns for an owned link."""
    return await get_link_analytics(
        db,
        link_id,
        current_user.id,
        days=days,
        start_date=start_date,
        end_date=end_date,
        redis_client=redis_client,
    )


@router.get("/links/{link_id}/analytics/export", include_in_schema=settings.openapi_enabled)
async def export_link_analytics(
    link_id: int = Path(ge=1, le=_INT64_MAX),
    days: int = Query(default=30, ge=1, le=90),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(require_user_or_api_key("analytics:read")),
    db: AsyncSession = Depends(get_async_db),
) -> Response:
    """Download daily click time-series as formula-injection-safe CSV."""
    return await export_link_analytics_csv(
        db,
        link_id,
        current_user.id,
        days=days,
        start_date=start_date,
        end_date=end_date,
    )
