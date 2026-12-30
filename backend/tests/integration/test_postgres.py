"""
Checks that only a real PostgreSQL can answer: the Alembic migrations, the
postgresql ON CONFLICT upsert and the per-symbol "latest" query. SQLite covers
everything else. Runs when TEST_POSTGRES_URL is set (CI provides a service):

    TEST_POSTGRES_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/agents_test pytest
"""

import asyncio
import os
from collections.abc import AsyncIterator
from datetime import date

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.repositories.agent_results import AgentResultRepository
from app.repositories.llm_calls import LLMCallRepository
from app.repositories.page_layouts import PageLayoutRepository
from app.repositories.provider_calls import ProviderCallRepository
from app.repositories.symbol_classifications import SymbolClassificationRepository
from app.repositories.watchlist import WatchlistRepository
from tests.ci_guard import POSTGRES_SKIP_REASON

POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not POSTGRES_URL, reason=POSTGRES_SKIP_REASON),
]

D1, D2 = date(2026, 10, 22), date(2026, 10, 23)


def _alembic(direction: str, monkeypatch: pytest.MonkeyPatch, target: str = "base") -> None:
    from app.core import config as config_module

    monkeypatch.setattr(config_module.settings, "database_url", POSTGRES_URL)
    # Migration 0005 seeds the watchlist table from this setting
    monkeypatch.setattr(config_module.settings, "watchlist", "msft, AAPL,msft")
    backend_dir = os.path.join(os.path.dirname(__file__), "..", "..")
    cfg = Config(os.path.join(backend_dir, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(backend_dir, "alembic"))
    if direction == "upgrade":
        command.upgrade(cfg, "head")
    else:
        command.downgrade(cfg, target)


@pytest.fixture
async def pg_session_factory(monkeypatch) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    # env.py runs its own event loop, so run migrations in a worker thread
    await asyncio.to_thread(_alembic, "upgrade", monkeypatch)
    engine = create_async_engine(POSTGRES_URL)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()
    await asyncio.to_thread(_alembic, "downgrade", monkeypatch)


async def test_migrations_create_the_expected_schema(pg_session_factory) -> None:
    async with pg_session_factory() as session:
        conn = await session.connection()
        tables = await conn.run_sync(lambda c: inspect(c).get_table_names())
        expected = {
            "agent_results",
            "agent_runs",
            "llm_calls",
            "llm_replies",
            "watchlist",
            "decision_outcomes",
            "provider_calls",
            "job_runs",
            "portfolio_transactions",
            "daily_closes",
            "sector_targets",
            "claims",
            "page_layouts",
            "symbol_classifications",
            "alembic_version",
        }
        assert expected <= set(tables)
        version = (await session.execute(text("select version_num from alembic_version"))).scalar()
        assert version == "0014"
        columns = await conn.run_sync(lambda c: inspect(c).get_columns("llm_calls"))
        assert "provider" in {col["name"] for col in columns}


async def test_watchlist_is_seeded_once_and_editable_on_postgres(pg_session_factory) -> None:
    async with pg_session_factory() as session:
        repo = WatchlistRepository(session)
        # Seeded from WATCHLIST: upper-cased, de-duplicated, in the configured order
        assert await repo.symbols() == ["MSFT", "AAPL"]
        await repo.add("NVDA")
        await repo.reorder(["NVDA", "MSFT", "AAPL"])
        assert await repo.remove("MSFT") is True
        await session.commit()
    async with pg_session_factory() as session:
        assert await WatchlistRepository(session).symbols() == ["NVDA", "AAPL"]


async def test_the_last_layout_write_wins_on_postgres(pg_session_factory) -> None:
    for blocks in (["risk.beta"], ["risk.debt", "risk.beta"]):
        async with pg_session_factory() as session:
            await PageLayoutRepository(session).save("stock", blocks)
            await session.commit()
    async with pg_session_factory() as session:
        assert await PageLayoutRepository(session).blocks("stock") == ["risk.debt", "risk.beta"]


async def test_two_first_layout_writes_at_once_on_postgres(pg_session_factory) -> None:
    waiting = text(
        "select count(*) from pg_stat_activity "
        "where datname = current_database() and wait_event_type = 'Lock'"
    )

    async def write_and_commit(session: AsyncSession) -> None:
        await PageLayoutRepository(session).save("stock", ["risk.beta"])
        await session.commit()

    async with pg_session_factory() as first, pg_session_factory() as second:
        await PageLayoutRepository(first).save("stock", ["risk.debt"])
        late = asyncio.create_task(write_and_commit(second))
        async with pg_session_factory() as watcher:
            for _ in range(200):  # until the second write is waiting for the first
                if late.done() or await watcher.scalar(waiting):
                    break
                await watcher.rollback()  # the view is a snapshot per transaction
                await asyncio.sleep(0.02)
        assert not late.done()
        await first.commit()
        await asyncio.wait_for(late, 5)

    async with pg_session_factory() as session:
        assert await PageLayoutRepository(session).blocks("stock") == ["risk.beta"]


async def test_upsert_on_postgres_is_idempotent(pg_session_factory) -> None:
    async with pg_session_factory() as session:
        repo = AgentResultRepository(session)
        for run_id, value in (("r1", 1), ("r2", 2)):
            await repo.upsert(
                agent_type="moat", symbol="AAPL", run_date=D1, run_id=run_id, result={"v": value}
            )
        await session.commit()
        assert await repo.get_for_date("AAPL", D1) == {"moat": {"v": 2}}
        count = (await session.execute(text("select count(*) from agent_results"))).scalar()
        assert count == 1


async def test_latest_per_symbol_on_postgres(pg_session_factory) -> None:
    async with pg_session_factory() as session:
        repo = AgentResultRepository(session)
        for symbol, day, run_id in (("AAPL", D1, "a1"), ("AAPL", D2, "a2"), ("MSFT", D1, "m1")):
            await repo.upsert(
                agent_type="recommendation", symbol=symbol, run_date=day, run_id=run_id, result={}
            )
        await session.commit()
        latest = await repo.latest_per_symbol("recommendation", ["AAPL", "MSFT"])
        assert {s: r.run_id for s, r in latest.items()} == {"AAPL": "a2", "MSFT": "m1"}


async def test_llm_usage_aggregates_on_postgres(pg_session_factory) -> None:
    """date() and string concatenation differ between SQLite and Postgres."""
    from datetime import timedelta

    from app.core.clock import utcnow
    from app.llm.pricing import TokenUsage
    from app.llm.recording import DbLLMCallRecorder, LLMCallRecord

    recorder = DbLLMCallRecorder(pg_session_factory)
    for call_id, agent in (("c1", "moat"), ("c2", "moat"), ("c3", "risk")):
        await recorder.record(
            LLMCallRecord(
                call_id=call_id,
                created_at=utcnow(),
                model="claude-haiku-4-5",
                prompt_name=agent,
                prompt_version="v1",
                status="ok",
                latency_ms=100,
                usage=TokenUsage(input_tokens=1000, output_tokens=100),
                cost_usd=0.0015,
                agent=agent,
                provider="gemini" if agent == "risk" else None,
            )
        )
    since = utcnow() - timedelta(days=1)
    async with pg_session_factory() as session:
        repo = LLMCallRepository(session)
        by_agent = {r.key: r.calls for r in await repo.usage(since=since, group_by="agent")}
        assert by_agent == {"moat": 2, "risk": 1}
        (day,) = await repo.usage(since=since, group_by="day")
        assert day.key == utcnow().date().isoformat() and day.calls == 3
        versions = {r.key for r in await repo.usage(since=since, group_by="prompt_version")}
        assert versions == {"moat@v1", "risk@v1"}
        by_provider = {r.key: r.calls for r in await repo.usage(since=since, group_by="provider")}
        assert by_provider == {"(unknown)": 2, "gemini": 1}
        assert await repo.provider_totals("gemini", since) == (1, 1100)
        # agent_runs gained the usage columns with defaults for existing rows
        await session.execute(
            text(
                "insert into agent_runs (run_id, agent_type, symbol, run_date, status, "
                "started_at, finished_at) values ('r', 'moat', 'AAPL', '2026-10-23', "
                "'completed', now(), now())"
            )
        )
        tokens = (
            await session.execute(text("select llm_calls, input_tokens from agent_runs"))
        ).one()
        assert tuple(tokens) == (0, 0)


async def test_provider_call_count_is_atomic_on_postgres(pg_session_factory) -> None:
    async def one() -> int:
        async with pg_session_factory() as session:
            total = await ProviderCallRepository(session).increment("fmp", D1)
            await session.commit()
            return total

    totals = await asyncio.gather(*(one() for _ in range(10)))
    assert sorted(totals) == list(range(1, 11))  # no lost update between connections


async def test_the_pipeline_lock_holds_across_connections_on_postgres(pg_session_factory) -> None:
    from app.pipeline.lock import PipelineLock

    # Two instances stand for two processes (the worker and the API)
    worker, api = PipelineLock(pg_session_factory), PipelineLock(pg_session_factory)
    held = await worker.acquire()
    assert held is not None
    assert await api.acquire() is None
    assert await api.acquire(wait_seconds=0.05) is None
    await held.release()
    again = await api.acquire()
    assert again is not None
    await again.release()


async def test_latest_for_symbols_on_postgres(pg_session_factory) -> None:
    async with pg_session_factory() as session:
        repo = AgentResultRepository(session)
        for day, value in ((D1, 1), (D2, 2)):
            await repo.upsert(
                agent_type="moat", symbol="AAPL", run_date=day, run_id="r", result={"n": value}
            )
        await session.commit()
        assert await repo.latest_for_symbols(["AAPL", "JPM"]) == {"AAPL": {"moat": (D2, {"n": 2})}}


async def test_a_correction_is_replaced_and_removed_on_postgres(pg_session_factory) -> None:
    for sector, niche in (("energy", "x" * 40), (None, "ענן ותוכנה")):
        async with pg_session_factory() as session:
            await SymbolClassificationRepository(session).save("AAPL", sector, niche)
            await session.commit()
    async with pg_session_factory() as session:
        repo = SymbolClassificationRepository(session)
        row = (await repo.all(["AAPL"]))["AAPL"]
        assert (row.sector, row.niche) == (None, "ענן ותוכנה")
        await repo.delete("AAPL")
        await session.commit()
    async with pg_session_factory() as session:
        assert await SymbolClassificationRepository(session).all(["AAPL"]) == {}


async def test_revision_0014_goes_down_alone_and_up_again(pg_session_factory, monkeypatch) -> None:
    """The rollback of this release: 0014 -> 0013 drops its table and nothing else."""

    async def tables() -> set[str]:
        async with pg_session_factory() as session:
            conn = await session.connection()
            return set(await conn.run_sync(lambda c: inspect(c).get_table_names()))

    before = await tables()
    await asyncio.to_thread(_alembic, "downgrade", monkeypatch, "0013")
    assert before - await tables() == {"symbol_classifications"}
    await asyncio.to_thread(_alembic, "upgrade", monkeypatch)
    assert await tables() == before
