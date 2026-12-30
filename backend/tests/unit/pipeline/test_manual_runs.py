"""Manual pipeline runs are recorded in job_runs, also the ones that end badly (T-73)."""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.agents.registry import AgentRegistry
from app.agents.runner import RunOutcome
from app.models.job_run import JobRun
from app.pipeline import job_runs
from app.pipeline.job_runs import MANUAL_JOB_ID, JobRecorder, run_progress
from app.pipeline.launcher import PipelineBusyError, PipelineLauncher
from app.pipeline.lock import PipelineLock
from app.pipeline.orchestrator import PipelineReport

NOW = datetime(2026, 10, 28, 12, 0, tzinfo=UTC)


def _report(status: str = "completed") -> PipelineReport:
    return PipelineReport("p1", None, (RunOutcome("a", "AAPL", "r", status),))


async def _rows(session_factory) -> list[JobRun]:
    async with session_factory() as session:
        return list((await session.scalars(select(JobRun))).all())


class _Orchestrator:
    """Stands in for PipelineOrchestrator: returns, raises, or waits to be cancelled."""

    def __init__(self, result: object = None, on_run: Callable[[], None] | None = None) -> None:
        self.result = result if result is not None else _report()
        self.on_run = on_run
        self.hang = False
        self.started = asyncio.Event()

    async def run(self, symbols, **kwargs) -> object:
        self.started.set()
        if self.on_run is not None:
            self.on_run()
        if self.hang:
            await asyncio.sleep(30)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _registry() -> AgentRegistry:
    registry = AgentRegistry()
    registry.register("a", description="a")(type("A", (), {}))
    return registry


def _launcher(session_factory, orchestrator, lock=None) -> PipelineLauncher:
    return PipelineLauncher(orchestrator, _registry(), lock, JobRecorder(session_factory))


async def _settle(launcher: PipelineLauncher) -> None:
    async with asyncio.timeout(5):
        await asyncio.wait(launcher._tasks)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("result", "status"),
    [
        (_report(), "completed"),
        (_report("failed"), "partial"),
        (RuntimeError("died before the first agent"), "failed"),
    ],
)
async def test_an_api_run_is_recorded_with_how_it_ended(session_factory, result, status) -> None:
    launcher = _launcher(session_factory, _Orchestrator(result))
    await launcher.launch(["AAPL"])
    await _settle(launcher)

    (row,) = await _rows(session_factory)
    assert (row.job_id, row.status) == (MANUAL_JOB_ID, status)
    assert row.finished_at is not None and row.finished_at >= row.started_at


@pytest.mark.unit
async def test_shutdown_records_the_run_as_failed_and_still_cancels_it(
    concurrent_session_factory,
) -> None:
    orchestrator = _Orchestrator()
    orchestrator.hang = True
    launcher = _launcher(concurrent_session_factory, orchestrator)
    await launcher.launch(["AAPL"])
    async with asyncio.timeout(5):
        await orchestrator.started.wait()
    (task,) = launcher._tasks

    await launcher.aclose()

    assert task.cancelled()
    # Written by the time aclose() returns, which is before anything else closes
    (row,) = await _rows(concurrent_session_factory)
    assert row.status == "failed" and row.finished_at is not None


@pytest.mark.unit
async def test_a_run_cancelled_right_after_its_launch_is_recorded(
    concurrent_session_factory,
) -> None:
    orchestrator = _Orchestrator()
    orchestrator.hang = True
    launcher = _launcher(concurrent_session_factory, orchestrator)
    await launcher.launch(["AAPL"])

    await launcher.aclose()  # the task has not had its first step yet

    (row,) = await _rows(concurrent_session_factory)
    assert row.status == "failed"


@pytest.mark.unit
@pytest.mark.parametrize("cancel_during", ["start", "finish"])
async def test_a_cancellation_during_a_write_does_not_lose_the_record(
    concurrent_session_factory, cancel_during
) -> None:
    writing, resume = asyncio.Event(), asyncio.Event()
    calls = 0
    slow_call = 1 if cancel_during == "start" else 2

    class _Slow:
        async def __aenter__(self):
            nonlocal calls
            calls += 1
            if calls == slow_call:
                writing.set()
                await resume.wait()
            self.session = concurrent_session_factory()
            return await self.session.__aenter__()

        async def __aexit__(self, *exc):
            return await self.session.__aexit__(*exc)

    async def job() -> PipelineReport:
        return _report()

    task = asyncio.create_task(JobRecorder(_Slow).run_manual(job))
    async with asyncio.timeout(5):
        await writing.wait()
    task.cancel()
    await asyncio.sleep(0)
    task.cancel()  # a second request while the row is being written
    await asyncio.sleep(0)
    resume.set()
    with pytest.raises(asyncio.CancelledError):
        await task

    (row,) = await _rows(concurrent_session_factory)
    # Cancelled before the run began: failed. After it ended: it keeps how it ended
    assert row.status == ("failed" if cancel_during == "start" else "completed")


@pytest.mark.unit
async def test_a_cancelled_scheduled_job_is_recorded_as_before(concurrent_session_factory) -> None:
    started = asyncio.Event()

    async def job() -> None:
        started.set()
        await asyncio.sleep(30)

    recorder = JobRecorder(concurrent_session_factory)
    task = asyncio.create_task(recorder.run("daily_pipeline", job))
    async with asyncio.timeout(5):
        await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    (row,) = await _rows(concurrent_session_factory)
    assert row.status == "running"  # so /health says what it said before T-73


@pytest.mark.unit
async def test_a_refused_run_adds_no_row(session_factory) -> None:
    lock = PipelineLock(session_factory)
    launcher = _launcher(session_factory, _Orchestrator(), lock)

    with pytest.raises(ValueError):
        await launcher.launch(["BAD;"])
    with pytest.raises(KeyError):
        await launcher.launch(["AAPL"], ["zzz"])
    held = await lock.acquire()  # the daily job is running
    with pytest.raises(PipelineBusyError):
        await launcher.launch(["AAPL"])
    await held.release()

    assert await _rows(session_factory) == []


@pytest.mark.unit
async def test_a_database_that_fails_on_the_first_write_does_not_stop_the_run(
    session_factory, caplog
) -> None:
    calls = 0

    def flaky():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("db down")
        return session_factory()

    orchestrator = _Orchestrator()
    launcher = _launcher(flaky, orchestrator)
    await launcher.launch(["AAPL"])
    await _settle(launcher)

    assert orchestrator.started.is_set()
    assert "Could not record the job start" in caplog.text
    assert await _rows(session_factory) == []


@pytest.mark.unit
async def test_a_row_whose_end_cannot_be_written_does_not_fail_the_run(
    session_factory, caplog
) -> None:
    calls = 0

    def fails_second():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("db down")
        return session_factory()

    async def job() -> str:
        return "done"

    assert await JobRecorder(fails_second).run_manual(job) == "done"
    assert "Could not record the job end" in caplog.text
    (row,) = await _rows(session_factory)
    assert row.status == "running"  # read as interrupted after 4 hours


@pytest.mark.unit
async def test_a_database_that_hangs_does_not_hang_the_run(monkeypatch, caplog) -> None:
    monkeypatch.setattr(job_runs, "WRITE_TIMEOUT_SECONDS", 0.01)

    class _Hangs:
        async def __aenter__(self):
            await asyncio.sleep(30)

        async def __aexit__(self, *exc) -> None:
            return None

    async def job() -> str:
        return "done"

    async with asyncio.timeout(5):
        assert await JobRecorder(_Hangs).run_manual(job) == "done"
    assert "Could not record the job start" in caplog.text


@pytest.mark.unit
@pytest.mark.parametrize(
    ("status", "age", "expected"),
    [
        ("running", timedelta(minutes=1), "going"),
        ("running", timedelta(hours=4), "going"),
        ("running", timedelta(hours=4, seconds=1), "interrupted"),
        ("completed", timedelta(days=2), "ended"),
        ("partial", timedelta(hours=5), "ended"),
        ("failed", timedelta(minutes=1), "ended"),
    ],
)
def test_run_progress(status, age, expected) -> None:
    for started_at in (NOW - age, (NOW - age).replace(tzinfo=None)):  # SQLite reads naive
        row = JobRun(id="r", job_id=MANUAL_JOB_ID, started_at=started_at, status=status)
        assert run_progress(row, NOW) == expected


@pytest.mark.unit
async def test_the_containers_launcher_records_its_runs(session_factory, monkeypatch) -> None:
    from app.container import build_container
    from app.core.config import Settings

    container = build_container(Settings(openviking_enabled=False), session_factory)

    async def run(*args, **kwargs) -> PipelineReport:
        return PipelineReport("p1", None, ())

    monkeypatch.setattr(container.orchestrator, "run", run)
    await container.launcher.launch(["AAPL"])
    await _settle(container.launcher)
    await container.aclose()

    (row,) = await _rows(session_factory)
    assert row.job_id == MANUAL_JOB_ID
    assert json.loads(row.detail) == {"pipeline_run_id": "p1"}
