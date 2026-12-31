"""
The host sleeps while the scheduler waits (T-76).

A sleeping VM (Docker Desktop on a laptop) stops CLOCK_MONOTONIC, which is what an
event loop's timers count, while the wall clock moves on. Both clocks are faked here,
separately: `wall` is what APScheduler reads as now, and `monotonic` moves the event
loop's own time, so its timers fire. No real waiting.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.agents.runner import RunOutcome
from app.agents.scheduler import DAILY_JOB_ID, create_scheduler
from app.pipeline.orchestrator import PipelineReport

NY = ZoneInfo("America/New_York")
DUE = datetime(2026, 12, 9, 18, 30, tzinfo=NY)  # a Wednesday, the daily run's time
# "Within about a minute": the most monotonic time a due job may still need
ONE_CHECK = 61.0


class Clocks:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, wall: datetime) -> None:
        self.wall = wall
        self._slept = 0.0
        clocks = self

        class Wall(datetime):
            @classmethod
            def now(cls, tz=None):  # type: ignore[no-untyped-def]
                return clocks.wall.astimezone(tz) if tz else clocks.wall.replace(tzinfo=None)

        monkeypatch.setattr("apscheduler.schedulers.base.datetime", Wall)
        monkeypatch.setattr("apscheduler.executors.base.datetime", Wall)
        monkeypatch.setattr("app.pipeline.retry.utcnow", lambda: clocks.wall)
        loop = asyncio.get_running_loop()
        real_time = loop.time
        monkeypatch.setattr(loop, "time", lambda: real_time() + clocks._slept)

    async def pass_time(self, *, wall: timedelta, monotonic: float) -> None:
        self.wall += wall
        self._slept += monotonic
        await settle()


async def settle() -> None:
    """Let due timers, and the callbacks and tasks they start, run."""
    for _ in range(20):
        await asyncio.sleep(0)


async def started(**kwargs) -> tuple[AsyncIOScheduler, AsyncMock]:  # type: ignore[no-untyped-def]
    orchestrator = AsyncMock()
    orchestrator.run.return_value = PipelineReport("p1", run_date=None, outcomes=())
    scheduler = create_scheduler(orchestrator, AsyncMock(return_value=["AAPL"]), **kwargs)
    scheduler.start()
    await settle()
    return scheduler, orchestrator


async def stop(scheduler: AsyncIOScheduler) -> None:
    scheduler.shutdown(wait=False)
    await settle()


@pytest.mark.unit
async def test_a_job_that_fell_due_during_sleep_runs_within_a_minute_of_waking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clocks = Clocks(monkeypatch, DUE - timedelta(hours=8))
    scheduler, orchestrator = await started()

    # Asleep from 10:30 to 19:00: the wall clock passes 18:30, the loop's clock barely moves
    await clocks.pass_time(wall=timedelta(hours=8, minutes=30), monotonic=ONE_CHECK)

    orchestrator.run.assert_awaited_once_with(["AAPL"])

    # Later checks don't run it again
    for _ in range(3):
        await clocks.pass_time(wall=timedelta(minutes=1), monotonic=ONE_CHECK)
    orchestrator.run.assert_awaited_once()
    assert scheduler.get_job(DAILY_JOB_ID).next_run_time == DUE + timedelta(days=1)
    await stop(scheduler)


@pytest.mark.unit
async def test_a_retry_added_while_running_is_not_delayed_by_sleep(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clocks = Clocks(monkeypatch, DUE + timedelta(minutes=1))  # today's run is past
    registry = MagicMock()
    registry.downstream.return_value = ["moat"]
    scheduler, orchestrator = await started(registry=registry)
    failed = RunOutcome("moat", "AAPL", "r1", "failed", error="x")
    retry = scheduler.get_job(DAILY_JOB_ID).kwargs["retry"]
    assert retry.plan(PipelineReport("p1", run_date=DUE.date(), outcomes=(failed,)))
    await settle()

    await clocks.pass_time(wall=timedelta(minutes=45), monotonic=ONE_CHECK)

    orchestrator.run.assert_awaited_once_with(
        ["AAPL"], agents=["moat"], force=True, run_date=DUE.date()
    )
    await stop(scheduler)


@pytest.mark.unit
async def test_a_failed_check_does_not_stop_later_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clocks = Clocks(monkeypatch, DUE - timedelta(hours=8))
    scheduler, orchestrator = await started()
    process_jobs = scheduler._process_jobs
    failures = [RuntimeError("boom")]

    def flaky() -> float | None:
        if failures:
            raise failures.pop()
        return process_jobs()

    monkeypatch.setattr(scheduler, "_process_jobs", flaky)

    await clocks.pass_time(wall=timedelta(minutes=1), monotonic=ONE_CHECK)
    assert failures == []  # the periodic check ran, and raised
    await clocks.pass_time(wall=timedelta(hours=9), monotonic=ONE_CHECK)

    orchestrator.run.assert_awaited_once()
    await stop(scheduler)


@pytest.mark.unit
async def test_checks_are_silent_and_end_with_the_scheduler(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    clocks = Clocks(monkeypatch, DUE - timedelta(hours=8))
    scheduler, orchestrator = await started()
    caplog.set_level(logging.INFO)
    caplog.clear()
    tasks = asyncio.all_tasks()

    for _ in range(5):
        await clocks.pass_time(wall=timedelta(minutes=1), monotonic=ONE_CHECK)

    assert caplog.records == []
    assert asyncio.all_tasks() == tasks  # a timer, not a task of its own
    await stop(scheduler)
    loop = asyncio.get_running_loop()
    assert [h for h in loop._scheduled if not h.cancelled()] == []  # type: ignore[attr-defined]
    orchestrator.run.assert_not_awaited()
