"""
Round-trips only a real PostgreSQL can answer for the money columns and the upserts:
Numeric(18,6) ledger amounts, Numeric(5,2) sector targets, the ON CONFLICT writes of
decision_outcomes and the read-then-insert of daily_closes. SQLite stores Numeric as
a float, so it cannot tell an exact Decimal from a rounded one. Amounts here are invented.
Runs when TEST_POSTGRES_URL is set (CI provides a service):

    TEST_POSTGRES_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/agents_test pytest
"""

import asyncio
import os
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pandas as pd
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.sql.dml import Insert

from app.domain.portfolio import Entry, replay
from app.models.daily_close import DailyClose
from app.models.decision_outcome import DecisionOutcome
from app.models.job_run import JobRun
from app.pipeline.settlement import OutcomeSettler
from app.repositories.agent_results import AgentResultRepository
from app.repositories.daily_closes import DailyCloseRepository
from app.repositories.decision_outcomes import DecisionOutcomeRepository
from app.repositories.job_runs import JobRunRepository
from app.repositories.portfolio import PortfolioRepository
from app.repositories.sector_targets import SectorTargetRepository
from tests.ci_guard import POSTGRES_SKIP_REASON

POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not POSTGRES_URL, reason=POSTGRES_SKIP_REASON),
]

D = Decimal
WAIT = 10  # seconds: a coordination step that takes longer means the test is broken, not slow


def _alembic(direction: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import config as config_module

    monkeypatch.setattr(config_module.settings, "database_url", POSTGRES_URL)
    monkeypatch.setattr(config_module.settings, "watchlist", "msft, AAPL,msft")
    backend_dir = os.path.join(os.path.dirname(__file__), "..", "..")
    cfg = Config(os.path.join(backend_dir, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(backend_dir, "alembic"))
    if direction == "upgrade":
        command.upgrade(cfg, "head")
    else:
        command.downgrade(cfg, "base")


@pytest.fixture
async def pg_session_factory(monkeypatch) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    # The schema comes from `alembic upgrade head`, as in production (env.py runs its own loop)
    await asyncio.to_thread(_alembic, "upgrade", monkeypatch)
    engine = create_async_engine(POSTGRES_URL)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()
    await asyncio.to_thread(_alembic, "downgrade", monkeypatch)


# ---------------------------------------------------------------------------
# portfolio_transactions: Numeric(18, 6)
# ---------------------------------------------------------------------------
LEDGER = [
    Entry(date(2026, 3, 2), "DEPOSIT", amount=D("10000.123456")),
    Entry(
        date(2026, 3, 3),
        "BUY",
        "AAPL",
        shares=D("3.333333"),
        price=D("187.654321"),
        fee=D("1.234567"),
    ),
    Entry(
        date(2026, 3, 4),
        "BUY",
        "AAPL",
        shares=D("0.5"),
        price=D("190.000001"),
        fee=D("0.000001"),
    ),
    Entry(
        date(2026, 3, 5),
        "SELL",
        "AAPL",
        shares=D("1.25"),
        price=D("200.123456"),
        fee=D("0.987654"),
    ),
    Entry(date(2026, 3, 6), "DIVIDEND", "AAPL", amount=D("1.234567")),
]


async def _load(factory) -> None:
    async with factory() as session:
        repo = PortfolioRepository(session)
        for entry in LEDGER:
            await repo.add(entry)
        await session.commit()


async def test_ledger_entries_round_trip_as_exact_decimals(pg_session_factory) -> None:
    async with pg_session_factory() as session:
        repo = PortfolioRepository(session)
        for entry in LEDGER:
            await repo.add(entry, note="invented")
        await session.commit()
    async with pg_session_factory() as session:
        stored = {e.trade_date: e for e in await PortfolioRepository(session).entries()}

    buy = stored[date(2026, 3, 3)]
    assert (buy.shares, buy.price, buy.fee) == (D("3.333333"), D("187.654321"), D("1.234567"))
    assert all(isinstance(v, Decimal) for v in (buy.shares, buy.price, buy.fee))
    assert (stored[date(2026, 3, 4)].price, stored[date(2026, 3, 4)].fee) == (
        D("190.000001"),
        D("0.000001"),
    )
    assert stored[date(2026, 3, 2)].amount == D("10000.123456")
    assert stored[date(2026, 3, 6)].amount == D("1.234567")
    # A column the kind does not use stays NULL, not 0
    assert stored[date(2026, 3, 2)].shares is None and stored[date(2026, 3, 2)].price is None
    assert stored[date(2026, 3, 3)].amount is None


async def test_the_widest_amount_survives_numeric_18_6(pg_session_factory) -> None:
    widest = D("999999999999.999999")  # 12 integer digits + 6 decimals
    async with pg_session_factory() as session:
        repo = PortfolioRepository(session)
        await repo.add(Entry(date(2026, 3, 2), "DEPOSIT", amount=widest))
        await session.commit()
    async with pg_session_factory() as session:
        (entry,) = await PortfolioRepository(session).entries()
    assert entry.amount == widest


async def test_a_pl_replay_over_stored_entries_matches_the_expected_decimals(
    pg_session_factory,
) -> None:
    await _load(pg_session_factory)
    async with pg_session_factory() as session:
        from_db = await PortfolioRepository(session).ledger()

    # Worked by hand from the entries above (each product is exact in Decimal):
    #   buys cost 626.748907781893 and 95.0000015; the average cost of 1.25 of the
    #   3.833333 shares leaves a cost of 235.3529256660890796599199704
    #   sale proceeds: 1.25 * 200.123456 - 0.987654 = 249.166666
    #   cash: 10000.123456 - 626.748907781893 - 95.0000015 + 249.166666 + 1.234567
    apple = from_db.positions["AAPL"]
    assert apple.shares == D("2.583333")
    assert apple.realised.quantize(D("0.000001")) == D("13.813740")
    assert apple.dividends == D("1.234567")
    assert from_db.cash == D("9528.775779718107")
    assert from_db.deposited == D("10000.123456")
    assert from_db.fees == D("2.222222")
    # Stored and replayed equals never stored: the column loses nothing on the way
    assert from_db == replay(LEDGER)


async def test_a_stored_ledger_still_refuses_an_overselling_edit(pg_session_factory) -> None:
    from app.domain.portfolio import LedgerError

    await _load(pg_session_factory)
    async with pg_session_factory() as session:
        repo = PortfolioRepository(session)
        with pytest.raises(LedgerError):
            await repo.add(
                Entry(date(2026, 3, 7), "SELL", "AAPL", shares=D("2.583334"), price=D(1))
            )
        await session.rollback()
        # Selling exactly what is held (the fractional remainder) is allowed
        await repo.add(Entry(date(2026, 3, 7), "SELL", "AAPL", shares=D("2.583333"), price=D(1)))
        await session.commit()
    async with pg_session_factory() as session:
        assert (await PortfolioRepository(session).ledger()).held == {}


# ---------------------------------------------------------------------------
# daily_closes
# ---------------------------------------------------------------------------
async def test_daily_closes_round_trip_and_rewriting_leaves_one_row(pg_session_factory) -> None:
    day1, day2 = date(2026, 11, 12), date(2026, 11, 13)
    async with pg_session_factory() as session:
        repo = DailyCloseRepository(session)
        assert await repo.save("MSFT", [(day1, 523.0), (day2, 523.880005)]) == 2
        await session.commit()
    async with pg_session_factory() as session:
        repo = DailyCloseRepository(session)
        # Writing the same days again adds nothing; a close is written once, so the
        # value first stored stays (a changed number for a finished session is ignored)
        assert await repo.save("MSFT", [(day1, 999.0), (day2, 523.880005)]) == 0
        await session.commit()
    async with pg_session_factory() as session:
        repo = DailyCloseRepository(session)
        rows = (await session.execute(select(func.count()).select_from(DailyClose))).scalar()
        assert rows == 2
        assert await repo.between(["MSFT"], day1, day2) == {
            "MSFT": {day1: D("523.000000"), day2: D("523.880005")}
        }
        assert await repo.latest(["MSFT"]) == {"MSFT": (day2, D("523.880005"))}


@pytest.mark.xfail(
    strict=True,
    raises=IntegrityError,
    reason=(
        "BUG (T-9): DailyCloseRepository.save is select-then-insert with no ON CONFLICT, so two "
        "requests saving the same close at once collide on the (symbol, day) primary key"
    ),
)
async def test_two_sessions_saving_the_same_close_at_once_do_not_collide(
    pg_session_factory,
) -> None:
    day = date(2026, 11, 12)
    a_saved = asyncio.Event()
    b_read = asyncio.Event()

    async def writer_a() -> None:
        async with pg_session_factory() as session:
            await DailyCloseRepository(session).save("MSFT", [(day, 523.0)])
            a_saved.set()
            # Commit only once B has read (and found nothing) and is about to send its INSERT
            await asyncio.wait_for(b_read.wait(), WAIT)
            await session.commit()

    async def writer_b() -> None:
        async with pg_session_factory() as session:
            await asyncio.wait_for(a_saved.wait(), WAIT)  # A's row: flushed, not committed
            conn = await session.connection()

            def before_insert(_conn, _cursor, statement, *_args) -> None:
                # Fires for any INSERT on this connection: the ORM flush of a plain add and
                # a statement INSERT ... ON CONFLICT alike, so a fix cannot hide from it
                if statement.lstrip().upper().startswith("INSERT"):
                    b_read.set()

            event.listen(conn.sync_connection, "before_cursor_execute", before_insert)
            await DailyCloseRepository(session).save("MSFT", [(day, 523.0)])
            await session.commit()

    await asyncio.wait_for(asyncio.gather(writer_a(), writer_b()), 3 * WAIT)

    async with pg_session_factory() as session:
        count = (await session.execute(select(func.count()).select_from(DailyClose))).scalar()
    assert count == 1


# ---------------------------------------------------------------------------
# decision_outcomes
# ---------------------------------------------------------------------------
SESSIONS = pd.bdate_range("2026-10-05", periods=10, tz="America/New_York")


class FakePrices:
    def __init__(self, closes: dict[str, list[float]]) -> None:
        self.closes = {s: pd.Series(v, index=SESSIONS[: len(v)]) for s, v in closes.items()}

    async def get_closes(self, symbol: str, start: date, end: date) -> pd.Series:
        return self.closes.get(symbol, pd.Series(dtype=float))


PRICES = {
    "AAPL": [100, 101, 102, 103, 104, 105, 106, 107, 108, 109],
    "SPY": [50, 50, 50.5, 50.5, 51, 51, 51.5, 51.5, 52, 52],
}
AS_OF = date(2026, 10, 19)


async def _judge(factory, *days: date) -> None:
    async with factory() as session:
        repo = AgentResultRepository(session)
        for day in days:
            await repo.upsert(
                agent_type="risk",
                symbol="AAPL",
                run_date=day,
                run_id="r",
                result={"signal": "bullish"},
            )
        await session.commit()


async def _outcomes(factory) -> dict[tuple[date, int], DecisionOutcome]:
    async with factory() as session:
        rows = (await session.execute(select(DecisionOutcome))).scalars().all()
    return {(r.decision_date, r.horizon_days): r for r in rows}


async def test_resettling_leaves_one_row_per_decision_with_the_first_values(
    pg_session_factory,
) -> None:
    await _judge(pg_session_factory, date(2026, 10, 5), date(2026, 10, 6))
    settler = OutcomeSettler(pg_session_factory, FakePrices(PRICES), horizons=(2, 5))

    first = await settler.settle(as_of=AS_OF)
    assert (first.seeded, first.settled) == (4, 4)
    rows = await _outcomes(pg_session_factory)
    assert len(rows) == 4
    row = rows[(date(2026, 10, 5), 2)]
    assert (row.status, row.entry_price, row.exit_price) == ("settled", 101.0, 103.0)
    assert row.raw_return == pytest.approx(103 / 101 - 1)
    assert row.benchmark_return == pytest.approx(50.5 / 50 - 1)
    assert row.alpha == pytest.approx(row.raw_return - row.benchmark_return)

    # A second pass, with different prices, seeds nothing and touches nothing settled
    moved = {**PRICES, "AAPL": [p * 2 for p in PRICES["AAPL"]]}
    again = await OutcomeSettler(pg_session_factory, FakePrices(moved), horizons=(2, 5)).settle(
        as_of=AS_OF
    )
    assert (again.seeded, again.settled) == (0, 0)
    after = await _outcomes(pg_session_factory)
    assert len(after) == 4
    for key, kept in after.items():
        assert (kept.id, kept.status, kept.entry_price, kept.exit_price, kept.alpha) == (
            rows[key].id,
            rows[key].status,
            rows[key].entry_price,
            rows[key].exit_price,
            rows[key].alpha,
        )
        assert kept.settled_at == rows[key].settled_at


async def test_seeding_pending_rows_from_two_sessions_at_once_keeps_one_row_each(
    pg_session_factory,
) -> None:
    await _judge(pg_session_factory, date(2026, 10, 5))

    both_read = asyncio.Barrier(2)

    async def seed() -> None:
        async with pg_session_factory() as session:
            real_execute = session.execute

            async def execute(statement, *args, **kwargs):
                if isinstance(statement, Insert):
                    # Both sessions have read "nothing there yet" before either inserts
                    await asyncio.wait_for(both_read.wait(), WAIT)
                return await real_execute(statement, *args, **kwargs)

            session.execute = execute  # type: ignore[method-assign]
            await DecisionOutcomeRepository(session).seed_pending((2, 5), "SPY")
            await session.commit()

    # Both insert the same rows at once: ON CONFLICT DO NOTHING keeps the first
    await asyncio.wait_for(asyncio.gather(seed(), seed()), 3 * WAIT)
    rows = await _outcomes(pg_session_factory)
    assert sorted(rows) == [(date(2026, 10, 5), 2), (date(2026, 10, 5), 5)]
    assert {r.status for r in rows.values()} == {"pending"}
    async with pg_session_factory() as session:
        with pytest.raises(IntegrityError):  # the unique constraint is really there
            session.add_all(
                [
                    DecisionOutcome(
                        symbol="AAPL",
                        decision_date=date(2026, 10, 5),
                        horizon_days=2,
                        benchmark="SPY",
                        status="pending",
                    )
                ]
            )
            await session.commit()


# ---------------------------------------------------------------------------
# sector_targets: Numeric(5, 2)
# ---------------------------------------------------------------------------
async def test_sector_targets_round_trip_and_replace_as_a_set(pg_session_factory) -> None:
    async with pg_session_factory() as session:
        repo = SectorTargetRepository(session)
        await repo.replace({"Technology": D("33.33"), "Energy": D("0.05"), "Cash": D("100")})
        await session.commit()
    async with pg_session_factory() as session:
        repo = SectorTargetRepository(session)
        loaded = await repo.all()
        assert loaded == {"Technology": D("33.33"), "Energy": D("0.05"), "Cash": D("100.00")}
        assert all(isinstance(v, Decimal) for v in loaded.values())
        await repo.replace({"Technology": D("40.5")})  # sectors left out lose their target
        await session.commit()
    async with pg_session_factory() as session:
        assert await SectorTargetRepository(session).all() == {"Technology": D("40.50")}


async def test_a_sector_target_is_rounded_to_two_decimals_by_the_column(pg_session_factory) -> None:
    async with pg_session_factory() as session:
        await SectorTargetRepository(session).replace({"Technology": D("12.345")})
        await session.commit()
    async with pg_session_factory() as session:
        assert await SectorTargetRepository(session).all() == {"Technology": D("12.35")}


# ---------------------------------------------------------------------------
# job_runs
# ---------------------------------------------------------------------------
async def test_job_runs_round_trip_on_postgres(pg_session_factory, monkeypatch) -> None:
    t0 = datetime(2026, 12, 1, 21, 30, 5, 123456, tzinfo=UTC)
    stamps = {
        "start1": t0,
        "end1": t0 + timedelta(minutes=2),
        "start2": t0 + timedelta(days=1),
        "end2": t0 + timedelta(days=1, minutes=1),
    }
    times = list(stamps.values())
    reads = 0

    def fake_utcnow() -> datetime:
        nonlocal reads
        reads += 1
        return times[reads - 1]  # a fifth read is an IndexError: the repo reads the clock 4 times

    monkeypatch.setattr("app.repositories.job_runs.utcnow", fake_utcnow)

    async with pg_session_factory() as session:
        repo = JobRunRepository(session)
        run1 = await repo.start("daily_pipeline")
        await repo.finish(run1.id, "partial", "2 of 13 agents failed")
        run2 = await repo.start("daily_pipeline")
        await repo.finish(run2.id, "completed")
        await session.commit()
        assert reads == len(times)  # start, finish, start, finish: each stamped once
        ids = (run1.id, run2.id)

    async with pg_session_factory() as session:
        repo = JobRunRepository(session)
        first = await repo.first("daily_pipeline")
        latest = await repo.latest("daily_pipeline")
        assert first is not None and latest is not None
        assert (first.id, latest.id) == ids
        # Timezone-aware instants come back to the microsecond
        assert first.started_at == stamps["start1"] and first.started_at.tzinfo is not None
        assert first.finished_at == stamps["end1"]
        assert (first.status, first.detail) == ("partial", "2 of 13 agents failed")
        assert (latest.status, latest.detail) == ("completed", None)
        since = stamps["start1"] + timedelta(hours=1)
        recent = await repo.latest("daily_pipeline", since=since)
        assert recent is not None and recent.id == ids[1]
        assert await repo.latest("daily_pipeline", since=stamps["end2"]) is None
        assert await repo.latest("other_job") is None
        assert await repo.first("other_job") is None
        count = (await session.execute(select(func.count()).select_from(JobRun))).scalar()
        assert count == 2
        assert (await session.execute(text("select count(*) from job_runs"))).scalar() == 2
