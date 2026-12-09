"""
Catch-up after the host slept, tested by behavior: a real APScheduler fires the real
jobs from create_scheduler() with a frozen clock and a due time in the past.

No wall-clock waiting: the clock APScheduler reads is frozen, and each test waits on
the scheduler's own job event, not on a sleep.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest
from apscheduler.events import (
    EVENT_JOB_ERROR,
    EVENT_JOB_EXECUTED,
    EVENT_JOB_MISSED,
    JobExecutionEvent,
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.scheduler import (
    DAILY_JOB_ID,
    MAINTENANCE_JOB_ID,
    create_scheduler,
)
from app.core.config import Settings
from app.models.job_run import JobRun
from app.pipeline.job_runs import JobRecorder, job_state
from app.pipeline.orchestrator import PipelineReport

NY = ZoneInfo("America/New_York")
# Wednesday 2026-12-09, 18:30 New York = the daily run's time (EST, UTC-5)
DAILY_DUE = datetime(2026, 12, 9, 18, 30, tzinfo=NY)
MAINTENANCE_DUE = datetime(2026, 12, 9, 3, 15, tzinfo=NY)
H = timedelta(hours=1)


def _freeze_clock(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    """Every `datetime.now()` APScheduler makes (scheduler loop and executor) returns `now`."""

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[no-untyped-def]
            return now.astimezone(tz) if tz else now.replace(tzinfo=None)

    monkeypatch.setattr("apscheduler.schedulers.base.datetime", Frozen)
    monkeypatch.setattr("apscheduler.executors.base.datetime", Frozen)


class _Rig:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self.orchestrator = AsyncMock()
        self.orchestrator.run.return_value = PipelineReport("p1", run_date=None, outcomes=())
        self.maintenance = AsyncMock()
        self.scheduler: AsyncIOScheduler = create_scheduler(
            self.orchestrator,
            AsyncMock(return_value=["AAPL"]),
            self.maintenance,
            recorder=JobRecorder(session_factory),
        )

    async def fire(self, job_id: str, due: datetime) -> JobExecutionEvent:
        """Make `job_id` due at `due` (the clock is already frozen later) and wait for its event."""
        done: asyncio.Future[JobExecutionEvent] = asyncio.get_running_loop().create_future()

        def on_event(event: JobExecutionEvent) -> None:
            if event.job_id == job_id and not done.done():
                done.set_result(event)

        self.scheduler.add_listener(
            on_event, EVENT_JOB_EXECUTED | EVENT_JOB_MISSED | EVENT_JOB_ERROR
        )
        self.scheduler.start(paused=True)
        try:
            self.scheduler.modify_job(job_id, next_run_time=due)
            self.scheduler.resume()
            return await asyncio.wait_for(done, timeout=5)
        finally:
            self.scheduler.shutdown(wait=False)

    async def runs(self, job_id: str) -> list[JobRun]:
        async with self.session_factory() as session:
            return list(
                (await session.scalars(select(JobRun).where(JobRun.job_id == job_id))).all()
            )


@pytest.fixture
def rig(session_factory: async_sessionmaker[AsyncSession]) -> _Rig:
    return _Rig(session_factory)


@pytest.mark.unit
async def test_a_daily_run_3h_late_still_runs_once(rig: _Rig, monkeypatch) -> None:
    _freeze_clock(monkeypatch, DAILY_DUE + 3 * H)

    event = await rig.fire(DAILY_JOB_ID, DAILY_DUE)

    assert event.code == EVENT_JOB_EXECUTED
    rig.orchestrator.run.assert_awaited_once_with(["AAPL"])
    assert [run.status for run in await rig.runs(DAILY_JOB_ID)] == ["completed"]


@pytest.mark.unit
async def test_a_daily_run_17h_late_is_dropped_and_shows_as_missed(
    rig: _Rig, monkeypatch, caplog: pytest.LogCaptureFixture
) -> None:
    now = DAILY_DUE + 17 * H  # Thursday 11:30 New York, before the open
    _freeze_clock(monkeypatch, now)
    caplog.set_level(logging.WARNING, logger="apscheduler.executors.default")

    event = await rig.fire(DAILY_JOB_ID, DAILY_DUE)

    assert event.code == EVENT_JOB_MISSED
    assert event.scheduled_run_time == DAILY_DUE
    rig.orchestrator.run.assert_not_awaited()
    assert "was missed by 17:00:00" in caplog.text
    # Nothing started, so job_runs has no row and /health's job state reports the day missed
    assert await rig.runs(DAILY_JOB_ID) == []
    assert await job_state(
        rig.session_factory, DAILY_JOB_ID, Settings().pipeline_schedule, now
    ) == ("missed")


@pytest.mark.unit
async def test_three_missed_days_coalesce_into_one_run(rig: _Rig, monkeypatch) -> None:
    # Due Monday, Tuesday and Wednesday at 18:30; the host wakes Wednesday 21:30
    _freeze_clock(monkeypatch, DAILY_DUE + 3 * H)

    event = await rig.fire(DAILY_JOB_ID, DAILY_DUE - timedelta(days=2))

    assert event.code == EVENT_JOB_EXECUTED
    assert event.scheduled_run_time == DAILY_DUE  # the latest of the three
    rig.orchestrator.run.assert_awaited_once()
    assert len(await rig.runs(DAILY_JOB_ID)) == 1


@pytest.mark.unit
@pytest.mark.parametrize(
    ("job_id", "due"),
    [(DAILY_JOB_ID, DAILY_DUE), (MAINTENANCE_JOB_ID, MAINTENANCE_DUE)],
)
async def test_every_job_gets_the_same_catch_up_window(
    rig: _Rig, monkeypatch, job_id: str, due: datetime
) -> None:
    _freeze_clock(monkeypatch, due + 3 * H)
    event = await rig.fire(job_id, due)
    assert event.code == EVENT_JOB_EXECUTED

    late = _Rig(rig.session_factory)
    _freeze_clock(monkeypatch, due + 17 * H)
    assert (await late.fire(job_id, due)).code == EVENT_JOB_MISSED


@pytest.mark.unit
def test_coalesce_is_set_explicitly_on_both_jobs() -> None:
    # A job that is still pending (scheduler not started) only carries the options it was
    # given, so reading `coalesce` here would raise AttributeError if the app left it to
    # APScheduler's default.
    scheduler = create_scheduler(AsyncMock(), AsyncMock(), AsyncMock())
    for job_id in (DAILY_JOB_ID, MAINTENANCE_JOB_ID):
        job = scheduler.get_job(job_id)
        assert job.coalesce is True
        assert job.misfire_grace_time == 16 * 3600
