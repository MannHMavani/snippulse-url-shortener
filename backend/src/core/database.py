"""Async SQLAlchemy 2.0 engine, session factory, and FastAPI DB dependency."""

from collections.abc import AsyncGenerator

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


def init_db_pool(database_url: str | None = None) -> async_sessionmaker[AsyncSession]:
    """Initialize async database engine and session factory.

    # TODO(security): Enforce mTLS (`ssl=verify-full` with client certificates) for PostgreSQL
    # connections in production deployments.
    """
    global _async_engine, _async_session_factory

    if _async_session_factory is not None:
        return _async_session_factory

    target_url = (database_url or settings.DATABASE_URL).strip()
    if not target_url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set DATABASE_URL in environment or .env."
        )

    engine_kwargs: dict[str, object] = {
        "echo": False,
        "pool_pre_ping": True,
    }
    if not target_url.startswith("sqlite"):
        engine_kwargs.update(
            {
                "pool_size": 10,
                "max_overflow": 20,
                "pool_recycle": 1800,
            }
        )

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
