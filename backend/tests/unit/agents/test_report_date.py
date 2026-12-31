"""A reused `earnings` result keeps the next report date fresh (T-74, ADR-0002 section 3)."""

import logging
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import delete, func, select

from app.agents.catalog import load_agents
from app.agents.refresh import RefreshBook, latest_report
from app.agents.registry import registry
from app.agents.runner import AgentRunner, RunOutcome
from app.knowledge.store import NullKnowledgeStore
from app.models.agent_result import AgentResult
from app.models.claim import Claim
from app.providers.cache import TTLCache
from app.providers.fmp import DailyCallBudget, FmpClient
from app.providers.http import HttpClient
from app.providers.rate_limit import RateLimiter
from tests.factories import FakeFmp, FakeLLM, make_context

DAY = date(2026, 8, 3)
NEXT = DAY + timedelta(days=1)
load_agents()

REPORTED = {"date": "2026-05-01", "epsActual": 1.6, "epsEstimated": 1.5}
ANNOUNCED = {"date": "2026-11-02", "epsActual": None, "epsEstimated": 1.7}


def _rows(*upcoming: dict[str, Any]) -> list[dict[str, Any]]:
    return [*upcoming, *[REPORTED] * 4]


def _earnings(fmp: Any, llm: FakeLLM | None = None):
    return registry.get("earnings").agent_cls(make_context(fmp=fmp, llm=llm or FakeLLM()))


async def _stored(session_factory, day: date, agent: str = "earnings") -> dict[str, Any]:
    async with session_factory() as session:
        row = await session.scalar(
            select(AgentResult).where(AgentResult.agent_type == agent, AgentResult.run_date == day)
        )
        assert row is not None
        return row.result_json


async def _claims(session_factory) -> int:
    async with session_factory() as session:
        return await session.scalar(select(func.count()).select_from(Claim))


async def _first_then_reuse(
    session_factory, first_rows: list[dict], later_rows: list[dict]
) -> tuple[dict, dict, RunOutcome]:
    fmp = FakeFmp(surprises=first_rows)
    agent = _earnings(fmp)
    runner = AgentRunner(session_factory, NullKnowledgeStore())
    assert (await runner.run(agent, "AAPL", DAY)).status == "completed"
    fmp.data["surprises"] = later_rows
    outcome = await runner.run(agent, "AAPL", NEXT)
    assert outcome.status == "reused"
    return await _stored(session_factory, DAY), await _stored(session_factory, NEXT), outcome


@pytest.mark.unit
async def test_a_moved_date_and_the_day_it_was_read_are_the_only_changes(session_factory) -> None:
    llm = FakeLLM()
    fmp = FakeFmp(surprises=_rows(ANNOUNCED))
    agent = _earnings(fmp, llm)
    runner = AgentRunner(
        session_factory, NullKnowledgeStore(), earnings_rows=fmp.get_earnings_surprises
    )
    await runner.run(agent, "AAPL", DAY)
    before = await _stored(session_factory, DAY)
    assert await _claims(session_factory) == 1
    async with session_factory() as session:  # a repeat would be ignored, and so go unseen
        await session.execute(delete(Claim))
        await session.commit()
    fmp.data["surprises"] = _rows({**ANNOUNCED, "date": "2026-11-09"})

    outcome = await runner.run(agent, "AAPL", NEXT)

    copy = await _stored(session_factory, NEXT)
    assert before["next_earnings"] != "2026-11-09"
    assert copy == {
        **before,
        "reused_from": DAY.isoformat(),
        "next_earnings": "2026-11-09",
        "next_earnings_read_on": NEXT.isoformat(),
    }
    assert outcome.result is not None
    assert outcome.result.model_dump(mode="json") == copy
    assert len(llm.calls) == 1
    assert await _claims(session_factory) == 0


@pytest.mark.unit
async def test_a_date_that_became_known(session_factory) -> None:
    class NoCalendar:
        def __getattr__(self, name: str) -> Any:
            return getattr(make_context().yfinance, name)

        async def get_earnings_dates(self, symbol: str) -> Any:
            return None

    fmp = FakeFmp(surprises=_rows())
    agent = registry.get("earnings").agent_cls(make_context(fmp=fmp, yfinance=NoCalendar()))
    runner = AgentRunner(session_factory, NullKnowledgeStore())
    await runner.run(agent, "AAPL", DAY)
    assert (await _stored(session_factory, DAY))["next_earnings"] == "Unknown"
    fmp.data["surprises"] = _rows(ANNOUNCED)

    await runner.run(agent, "AAPL", NEXT)

    copy = await _stored(session_factory, NEXT)
    assert (copy["next_earnings"], copy["next_earnings_read_on"]) == ("2026-11-02", "2026-08-04")


@pytest.mark.unit
@pytest.mark.parametrize(
    "later",
    [
        [],
        _rows(),
        _rows({**ANNOUNCED, "date": "2026-08-03"}),  # passed by the day of the reuse
        _rows({**ANNOUNCED, "date": "soon"}),
    ],
    ids=["no-rows", "reported-only", "past", "malformed"],
)
async def test_no_upcoming_report_changes_nothing(session_factory, later: list) -> None:
    before, copy, _ = await _first_then_reuse(session_factory, _rows(ANNOUNCED), later)
    assert copy == {**before, "reused_from": DAY.isoformat()}


@pytest.mark.unit
async def test_a_report_on_the_run_date_is_still_the_next_one(session_factory) -> None:
    today = {**ANNOUNCED, "date": NEXT.isoformat()}
    _, copy, _ = await _first_then_reuse(session_factory, _rows(ANNOUNCED), _rows(today))
    assert (copy["next_earnings"], copy["next_earnings_read_on"]) == ("2026-08-04", "2026-08-04")


@pytest.mark.unit
async def test_a_later_day_without_news_keeps_the_read_day(session_factory) -> None:
    fmp = FakeFmp(surprises=_rows(ANNOUNCED))
    agent = _earnings(fmp)
    runner = AgentRunner(session_factory, NullKnowledgeStore())
    await runner.run(agent, "AAPL", DAY)
    await runner.run(agent, "AAPL", NEXT)
    fmp.data["surprises"] = []

    await runner.run(agent, "AAPL", NEXT + timedelta(days=1))

    copy = await _stored(session_factory, NEXT + timedelta(days=1))
    assert (copy["next_earnings"], copy["next_earnings_read_on"]) == ("2026-11-02", "2026-08-04")


@pytest.mark.unit
async def test_a_malformed_row_is_skipped(session_factory) -> None:
    bad = [
        {"date": "2026-08-99", "epsActual": None},
        {"date": "soon", "epsActual": None},
        {"date": None, "epsActual": None},
        {"date": "2026-13-01", "epsActual": None},
        {"epsActual": None},
    ]
    _, copy, _ = await _first_then_reuse(session_factory, _rows(), [*bad, ANNOUNCED])
    assert copy["next_earnings"] == "2026-11-02"


@pytest.mark.unit
async def test_a_failed_read_reuses_the_result_as_before(
    session_factory, caplog: pytest.LogCaptureFixture
) -> None:
    class Down(FakeFmp):
        down = False

        async def get_earnings_surprises(self, symbol: str) -> list[dict]:
            if self.down:
                raise RuntimeError("FMP is down")
            return await super().get_earnings_surprises(symbol)

    fmp = Down(surprises=_rows(ANNOUNCED))
    agent = _earnings(fmp)
    runner = AgentRunner(session_factory, NullKnowledgeStore())
    await runner.run(agent, "AAPL", DAY)
    fmp.down = True

    with caplog.at_level(logging.WARNING, logger="app.agents.runner"):
        outcome = await runner.run(agent, "AAPL", NEXT)

    assert outcome.status == "reused"
    before = await _stored(session_factory, DAY)
    assert await _stored(session_factory, NEXT) == {**before, "reused_from": DAY.isoformat()}
    assert "Could not refresh the reused result" in caplog.text


@pytest.mark.unit
async def test_a_past_date_run_never_reaches_the_step(
    session_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    agent = _earnings(FakeFmp(surprises=_rows(ANNOUNCED)))
    runner = AgentRunner(session_factory, NullKnowledgeStore())
    await runner.run(agent, "AAPL", DAY)

    async def never(*args: Any) -> Any:
        raise AssertionError("the step ran on a past-date run")

    monkeypatch.setattr(agent, "refresh_reused", never)
    outcome = await runner.run(agent, "AAPL", NEXT, as_of=NEXT)

    assert outcome.status == "completed"
    assert "next_earnings_read_on" not in await _stored(session_factory, NEXT)


@pytest.mark.unit
async def test_another_agents_reuse_is_a_plain_copy(session_factory) -> None:
    agent = registry.get("growth").agent_cls(make_context())
    runner = AgentRunner(session_factory, NullKnowledgeStore())
    await runner.run(agent, "AAPL", DAY)

    assert (await runner.run(agent, "AAPL", NEXT)).status == "reused"

    before = await _stored(session_factory, DAY, "growth")
    assert await _stored(session_factory, NEXT, "growth") == {
        **before,
        "reused_from": DAY.isoformat(),
    }


@pytest.mark.unit
async def test_a_normal_run_adds_no_fmp_request(session_factory) -> None:
    requests: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request.url.path)
        return httpx.Response(200, json=_rows(ANNOUNCED))

    def client() -> FmpClient:  # a new process-day: nothing cached yet
        transport = httpx.MockTransport(handler)
        http = HttpClient(RateLimiter({}, default_rps=1000), TTLCache(60), transport=transport)
        return FmpClient(http, api_key="k", budget=DailyCallBudget(limit=100))

    await AgentRunner(session_factory, NullKnowledgeStore()).run(_earnings(client()), "AAPL", DAY)
    requests.clear()
    fmp = client()

    async def reported(symbol: str) -> date | None:  # as app/container.py wires it
        return latest_report(await fmp.get_earnings_surprises(symbol))

    runner = AgentRunner(session_factory, NullKnowledgeStore(), RefreshBook(), reported)

    assert (await runner.run(_earnings(fmp), "AAPL", NEXT)).status == "reused"

    assert (await _stored(session_factory, NEXT))["next_earnings"] == "2026-11-02"
    assert requests == ["/stable/earnings"]  # the new-report check's, and no other
