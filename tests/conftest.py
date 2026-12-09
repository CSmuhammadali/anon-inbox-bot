from __future__ import annotations

from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.models import Base, User
from app.services.container import Services, build_services
from app.services.rate_limit import InMemoryRateLimiter


class FakeClock:
    """Deterministic monotonic clock for rate-limit tests."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        BOT_TOKEN="123456:test-token",
        BOT_USERNAME="AnonInboxBot",
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        REDIS_URL=None,
        ADMIN_IDS="777",
        RATE_LIMIT_PER_MINUTE=3,
        RATE_LIMIT_PER_HOUR=10,
        RATE_LIMIT_PER_DAY=20,
        MAX_MESSAGE_LENGTH=100,
        ENVIRONMENT="test",
    )


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def limiter(clock: FakeClock) -> InMemoryRateLimiter:
    return InMemoryRateLimiter(clock=clock)


@pytest_asyncio.fixture
async def engine():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _fk_pragma(dbapi_connection, _record):  # enforce FKs + CHECKs like PostgreSQL
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def sessions(engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


@pytest_asyncio.fixture
async def session(sessions) -> AsyncIterator[AsyncSession]:
    async with sessions() as db_session:
        yield db_session


@pytest_asyncio.fixture
async def services(session: AsyncSession, settings: Settings, limiter: InMemoryRateLimiter) -> Services:
    return build_services(session=session, settings=settings, limiter=limiter)


@pytest_asyncio.fixture
async def alice(services: Services) -> User:
    return await services.users.get_or_register(telegram_user_id=1001, username="alice")


@pytest_asyncio.fixture
async def bob(services: Services) -> User:
    return await services.users.get_or_register(telegram_user_id=2002, username="bob")


@pytest_asyncio.fixture
async def carol(services: Services) -> User:
    return await services.users.get_or_register(telegram_user_id=3003, username=None)
