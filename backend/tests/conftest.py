"""
Shared fixtures. The test DB is an in-memory SQLite database (sqlite+aiosqlite),
created fresh for every test — never assume PostgreSQL here.
"""

import os

os.environ.setdefault("OPENVIKING_ENABLED", "false")
# Settings refuses to load without API_KEYS unless this is set. Suite-wide on purpose:
# `app.core.config.settings` is built at import time and ~37 tests build Settings(...)
# with no keys. Tests of the auth guard pass allow_no_auth/api_keys explicitly, which
# overrides this env value; the opt-out is refused in production whatever the env says.
os.environ.setdefault("ALLOW_NO_AUTH", "true")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

from collections.abc import AsyncIterator  # noqa: E402

import pytest  # noqa: E402
from sqlalchemy.ext.asyncio import (  # noqa: E402
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool, StaticPool  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.models import Base  # noqa: E402

pytest_plugins = ["tests.ci_guard"]

# Tests build Settings from their own arguments, never from the developer's shell or
# .env: a real GEMINI_API_KEY or LLM_PROVIDER would change the chain a test expects
_KEPT = {"DATABASE_URL", "OPENVIKING_ENABLED", "ALLOW_NO_AUTH"}
for _name in list(os.environ):
    if _name.lower() in Settings.model_fields and _name.upper() not in _KEPT:
        del os.environ[_name]
Settings.model_config["env_file"] = None


@pytest.fixture
async def db_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # one shared connection so every session sees the same DB
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(db_engine, expire_on_commit=False)


@pytest.fixture
async def db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session


@pytest.fixture
async def concurrent_session_factory(tmp_path) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """
    For tests that run agents concurrently. The in-memory DB above shares ONE
    connection between sessions (StaticPool), so concurrent sessions would commit
    or roll back each other's work. A temp-file SQLite DB gives every session its
    own connection, like Postgres does in production.
    """
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        connect_args={"timeout": 30},
        poolclass=NullPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()
