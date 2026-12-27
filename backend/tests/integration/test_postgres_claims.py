"""
The write-once rule of `claims` is a Postgres trigger, so only Postgres can prove it.
The schema comes from `alembic upgrade head`, as in production: tables built by
`Base.metadata.create_all` (the SQLite fixtures) have no trigger.

    TEST_POSTGRES_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/agents_test pytest
"""

import asyncio
import os
from collections.abc import AsyncIterator
from datetime import date

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.domain.claims import ClaimDraft
from app.models.claim import Claim
from app.repositories.claims import ClaimRepository
from tests.ci_guard import POSTGRES_SKIP_REASON

POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not POSTGRES_URL, reason=POSTGRES_SKIP_REASON),
]

DRAFT = ClaimDraft(
    claim_type="eps_vs_consensus",
    metric="eps",
    direction="gte",
    threshold=1.7,
    due_event="quarterly_report",
    due_by=date(2026, 10, 30),
    baseline_value=None,
    baseline_period=None,
    baseline_source="fmp",
)
# One value per column that a resolution may not touch
_EDITS = {
    "id": "'other'",
    "symbol": "'JPM'",
    "agent": "'growth'",
    "run_date": "'2026-10-24'",
    "run_id": "'r2'",
    "signal": "'bearish'",
    "claim_type": "'revenue_vs_consensus'",
    "rule_version": "2",
    "metric": "'revenue'",
    "direction": "'lt'",
    "threshold": "1.7000001",
    "baseline_value": "1.0",
    "baseline_period": "'2026-07-30'",
    "baseline_source": "'yahoo'",
    "due_event": "'annual_report'",
    "due_by": "'2026-11-30'",
    "recorded_at": "recorded_at + interval '1 second'",
}


def _alembic(direction: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import config as config_module

    monkeypatch.setattr(config_module.settings, "database_url", POSTGRES_URL)
    monkeypatch.setattr(config_module.settings, "watchlist", "AAPL")
    backend_dir = os.path.join(os.path.dirname(__file__), "..", "..")
    cfg = Config(os.path.join(backend_dir, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(backend_dir, "alembic"))
    if direction == "upgrade":
        command.upgrade(cfg, "head")
    else:
        command.downgrade(cfg, "base")


@pytest.fixture
async def pg_session_factory(monkeypatch) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    await asyncio.to_thread(_alembic, "upgrade", monkeypatch)
    engine = create_async_engine(POSTGRES_URL)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()
    await asyncio.to_thread(_alembic, "downgrade", monkeypatch)


async def _add(factory, draft: ClaimDraft = DRAFT) -> bool:
    async with factory() as session:
        added = await ClaimRepository(session).add(
            draft,
            symbol="AAPL",
            agent="earnings",
            run_date=date(2026, 10, 23),
            run_id="r1",
            signal="bullish",
        )
        await session.commit()
    return added


async def _row(factory) -> Claim:
    async with factory() as session:
        return (await session.execute(select(Claim))).scalar_one()


async def _refused(factory, statement: str) -> None:
    async with factory() as session:
        with pytest.raises(DBAPIError, match="claims are written once"):
            await session.execute(text(statement))


async def test_the_table_has_every_column_the_edits_below_cover(pg_session_factory) -> None:
    resolution = {
        "status",
        "status_reason",
        "actual_value",
        "actual_period",
        "actual_source",
        "resolved_at",
    }
    assert set(_EDITS) | resolution == {c.name for c in Claim.__table__.columns}


async def test_a_second_add_of_the_day_changes_nothing_on_postgres(pg_session_factory) -> None:
    assert await _add(pg_session_factory) is True
    assert await _add(pg_session_factory) is False
    revised = ClaimDraft(**{**DRAFT.__dict__, "threshold": 1.9})
    assert await _add(pg_session_factory, revised) is False  # ON CONFLICT DO NOTHING
    assert (await _row(pg_session_factory)).threshold == 1.7


async def test_an_open_claim_cannot_be_edited_or_deleted(pg_session_factory) -> None:
    await _add(pg_session_factory)
    before = (await _row(pg_session_factory)).__dict__.copy()
    for column, value in _EDITS.items():
        await _refused(pg_session_factory, f"UPDATE claims SET {column} = {value}")
        # ... not even together with a resolution
        await _refused(pg_session_factory, f"UPDATE claims SET status='held', {column} = {value}")
    await _refused(pg_session_factory, "UPDATE claims SET actual_value = 1.0")  # still open
    await _refused(pg_session_factory, "UPDATE claims SET status = 'maybe'")
    await _refused(pg_session_factory, "DELETE FROM claims")
    await _refused(pg_session_factory, "TRUNCATE claims")

    after = (await _row(pg_session_factory)).__dict__
    assert {c: after[c] for c in _EDITS} == {c: before[c] for c in _EDITS}
    assert after["status"] == "open"


async def test_a_claim_is_resolved_once_and_then_frozen(pg_session_factory) -> None:
    await _add(pg_session_factory)
    claim = await _row(pg_session_factory)
    async with pg_session_factory() as session:
        repo = ClaimRepository(session)
        assert await repo.resolve(
            claim.id,
            status="held",
            actual_value=1.8,
            actual_period=date(2026, 10, 30),
            actual_source="fmp",
        )
        await session.commit()
    async with pg_session_factory() as session:
        assert await ClaimRepository(session).resolve(claim.id, status="broken") is False

    for statement in (
        "UPDATE claims SET status = 'broken'",
        "UPDATE claims SET status = 'open'",
        "UPDATE claims SET actual_value = 9.9",
        "UPDATE claims SET status_reason = 'x'",
        "UPDATE claims SET resolved_at = NULL",
        "DELETE FROM claims",
        "TRUNCATE claims",
    ):
        await _refused(pg_session_factory, statement)
    stored = await _row(pg_session_factory)
    assert (stored.status, stored.actual_value, stored.threshold) == ("held", 1.8, 1.7)


async def test_downgrade_removes_the_table_and_its_function(monkeypatch) -> None:
    await asyncio.to_thread(_alembic, "upgrade", monkeypatch)
    await asyncio.to_thread(_alembic, "downgrade", monkeypatch)
    engine = create_async_engine(POSTGRES_URL)
    async with engine.connect() as conn:
        left = await conn.execute(
            text(
                "select (select count(*) from pg_proc where proname = 'claims_write_once'), "
                "to_regclass('claims')"
            )
        )
        assert tuple(left.one()) == (0, None)
    await engine.dispose()
    # and it comes back: upgrade after downgrade doesn't trip over what was left behind
    await asyncio.to_thread(_alembic, "upgrade", monkeypatch)
    await asyncio.to_thread(_alembic, "downgrade", monkeypatch)
