from datetime import date

import pytest

from app.agents.formatting import signed_pct
from app.agents.registry import registry
from app.agents.runner import AgentRunner
from app.agents.valuation import ValuationResult
from app.knowledge.store import NullKnowledgeStore
from tests.factories import INFO, FakeFmp, FakeLLM, FakeYFinance, make_context

DAY = date(2026, 8, 3)


def _without_a_market_cap() -> tuple[FakeYFinance, FakeFmp]:
    dropped = {"marketCap", "sharesOutstanding"}
    info = {k: v for k, v in INFO.items() if k not in dropped}
    fmp = FakeFmp()
    fmp.data["profile"] = {k: v for k, v in fmp.data["profile"].items() if k not in dropped}
    return FakeYFinance(info=info), fmp


def _stored(market_cap: float, margin: float | None) -> dict:
    return {
        "signal": "neutral",
        "confidence": 0.0,
        "reasoning": "r",
        "summary": "s",
        "dcf": {},
        "earnings_power_value": None,
        "ev_ebitda_value": None,
        "avg_intrinsic_value": 1e9,
        "margin_of_safety": margin,
        "market_cap": market_cap,
        "growth_rate": 0.1,
        "growth_source": "s",
        "discount_rate": 0.1,
        "implied_growth": None,
    }


@pytest.mark.unit
async def test_no_market_cap_gives_a_null_margin_and_no_signal(session_factory) -> None:
    yfinance, fmp = _without_a_market_cap()
    llm = FakeLLM()  # would answer with a signal if asked
    agent = registry.get("valuation").agent_cls(make_context(yfinance=yfinance, fmp=fmp, llm=llm))

    outcome = await AgentRunner(session_factory, NullKnowledgeStore()).run(agent, "AAPL", DAY)

    result = outcome.result
    assert isinstance(result, ValuationResult)
    assert result.avg_intrinsic_value > 0
    assert result.margin_of_safety is None
    assert (result.signal, result.confidence) == ("neutral", 0.0)
    assert "MoS=N/A" in result.summary
    assert llm.calls == []


@pytest.mark.unit
@pytest.mark.parametrize(
    ("market_cap", "margin", "read"), [(0.0, 0.0, None), (0.0, None, None), (1e9, 0.0, 0.0)]
)
def test_a_stored_zero_margin_without_a_market_cap_reads_as_unknown(
    market_cap: float, margin: float | None, read: float | None
) -> None:
    assert ValuationResult.model_validate(_stored(market_cap, margin)).margin_of_safety == read


@pytest.mark.unit
@pytest.mark.parametrize(("value", "text"), [(None, "N/A"), (0.0, "+0.0%"), (-0.25, "-25.0%")])
def test_signed_pct(value: float | None, text: str) -> None:
    assert signed_pct(value) == text


@pytest.mark.unit
@pytest.mark.parametrize("signal", ["neutral", "bullish"])
def test_a_directional_signal_without_a_margin_breaks_the_contract(signal: str) -> None:
    result = ValuationResult.model_validate({**_stored(0.0, None), "signal": signal})
    found = [check(None, result) for check in registry.get("valuation").agent_cls.invariants]
    expected = None if signal == "neutral" else "bullish with no margin of safety"
    assert found == [expected, None]
