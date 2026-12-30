"""scripts.run_pipeline and scripts.verify record their runs in job_runs (T-73)."""

import asyncio
import signal
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agents.registry import AgentRegistry
from app.agents.runner import RunOutcome
from app.core.clock import market_today
from app.models.job_run import JobRun
from app.pipeline.orchestrator import PipelineReport
from scripts import run_pipeline, verify

REPORT = PipelineReport("p1", market_today(), (RunOutcome("a", "AAPL", "r", "completed"),))


class _Harness:
    """A container whose pipeline is faked; job_runs is the real table."""

    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory
        self.behaviour = "complete"  # or "crash", "interrupt"
        self.runs = 0
        self.rows_at_close: list[str] = []
        registry = AgentRegistry()
        registry.register("a", description="a")(type("A", (), {}))
        self.container = SimpleNamespace(
            orchestrator=SimpleNamespace(run=self._run),
            registry=registry,
            session_factory=session_factory,
            aclose=self._aclose,
        )

    async def _run(self, symbols, **kwargs) -> PipelineReport:
        self.runs += 1
        if self.behaviour == "crash":
            raise RuntimeError("died before the first agent")
        if self.behaviour == "interrupt":
            signal.raise_signal(signal.SIGINT)  # Ctrl-C
            await asyncio.sleep(30)
        return REPORT

    async def rows(self) -> list[JobRun]:
        async with self.session_factory() as session:
            return list((await session.scalars(select(JobRun))).all())

    async def _aclose(self) -> None:
        self.rows_at_close = [row.status for row in await self.rows()]


@pytest.fixture
def harness(concurrent_session_factory, monkeypatch) -> _Harness:
    harness = _Harness(concurrent_session_factory)
    for script in (run_pipeline, verify):
        monkeypatch.setattr(script, "build_container", lambda *_: harness.container)
        monkeypatch.setattr(script, "AsyncSessionLocal", concurrent_session_factory)
    monkeypatch.setattr(run_pipeline, "render_report", lambda report: "")

    async def preflight(*args) -> list:
        return []

    async def build_report(*args) -> SimpleNamespace:
        return SimpleNamespace(verdict="PASS")

    monkeypatch.setattr(verify, "run_preflight", preflight)
    monkeypatch.setattr(verify, "ready", lambda checks: True)
    monkeypatch.setattr(verify, "render_preflight", lambda checks: "")
    monkeypatch.setattr(verify, "build_report", build_report)
    monkeypatch.setattr(verify, "render", lambda report: "")
    return harness


SCRIPTS = [run_pipeline, verify]


@pytest.mark.unit
@pytest.mark.parametrize("script", SCRIPTS)
async def test_a_command_line_run_is_recorded(harness, script) -> None:
    assert await script.main(["AAPL"]) == 0
    (row,) = await harness.rows()
    assert (row.job_id, row.status) == ("manual_pipeline", "completed")
    assert row.started_at is not None and row.finished_at is not None


@pytest.mark.unit
@pytest.mark.parametrize("script", SCRIPTS)
async def test_a_command_line_run_that_crashes_is_recorded(harness, script) -> None:
    harness.behaviour = "crash"
    with pytest.raises(RuntimeError):
        await script.main(["AAPL"])
    assert harness.rows_at_close == ["failed"]


@pytest.mark.unit
@pytest.mark.parametrize("script", SCRIPTS)
def test_ctrl_c_records_the_run_before_the_connections_close(harness, script) -> None:
    harness.behaviour = "interrupt"
    with pytest.raises(KeyboardInterrupt):
        asyncio.run(script.main(["AAPL"]))
    assert harness.rows_at_close == ["failed"]


@pytest.mark.unit
@pytest.mark.parametrize("args", [["BAD;"], ["AAPL", "--agents", "zzz"]])
async def test_a_refused_command_line_run_adds_no_row(harness, args) -> None:
    with pytest.raises((ValueError, KeyError)):
        await run_pipeline.main(args)
    assert await harness.rows() == []


@pytest.mark.unit
async def test_verify_refuses_a_bad_symbol_without_a_row(harness) -> None:
    with pytest.raises(ValueError):
        await verify.main(["BAD;"])
    assert await harness.rows() == []


@pytest.mark.unit
async def test_a_run_of_a_past_date_adds_no_row(harness) -> None:
    past = (market_today() - timedelta(days=1)).isoformat()
    assert await run_pipeline.main(["AAPL", "--date", past]) == 0
    assert harness.runs == 1
    assert await harness.rows() == []


@pytest.mark.unit
async def test_a_run_dated_today_is_recorded(harness) -> None:
    await run_pipeline.main(["AAPL", "--date", market_today().isoformat()])
    assert len(await harness.rows()) == 1


@pytest.mark.unit
async def test_verify_that_is_not_ready_or_has_nothing_to_run_adds_no_row(
    harness, monkeypatch
) -> None:
    assert await verify.main([]) == 0  # an empty watchlist
    monkeypatch.setattr(verify, "ready", lambda checks: False)
    assert await verify.main(["AAPL"]) == 2
    assert await harness.rows() == []
