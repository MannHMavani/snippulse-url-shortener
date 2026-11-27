"""Async SQLAlchemy 2.0 engine, session factory, and FastAPI DB dependency."""

from collections.abc import AsyncGenerator
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from core.config import settings
from core.logging_config import Log


class Base(DeclarativeBase):
    """Base declarative class for all centralized ORM models."""


_async_engine: AsyncEngine | None = None
_async_session_factory: async_sessionmaker[AsyncSession] | None = None


def normalize_asyncpg_url(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Normalize PostgreSQL URLs (e.g. Neon) for SQLAlchemy + asyncpg SSL compatibility."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    if not url.startswith("postgresql+asyncpg://"):
        return url, {}

    parsed = urlsplit(url)
    query_items = parse_qsl(parsed.query, keep_blank_values=True)
    connect_args: dict[str, Any] = {}
    filtered_query: list[tuple[str, str]] = []

    for key, val in query_items:
        lower_key = key.lower()
        if lower_key == "sslmode":
            if val.lower() in {"require", "verify-ca", "verify-full"}:
                connect_args["ssl"] = "require"
            elif val.lower() == "disable":
                connect_args["ssl"] = False
        elif lower_key == "channel_binding":
            continue
        else:
            filtered_query.append((key, val))

    clean_url = urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urlencode(filtered_query), parsed.fragment)
    )
    return clean_url, connect_args


def init_db_pool(database_url: str | None = None) -> async_sessionmaker[AsyncSession]:
    """Initialize async database engine and session factory.

    # TODO(security): Enforce mTLS (`ssl=verify-full` with client certificates) for PostgreSQL
    # connections in production deployments.
    """
    global _async_engine, _async_session_factory

    if _async_session_factory is not None:
        return _async_session_factory

    raw_url = (database_url or settings.DATABASE_URL).strip()
    if not raw_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set DATABASE_URL in environment or .env."
        )

    target_url, connect_args = normalize_asyncpg_url(raw_url)
    engine_kwargs: dict[str, object] = {
        "echo": False,
        "pool_pre_ping": False,
    }
    if not target_url.startswith("sqlite"):
        engine_kwargs.update(
            {
                "pool_size": 10,
                "max_overflow": 20,
                "pool_recycle": 240,
                "pool_use_lifo": True,
            }
        )
    if connect_args:
        engine_kwargs["connect_args"] = connect_args

    _async_engine = create_async_engine(target_url, **engine_kwargs)
    _async_session_factory = async_sessionmaker(
        bind=_async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    Log.info("Database connection pool initialized.")
    return _async_session_factory


async def close_db_pool() -> None:
    """Dispose active SQLAlchemy async engine."""
    global _async_engine, _async_session_factory
    if _async_engine is not None:
        await _async_engine.dispose()
        _async_engine = None
        _async_session_factory = None
        Log.info("Database connection pool closed.")


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return initialized session factory (lazy-initializing if needed)."""
    if _async_session_factory is None:
        return init_db_pool()
    return _async_session_factory


async def get_async_db() -> AsyncGenerator[AsyncSession]:
    """FastAPI dependency yielding a scoped AsyncSession."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def get_async_session_factory() -> async_sessionmaker[AsyncSession]:
    """Dependency exposing the session factory for background task persistence."""
    return get_session_factory()
