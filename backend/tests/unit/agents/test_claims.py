"""Claims recorded by AgentRunner with fresh, live results (ADR-0001 §1)."""

import logging
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.agents.earnings import EarningsAgent
from app.agents.growth import GrowthAgent
from app.agents.moat import MoatAgent
from app.agents.risk import RiskAgent
from app.agents.runner import AgentRunner
from app.agents.valuation import ValuationAgent
from app.core.logging import ContextFilter
from app.knowledge.store import NullKnowledgeStore
from app.models.agent_result import AgentResult
from app.models.claim import Claim
from app.repositories.claims import ClaimRepository
from tests.factories import INFO, FakeFmp, FakeLLM, FakeYFinance, make_context

RUN_DATE = date(2026, 10, 23)
NEXT_DAY = date(2026, 10, 26)
ANNUAL_DUE = date(2026, 12, 29)  # FakeFmp's latest fiscal year ends 2025-09-30
AGENTS = (EarningsAgent, GrowthAgent, ValuationAgent, RiskAgent, MoatAgent)


def _earnings_rows(eps: float | None = 1.7, revenue: float | None = 1.2e11, **extra) -> list:
    upcoming = {
        "date": "2026-10-30",
        "epsActual": None,
        "epsEstimated": eps,
        "revenueActual": None,
        "revenueEstimated": revenue,
    }
    past = [
        {
            "date": day,
            "epsActual": 1.6,
            "epsEstimated": 1.5,
            "revenueActual": 1.1e11,
            "revenueEstimated": 1.0e11,
        }
        for day in ("2026-07-30", "2026-04-30", "2026-01-29", "2025-10-30")
    ]
    return [{**row, **extra} for row in [upcoming, *past]]


def _fmp(**overrides) -> FakeFmp:
    return FakeFmp(**{"surprises": _earnings_rows(), **overrides})


def _llm(signal: str = "bullish", **kwargs) -> FakeLLM:
    return FakeLLM({"signal": signal, "confidence": 70.0, "reasoning": "Because"}, **kwargs)


class _Harness:
    def __init__(self, session_factory, fmp: FakeFmp | None = None, reader: bool = True) -> None:
        self.session_factory = session_factory
        self.fmp = fmp or _fmp()
        self.consensus_reads = 0
        self.runner = AgentRunner(
            session_factory, NullKnowledgeStore(), earnings_rows=self._read if reader else None
        )

    async def _read(self, symbol: str) -> list[dict]:
        self.consensus_reads += 1
        return await self.fmp.get_earnings_surprises(symbol)

    async def run(self, agent_cls, day: date = RUN_DATE, *, llm=None, yfinance=None, **kwargs):
        ctx = make_context(fmp=self.fmp, llm=llm or _llm(), yfinance=yfinance)
        return await self.runner.run(agent_cls(ctx), "AAPL", day, **kwargs)

    async def claims(self) -> list[Claim]:
        async with self.session_factory() as session:
            stmt = select(Claim).order_by(Claim.run_date, Claim.claim_type)
            return list((await session.execute(stmt)).scalars().all())


@pytest.mark.unit
@pytest.mark.parametrize(
    ("agent_cls", "expected"),
    [
        (
            EarningsAgent,
            {"eps_vs_consensus": ("eps", "gte", 1.7, "quarterly_report", date(2026, 10, 30), 1.6)},
        ),
        (
            GrowthAgent,
            {
                "revenue_vs_consensus": (
                    "revenue",
                    "gte",
                    1.2e11,
                    "quarterly_report",
                    date(2026, 10, 30),
                    1.1e11,
                )
            },
        ),
        (
            ValuationAgent,
            {
                "revenue_growth": (
                    "revenue_growth_yoy",
                    "gte",
                    0.03,
                    "annual_report",
                    ANNUAL_DUE,
                    0.08,
                )
            },
        ),
        (
            RiskAgent,
            {
                "debt_to_equity": (
                    "debt_to_equity",
                    "lte",
                    3.0,
                    "annual_report",
                    ANNUAL_DUE,
                    1.5,
                ),
                "current_ratio": ("current_ratio", "gte", 1.0, "annual_report", ANNUAL_DUE, 1.0),
            },
        ),
        (
            MoatAgent,
            {"gross_margin": ("gross_margin", "gte", 0.43, "annual_report", ANNUAL_DUE, 0.45)},
        ),
    ],
)
async def test_a_fresh_result_records_its_claims(session_factory, agent_cls, expected) -> None:
    harness = _Harness(session_factory)
    outcome = await harness.run(agent_cls)
    assert outcome.status == "completed"

    claims = {c.claim_type: c for c in await harness.claims()}
    assert claims.keys() == expected.keys()
    for claim_type, (metric, direction, threshold, due_event, due_by, baseline) in expected.items():
        claim = claims[claim_type]
        assert (claim.metric, claim.direction, claim.due_event) == (metric, direction, due_event)
        assert claim.threshold == pytest.approx(threshold)
        assert claim.baseline_value == pytest.approx(baseline)
        assert (claim.due_by, claim.baseline_source, claim.status) == (due_by, "fmp", "open")
        assert (claim.agent, claim.symbol, claim.run_id) == (agent_cls.name, "AAPL", outcome.run_id)
        assert (claim.signal, claim.run_date, claim.rule_version) == ("bullish", RUN_DATE, 1)


@pytest.mark.unit
async def test_a_second_run_of_the_day_records_nothing_new(session_factory) -> None:
    harness = _Harness(session_factory)
    for agent_cls in AGENTS:
        await harness.run(agent_cls)
    first = [(c.id, c.threshold) for c in await harness.claims()]
    assert len(first) == 6

    for agent_cls in AGENTS:
        assert (await harness.run(agent_cls)).status == "skipped"
    harness.fmp.data["surprises"] = _earnings_rows(eps=2.0, revenue=2.0e11)
    for agent_cls in AGENTS:  # --force reruns, and the first claim of the day stands
        assert (await harness.run(agent_cls, force=True)).status == "completed"
    assert [(c.id, c.threshold) for c in await harness.claims()] == first


@pytest.mark.unit
async def test_a_later_day_records_only_what_changed(session_factory) -> None:
    harness = _Harness(session_factory)
    await harness.run(EarningsAgent)
    await harness.run(EarningsAgent, NEXT_DAY, force=True)
    assert len(await harness.claims()) == 1  # the same test as the open one

    harness.fmp.data["surprises"] = _earnings_rows(eps=1.8)
    await harness.run(EarningsAgent, NEXT_DAY + timedelta(days=1), force=True)
    assert [c.threshold for c in await harness.claims()] == [1.7, 1.8]


@pytest.mark.unit
async def test_the_same_consensus_for_the_next_quarter_is_a_new_claim(session_factory) -> None:
    harness = _Harness(session_factory)
    await harness.run(EarningsAgent)
    (first,) = await harness.claims()

    # The report of 10-30 arrives, nothing resolves the claim yet, and analysts expect
    # the same EPS of the quarter after
    upcoming, *past = _earnings_rows()
    harness.fmp.data["surprises"] = [
        {**upcoming, "date": "2027-01-29"},
        {**upcoming, "epsActual": 1.8, "revenueActual": 1.3e11},
        *past,
    ]
    await harness.run(EarningsAgent, date(2026, 11, 2), force=True)

    old, new = await harness.claims()
    assert (old.id, old.baseline_period, old.due_by, old.status) == (
        first.id,
        date(2026, 7, 30),
        date(2026, 10, 30),
        "open",
    )
    assert (new.threshold, new.baseline_period, new.due_by) == (
        old.threshold,
        date(2026, 10, 30),
        date(2027, 1, 29),
    )


@pytest.mark.unit
async def test_a_rescheduled_report_is_not_a_second_claim(session_factory) -> None:
    harness = _Harness(session_factory)
    await harness.run(EarningsAgent)

    upcoming, *past = _earnings_rows()
    harness.fmp.data["surprises"] = [{**upcoming, "date": "2026-11-04"}, *past]
    await harness.run(EarningsAgent, NEXT_DAY, force=True)

    (claim,) = await harness.claims()
    assert claim.due_by == date(2026, 10, 30)


@pytest.mark.unit
async def test_a_reused_result_records_nothing(session_factory) -> None:
    harness = _Harness(session_factory)
    await harness.run(EarningsAgent)
    harness.fmp.data["surprises"] = _earnings_rows(eps=2.0)

    assert (await harness.run(EarningsAgent, NEXT_DAY)).status == "reused"
    assert [c.threshold for c in await harness.claims()] == [1.7]
    assert harness.consensus_reads == 1


@pytest.mark.unit
async def test_a_run_of_a_past_date_records_nothing(session_factory) -> None:
    harness = _Harness(session_factory)
    for agent_cls in AGENTS:
        assert (await harness.run(agent_cls, as_of=RUN_DATE)).status == "completed"
    assert await harness.claims() == []
    assert harness.consensus_reads == 0


@pytest.mark.unit
async def test_a_result_that_needs_review_records_nothing(session_factory) -> None:
    harness = _Harness(session_factory)
    for agent_cls in (ValuationAgent, RiskAgent):  # both would claim on their fallback signal
        outcome = await harness.run(agent_cls, llm=_llm(fail=True))
        assert outcome.result is not None and outcome.result.needs_review
    assert await harness.claims() == []


@pytest.mark.unit
async def test_a_neutral_signal_skips_the_claims_that_need_a_side(session_factory, caplog) -> None:
    caplog.set_level(logging.INFO, logger="app.agents.runner")
    harness = _Harness(session_factory)
    for agent_cls in (EarningsAgent, GrowthAgent, MoatAgent, RiskAgent, ValuationAgent):
        await harness.run(agent_cls, llm=_llm("neutral"))

    types = {c.claim_type for c in await harness.claims()}
    assert types == {"debt_to_equity", "current_ratio", "revenue_growth"}
    skipped = {r.claim_type: r.reason for r in caplog.records if r.msg == "No claim recorded"}
    assert skipped.keys() == {"eps_vs_consensus", "revenue_vs_consensus", "gross_margin"}


@pytest.mark.unit
async def test_a_bearish_call_expects_a_miss_and_assumes_no_sound_balance_sheet(
    session_factory,
) -> None:
    harness = _Harness(session_factory)
    for agent_cls in (EarningsAgent, GrowthAgent, MoatAgent, RiskAgent):
        await harness.run(agent_cls, llm=_llm("bearish"))
    claims = await harness.claims()
    assert {(c.claim_type, c.direction) for c in claims} == {
        ("eps_vs_consensus", "lt"),
        ("revenue_vs_consensus", "lt"),
    }


@pytest.mark.unit
@pytest.mark.parametrize(
    ("surprises", "reason"),
    [
        ([], "no upcoming report"),
        (_earnings_rows(eps=None, revenue=None), "consensus"),
        (_earnings_rows()[1:], "no upcoming report"),
        ([{**_earnings_rows()[0], "date": "2026-10-23"}], "dated the run date"),
    ],
)
async def test_without_a_consensus_there_is_no_claim_and_the_reason_is_logged(
    session_factory, caplog, surprises, reason
) -> None:
    caplog.set_level(logging.INFO, logger="app.agents.runner")
    harness = _Harness(session_factory, _fmp(surprises=surprises))
    for agent_cls in (EarningsAgent, GrowthAgent):
        await harness.run(agent_cls)
    assert await harness.claims() == []
    reasons = [r.reason for r in caplog.records if r.msg == "No claim recorded"]
    assert len(reasons) == 2 and all(reason in found for found in reasons)


@pytest.mark.unit
async def test_yahoo_rows_give_an_eps_claim_and_no_revenue_claim(session_factory) -> None:
    rows = _earnings_rows(source="yahoo")
    for row in rows:
        del row["revenueActual"], row["revenueEstimated"]
    harness = _Harness(session_factory, _fmp(surprises=rows))
    for agent_cls in (EarningsAgent, GrowthAgent):
        await harness.run(agent_cls)
    (claim,) = await harness.claims()
    assert (claim.claim_type, claim.baseline_source) == ("eps_vs_consensus", "yahoo")


@pytest.mark.unit
async def test_ratios_only_yahoo_info_has_give_no_risk_claim(session_factory) -> None:
    harness = _Harness(session_factory, _fmp(ratios=[]))
    outcome = await harness.run(RiskAgent)
    assert outcome.result.debt_to_equity == pytest.approx(1.5)  # the result has info's figure
    assert await harness.claims() == []


@pytest.mark.unit
@pytest.mark.parametrize(
    ("ratios", "recorded"),
    [
        ({"debtToEquityRatio": 3.0, "currentRatio": 0.9}, {"debt_to_equity"}),
        ({"debtToEquityRatio": 3.1, "currentRatio": 1.2}, {"current_ratio"}),
        ({"debtToEquityRatio": -2.0, "currentRatio": None}, set()),  # negative equity
    ],
)
async def test_a_risk_claim_only_holds_the_healthy_side(session_factory, ratios, recorded) -> None:
    harness = _Harness(session_factory, _fmp(ratios=[{"date": "2025-09-30", **ratios}]))
    await harness.run(RiskAgent)
    assert {c.claim_type for c in await harness.claims()} == recorded


@pytest.mark.unit
async def test_a_lender_gets_no_growth_claim_from_a_cash_flow_model(session_factory) -> None:
    harness = _Harness(session_factory)
    bank = FakeYFinance(info={**INFO, "sector": "Financial Services", "industry": "Banks"})
    await harness.run(ValuationAgent, yfinance=bank)
    assert await harness.claims() == []


@pytest.mark.unit
async def test_without_two_years_of_revenue_there_is_no_growth_claim(session_factory) -> None:
    harness = _Harness(session_factory, _fmp(income=_fmp().data["income"][:1]))
    await harness.run(ValuationAgent)
    assert await harness.claims() == []


@pytest.mark.unit
async def test_statements_over_a_year_old_give_no_claim(session_factory) -> None:
    harness = _Harness(session_factory)
    await harness.run(MoatAgent, ANNUAL_DUE)  # that report was due today
    assert await harness.claims() == []


# FakeFmp's next fiscal year ends 2026-09-30; a result dated after that is that year's
_ANNOUNCED = {"date": "2026-10-20", "epsActual": 6.1, "epsEstimated": 6.0}


@pytest.mark.unit
@pytest.mark.parametrize("agent_cls", [ValuationAgent, RiskAgent, MoatAgent])
async def test_a_year_already_announced_gets_no_annual_claim(
    session_factory, caplog, agent_cls
) -> None:
    caplog.set_level(logging.INFO, logger="app.agents.runner")
    # The annual statements still end 2025-09-30: they lag the announcement
    harness = _Harness(session_factory, _fmp(surprises=[*_earnings_rows(), _ANNOUNCED]))

    await harness.run(agent_cls)

    assert await harness.claims() == []
    reasons = [r.reason for r in caplog.records if r.msg == "No claim recorded"]
    assert reasons and all("already announced" in reason for reason in reasons)


@pytest.mark.unit
async def test_a_year_that_ended_but_is_not_reported_still_gets_its_claims(
    session_factory,
) -> None:
    # On RUN_DATE the year to 2026-09-30 is over; the newest result is July's quarter
    harness = _Harness(session_factory)
    assert date(2026, 9, 30) < RUN_DATE

    for agent_cls in (ValuationAgent, RiskAgent, MoatAgent):
        await harness.run(agent_cls)

    assert {c.claim_type for c in await harness.claims()} == {
        "revenue_growth",
        "debt_to_equity",
        "current_ratio",
        "gross_margin",
    }


@pytest.mark.unit
async def test_earnings_rows_are_read_only_when_a_claim_needs_them(session_factory) -> None:
    harness = _Harness(session_factory)
    bank = FakeYFinance(info={**INFO, "sector": "Financial Services", "industry": "Banks"})
    await harness.run(MoatAgent, llm=_llm("neutral"))
    await harness.run(ValuationAgent, yfinance=bank)
    assert harness.consensus_reads == 0  # neither had a claim to check

    await harness.run(RiskAgent)
    assert harness.consensus_reads == 1  # once for its two annual claims


@pytest.mark.unit
async def test_a_dcf_without_cash_flow_gives_no_growth_claim(session_factory) -> None:
    # No positive cash flow: the intrinsic value is EV/EBITDA alone, so no growth was assumed
    info = {**INFO, "netIncomeToCommon": -1e9, "freeCashflow": -1e10}
    harness = _Harness(session_factory, _fmp(cash_flow=[]))

    outcome = await harness.run(ValuationAgent, yfinance=FakeYFinance(info=info))

    assert outcome.result.dcf["base"] == 0 and outcome.result.avg_intrinsic_value > 0
    assert outcome.result.margin_of_safety <= 1  # the model otherwise "fits"
    assert await harness.claims() == []


@pytest.mark.unit
async def test_a_gross_margin_of_zero_is_not_reported_and_claims_nothing(session_factory) -> None:
    ratios = [{**row, "grossProfitMargin": 0.0} for row in _fmp().data["ratios"]]
    harness = _Harness(session_factory, _fmp(ratios=ratios))

    outcome = await harness.run(MoatAgent)

    assert outcome.result.avg_gross_margin == 0  # the agent's own result is unchanged
    assert await harness.claims() == []


@pytest.mark.unit
async def test_without_an_earnings_rows_reader_nothing_is_recorded(
    session_factory,
) -> None:
    harness = _Harness(session_factory, reader=False)
    await harness.run(EarningsAgent)
    await harness.run(MoatAgent)
    # The quarterly claim needs a consensus, the annual one the rows that show it is still ahead
    assert await harness.claims() == []


@pytest.mark.unit
@pytest.mark.parametrize(
    ("broken", "agent_cls"),
    [("writer", EarningsAgent), ("reader", EarningsAgent), ("reader", MoatAgent)],
)
async def test_a_claim_failure_leaves_the_result_and_the_outcome(
    session_factory, caplog, monkeypatch, broken, agent_cls
) -> None:
    counted: list[dict] = []
    monkeypatch.setattr(
        "app.observability.metrics.claim_write_failures.add",
        lambda amount, attributes: counted.append(attributes),
    )

    async def boom(*args, **kwargs):
        raise RuntimeError("claims are down")

    harness = _Harness(session_factory)
    if broken == "writer":
        monkeypatch.setattr(ClaimRepository, "add", boom)
    else:  # only the consensus read fails; the agent's own fetch works
        harness.runner = AgentRunner(session_factory, NullKnowledgeStore(), earnings_rows=boom)
    caplog.handler.addFilter(ContextFilter())

    outcome = await harness.run(agent_cls)

    assert outcome.status == "completed" and outcome.error is None
    async with session_factory() as session:
        stored = (await session.execute(select(AgentResult))).scalar_one()
    assert stored.result_json == outcome.result.model_dump(mode="json")
    assert await harness.claims() == []
    (record,) = [r for r in caplog.records if r.msg == "Could not record claims"]
    assert (record.symbol, record.run_id) == ("AAPL", outcome.run_id)
    assert counted == [{"agent": agent_cls.name}]


@pytest.mark.unit
@pytest.mark.parametrize("agent_cls", [ValuationAgent, RiskAgent, MoatAgent])
async def test_without_earnings_rows_there_is_no_annual_claim(
    session_factory, caplog, agent_cls
) -> None:
    caplog.set_level(logging.INFO, logger="app.agents.runner")
    harness = _Harness(session_factory, _fmp(surprises=[]))  # what a failed Yahoo read returns

    await harness.run(agent_cls)

    assert await harness.claims() == []
    reasons = [r.reason for r in caplog.records if r.msg == "No claim recorded"]
    assert reasons and all("no earnings rows" in reason for reason in reasons)


@pytest.mark.unit
@pytest.mark.parametrize("latest", [0.0, -0.1])
async def test_a_latest_gross_margin_of_zero_or_less_claims_nothing(
    session_factory, latest
) -> None:
    ratios = [dict(row) for row in _fmp().data["ratios"]]
    ratios[0]["grossProfitMargin"] = latest  # the five-year average stays positive
    harness = _Harness(session_factory, _fmp(ratios=ratios))

    outcome = await harness.run(MoatAgent)

    assert outcome.result.avg_gross_margin > 0
    assert await harness.claims() == []


@pytest.mark.unit
async def test_without_a_market_cap_there_is_no_growth_claim(session_factory, caplog) -> None:
    caplog.set_level(logging.INFO, logger="app.agents.runner")
    dropped = {"marketCap", "sharesOutstanding"}
    info = {k: v for k, v in INFO.items() if k not in dropped}
    profile = {k: v for k, v in _fmp().data["profile"].items() if k not in dropped}
    harness = _Harness(session_factory, _fmp(profile=profile))

    outcome = await harness.run(ValuationAgent, yfinance=FakeYFinance(info=info))

    assert outcome.result.margin_of_safety is None and outcome.result.dcf["base"] > 0
    assert await harness.claims() == []
    (record,) = [r for r in caplog.records if r.msg == "No claim recorded"]
    assert "no market cap" in record.reason


@pytest.mark.unit
async def test_a_latest_revenue_of_zero_gives_no_growth_claim(session_factory) -> None:
    # A 0 beside a real earlier year is a hole in the data, not a fall of 100%
    latest, *earlier = _fmp().data["income"]
    harness = _Harness(session_factory, _fmp(income=[{**latest, "revenue": 0}, *earlier]))

    await harness.run(ValuationAgent)

    assert "revenue_growth" not in {c.claim_type for c in await harness.claims()}
