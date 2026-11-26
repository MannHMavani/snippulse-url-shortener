"""Pytest fixtures providing in-memory SQLite async DB, FakeRedis, and mocked public DNS."""

import asyncio
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from core.config import settings
from core.database import Base, get_async_db, get_async_session_factory
from core.helpers import url_validator
from core.models import ShortUrl, UrlClick, User  # noqa: F401
from core.redis import get_redis
from main import app


class FakePipeline:
    """In-memory async Redis pipeline supporting sliding-window rate-limit commands."""

    def __init__(self, redis: "FakeRedis") -> None:
        self._redis = redis
        self._ops: list[tuple[str, tuple[Any, ...]]] = []

    def zremrangebyscore(self, key: str, min_score: float, max_score: float) -> "FakePipeline":
        self._ops.append(("zremrangebyscore", (key, min_score, max_score)))
        return self

    def zcard(self, key: str) -> "FakePipeline":
        self._ops.append(("zcard", (key,)))
        return self

    def zadd(self, key: str, mapping: dict[str, float]) -> "FakePipeline":
        self._ops.append(("zadd", (key, mapping)))
        return self

    def expire(self, key: str, ttl: int) -> "FakePipeline":
        self._ops.append(("expire", (key, ttl)))
        return self

    async def execute(self) -> list[Any]:
        results: list[Any] = []
        for cmd, args in self._ops:
            if cmd == "zremrangebyscore":
                key, min_s, max_s = args
                zset = self._redis.zsets.setdefault(key, {})
                to_remove = [m for m, s in zset.items() if min_s <= s <= max_s]
                for m in to_remove:
                    del zset[m]
                results.append(len(to_remove))
            elif cmd == "zcard":
                key = args[0]
                results.append(len(self._redis.zsets.get(key, {})))
            elif cmd == "zadd":
                key, mapping = args
                zset = self._redis.zsets.setdefault(key, {})
                zset.update(mapping)
                results.append(len(mapping))
            elif cmd == "expire":
                results.append(True)
        return results


class FakePubSub:
    """In-memory async Redis PubSub stub for SSE tests."""

    def __init__(self, redis: "FakeRedis") -> None:
        self._redis = redis
        self._channels: set[str] = set()
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    async def subscribe(self, *channels: str) -> None:
        for ch in channels:
            self._channels.add(ch)
            self._redis.subscribers.setdefault(ch, set()).add(self._queue)

    async def unsubscribe(self, *channels: str) -> None:
        for ch in channels:
            self._channels.discard(ch)
            subs = self._redis.subscribers.get(ch)
            if subs is not None:
                subs.discard(self._queue)

    async def aclose(self) -> None:
        await self.unsubscribe(*list(self._channels))

    async def get_message(
        self,
        ignore_subscribe_messages: bool = True,
        timeout: float = 1.0,
    ) -> dict[str, Any] | None:
        try:
            return await asyncio.wait_for(self._queue.get(), timeout=timeout)
        except TimeoutError:
            return None


class FakeRedis:
    """Minimal in-memory Redis stub implementing cache, pubsub, and rate-limit methods."""

    def __init__(self) -> None:
        self.kv: dict[str, str] = {}
        self.zsets: dict[str, dict[str, float]] = {}
        self.subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
        self.published: list[tuple[str, str]] = []

    async def get(self, key: str) -> str | None:
        return self.kv.get(key)

    async def getdel(self, key: str) -> str | None:
        return self.kv.pop(key, None)

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self.kv[key] = value
        return True

    async def delete(self, key: str) -> int:
        existed = 1 if key in self.kv else 0
        self.kv.pop(key, None)
        return existed

    async def publish(self, channel: str, message: str) -> int:
        self.published.append((channel, message))
        subs = self.subscribers.get(channel, set())
        for q in list(subs):
            q.put_nowait({"type": "message", "channel": channel, "data": message})
        return len(subs)

    def pubsub(self) -> FakePubSub:
        return FakePubSub(self)

    async def zrem(self, key: str, member: str) -> int:
        zset = self.zsets.get(key, {})
        return 1 if zset.pop(member, None) is not None else 0

    async def zrange(
        self,
        key: str,
        start: int,
        end: int,
        withscores: bool = False,
    ) -> list[Any]:
        items = sorted(self.zsets.get(key, {}).items(), key=lambda kv: kv[1])
        slice_end = None if end == -1 else end + 1
        sliced = items[start:slice_end]
        return sliced if withscores else [m for m, _ in sliced]

    def pipeline(self, transaction: bool = True) -> FakePipeline:
        return FakePipeline(self)


@pytest.fixture(autouse=True)
def _test_secrets_and_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure deterministic test secrets and public DNS resolution for offline tests."""
    monkeypatch.setattr(settings, "ENVIRONMENT", "test")
    monkeypatch.setattr(settings, "JWT_SECRET_KEY", "test-jwt-secret-" + "a" * 48)
    monkeypatch.setattr(settings, "IP_HASH_SECRET", "test-ip-hash-secret-" + "b" * 44)
    monkeypatch.setattr(settings, "TURNSTILE_SECRET_KEY", "")
    monkeypatch.setattr(settings, "ENABLE_HIBP_CHECK", False)
    monkeypatch.setattr(settings, "SAFE_BROWSING_API_KEY", "")

    async def _mock_public_dns(host: str) -> list[str]:
        if host.endswith((".invalid", ".nope")):
            return []
        return ["93.184.216.34"]

    monkeypatch.setattr(url_validator, "default_resolve_host_ips", _mock_public_dns)


@pytest_asyncio.fixture()
async def db_session_factory(
    tmp_path: Path,
) -> AsyncGenerator[async_sessionmaker[AsyncSession]]:
    """Create a fresh isolated SQLite async engine and schema per test."""
    db_file = tmp_path / "test_url_shortener.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30},
        poolclass=NullPool,
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _configure_sqlite(dbapi_conn, _conn_record) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA busy_timeout=5000;")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    yield factory
    await engine.dispose()


@pytest.fixture()
def fake_redis() -> FakeRedis:
    """Fresh FakeRedis instance per test."""
    return FakeRedis()


@pytest_asyncio.fixture()
async def client(
    db_session_factory: async_sessionmaker[AsyncSession],
    fake_redis: FakeRedis,
) -> AsyncGenerator[httpx.AsyncClient]:
    """HTTPX AsyncClient wired directly to FastAPI ASGITransport."""

    async def _override_get_db() -> AsyncGenerator[AsyncSession]:
        async with db_session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    async def _override_get_redis() -> FakeRedis:
        return fake_redis

    app.dependency_overrides[get_async_db] = _override_get_db
    app.dependency_overrides[get_async_session_factory] = lambda: db_session_factory
    app.dependency_overrides[get_redis] = _override_get_redis

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as ac:
        yield ac

    app.dependency_overrides.clear()


async def fetch_csrf_header(client: httpx.AsyncClient) -> dict[str, str]:
    """Helper calling /api/v1/auth/csrf and returning the X-CSRF-Token header."""
    resp = await client.get("/api/v1/auth/csrf")
    assert resp.status_code == 200
    token = resp.json()["data"]["csrf_token"]
    return {"X-CSRF-Token": token}
