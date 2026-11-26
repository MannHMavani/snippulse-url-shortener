"""FastAPI application entrypoint with lifespan, background click flusher, and middlewares."""

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.analytics.stream_buffer import run_click_stream_worker
from core.config import settings
from core.database import close_db_pool, get_session_factory, init_db_pool
from core.exceptions.handlers import register_exception_handlers
from core.helpers.geoip import close_geoip_reader
from core.logging_config import Log
from core.middlewares.body_size import BodySizeLimitMiddleware
from core.middlewares.correlation_id import CorrelationIdMiddleware
from core.middlewares.request_timeout import RequestTimeoutMiddleware
from core.middlewares.security_headers import SecurityHeadersMiddleware
from core.redis import close_redis_pool, init_redis_pool
from core.routes import redirect_router, router_v1


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize and gracefully dispose DB, Redis pools, and click stream worker."""
    stop_event = asyncio.Event()
    worker_task: asyncio.Task[None] | None = None

    if settings.DATABASE_URL:
        init_db_pool()
    await init_redis_pool()

    if settings.DATABASE_URL and settings.ENVIRONMENT != "test":
        worker_task = asyncio.create_task(
            run_click_stream_worker(get_session_factory(), stop_event)
        )

    Log.info("Application startup complete", extra={"environment": settings.ENVIRONMENT})
    yield

    stop_event.set()
    if worker_task is not None:
        with suppress(Exception):
            await asyncio.wait_for(worker_task, timeout=5.0)

    close_geoip_reader()
    await close_redis_pool()
    await close_db_pool()
    Log.info("Application shutdown complete")


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    docs_url="/docs" if settings.openapi_enabled else None,
    redoc_url="/redoc" if settings.openapi_enabled else None,
    openapi_url="/openapi.json" if settings.openapi_enabled else None,
    lifespan=lifespan,
)

app.add_middleware(RequestTimeoutMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID", "X-API-Key", "Authorization"],
)
app.add_middleware(CorrelationIdMiddleware)
# Finding 6a: enforce 512 KB hard body-size limit at ASGI layer before any parsing.
app.add_middleware(BodySizeLimitMiddleware)

register_exception_handlers(app)

app.include_router(router_v1)
app.include_router(redirect_router)


@app.get("/", include_in_schema=False)
async def root() -> dict[str, str]:
    """Minimal API service root info."""
    return {"service": settings.APP_NAME, "api_version": settings.API_VERSION}
