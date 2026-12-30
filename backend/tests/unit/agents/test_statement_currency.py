"""The stored valuation and fundamentals of an invented filer that reports in euros (T-72)."""

import logging
from datetime import date

import pandas as pd
import pytest
from sqlalchemy import select

from app.agents.catalog import load_agents
from app.agents.runner import AgentRunner
from app.agents.valuation import ValuationResult
from app.knowledge.store import NullKnowledgeStore
from app.models.claim import Claim
from app.providers.yahoo_statements import cash_flow_rows, income_rows
from tests.factories import INFO, FakeFmp, FakeLLM, FakeYFinance, make_context

DAY = date(2026, 8, 3)
SYMBOL = "EURX"  # invented
INFO_EUR = {**INFO, "currency": "USD", "financialCurrency": "EUR"}


def _fmp(currency: str | None) -> FakeFmp:
    fmp = FakeFmp()
    if currency:
        for name in ("income", "cash_flow"):
            fmp.data[name] = [{**row, "reportedCurrency": currency} for row in fmp.data[name]]
    return fmp


def _yahoo_fmp() -> FakeFmp:
    """FMP's plan doesn't cover the symbol: statements come from Yahoo, without a currency."""
    years = pd.to_datetime(["2025-12-31", "2024-12-31"])
    fmp = FakeFmp(profile={})
    fmp.data["income"] = income_rows(
        pd.DataFrame([[4.0e11, 3.7e11]], index=["Total Revenue"], columns=years)
    )
    fmp.data["cash_flow"] = cash_flow_rows(
        pd.DataFrame([[1.0e11, 9.0e10]], index=["Free Cash Flow"], columns=years)
    )
    return fmp


async def _run(
    session_factory,
    info: dict,
    fmp: FakeFmp,
    llm: FakeLLM,
    name: str = "valuation",
    symbol: str = SYMBOL,
):
    context = make_context(yfinance=FakeYFinance(info=info), fmp=fmp, llm=llm)
    agent = load_agents().get(name).agent_cls(context)
    outcome = await AgentRunner(session_factory, NullKnowledgeStore()).run(agent, symbol, DAY)
    return outcome.result


async def _claims(session_factory) -> list[Claim]:
    async with session_factory() as session:
        return list((await session.scalars(select(Claim))).all())


@pytest.mark.unit
async def test_a_euro_filer_stores_no_value(session_factory) -> None:
    llm = FakeLLM()  # would answer bullish if asked

    result = await _run(session_factory, INFO_EUR, _fmp("EUR"), llm)

    reasoning = (
        "The statements are in EUR and the market cap is in USD, "
        "so no value is calculated and no signal."
    )
    stored = result.model_dump(mode="json")
    growth, rate = stored.pop("growth_rate"), stored.pop("discount_rate")
    assert growth == pytest.approx(0.08) and rate == pytest.approx(0.1025)
    assert stored == {
        "signal": "neutral",
        "confidence": 0.0,
        "reasoning": reasoning,
        "summary": f"Valuation: neutral (0%) MoS=N/A — {reasoning}",
        "data_gaps": [],
        "contract_violations": [],
        "needs_review": [],
        "compliance": stored["compliance"],
        "reused_from": None,
        "dcf": {"bear": 0.0, "base": 0.0, "bull": 0.0},
        "earnings_power_value": None,
        "ev_ebitda_value": None,
        "avg_intrinsic_value": 0.0,
        "margin_of_safety": None,
        "market_cap": 2.0e12,
        "growth_source": "revenue, 4-year history",
        "implied_growth": None,
        "cash_flow_dcf_fits": True,
        "evidence": {
            "cash_flow": 9.0e10,
            "cash_flow_source": "owner earnings",
            "rule_signal": "neutral",
            "rule_confidence": 0.0,
            "statement_currency": "EUR",
            "market_currency": "USD",
            "currencies_differ": True,
        },
    }
    assert llm.calls == []
    assert await _claims(session_factory) == []


@pytest.mark.unit
async def test_statement_sources_that_disagree_keep_no_cash_flow(session_factory) -> None:
    llm = FakeLLM()

    result = await _run(session_factory, INFO_EUR, _fmp("USD"), llm)

    assert isinstance(result, ValuationResult)
    evidence = result.evidence
    assert (evidence.cash_flow, evidence.statement_currency) == (None, None)
    assert (evidence.market_currency, evidence.currencies_differ) == ("USD", True)
    assert evidence.cash_flow_source == "owner earnings"
    assert result.dcf == {"bear": 0.0, "base": 0.0, "bull": 0.0}
    assert (result.avg_intrinsic_value, result.margin_of_safety) == (0.0, None)
    assert (result.ev_ebitda_value, result.earnings_power_value) == (None, None)
    assert (result.implied_growth, result.signal, result.confidence) == (None, "neutral", 0.0)
    assert llm.calls == [] and await _claims(session_factory) == []
    assert "different currencies (EUR, USD)" in result.reasoning


@pytest.mark.unit
@pytest.mark.parametrize(("name", "row"), [("cash_flow", 0), ("income", 0), ("income", -1)])
async def test_one_used_row_alone_names_the_currency(session_factory, name, row) -> None:
    fmp = _fmp(None)
    fmp.data[name] = [dict(r) for r in fmp.data[name]]
    fmp.data[name][row]["reportedCurrency"] = "EUR"
    llm = FakeLLM()
    result = await _run(session_factory, {**INFO, "currency": "USD"}, fmp, llm)
    assert (result.evidence.statement_currency, result.avg_intrinsic_value) == ("EUR", 0.0)
    assert llm.calls == []


@pytest.mark.unit
async def test_a_dollar_filer_is_valued_and_prompted_as_before(session_factory) -> None:
    usd = {**INFO, "currency": "USD", "financialCurrency": "USD"}
    with_currency, without = FakeLLM(), FakeLLM()

    result = await _run(session_factory, usd, _fmp("USD"), with_currency)
    before = await _run(session_factory, INFO, FakeFmp(), without, symbol="OLDX")

    prompts = [llm.calls[0]["prompt"].replace("OLDX", SYMBOL) for llm in (with_currency, without)]
    assert prompts[0] == prompts[1]
    currencies = {"statement_currency", "market_currency"}
    assert result.model_dump(exclude={"evidence"}) == before.model_dump(exclude={"evidence"})
    assert result.evidence.model_dump(exclude=currencies) == before.evidence.model_dump(
        exclude=currencies
    )
    assert (result.evidence.statement_currency, result.evidence.market_currency) == ("USD", "USD")


@pytest.mark.unit
async def test_yahoo_statements_take_the_currency_of_info(session_factory, caplog) -> None:
    llm = FakeLLM()
    with caplog.at_level(logging.WARNING, logger="app.agents.valuation"):
        result = await _run(session_factory, INFO_EUR, _yahoo_fmp(), llm)

    assert (result.evidence.statement_currency, result.avg_intrinsic_value) == ("EUR", 0.0)
    assert llm.calls == []
    assert "currency unknown" not in caplog.text


@pytest.mark.unit
async def test_without_any_statement_currency_the_valuation_runs_and_warns(
    session_factory, caplog
) -> None:
    # The known gap: a quote-only info names no financialCurrency, and Yahoo's rows none
    info = {**INFO, "currency": "USD"}
    llm = FakeLLM()
    with caplog.at_level(logging.WARNING, logger="app.agents.valuation"):
        result = await _run(session_factory, info, _yahoo_fmp(), llm)

    assert result.avg_intrinsic_value > 0 and len(llm.calls) == 1
    assert result.evidence.statement_currency is None
    assert (result.evidence.market_currency, result.evidence.currencies_differ) == ("USD", None)
    assert "Valuation: statement currency unknown, not checked" in caplog.text


@pytest.mark.unit
async def test_the_warning_names_the_missing_market_currency(session_factory, caplog) -> None:
    info = {**INFO, "financialCurrency": "USD"}
    with caplog.at_level(logging.WARNING, logger="app.agents.valuation"):
        result = await _run(session_factory, info, FakeFmp(), FakeLLM())

    assert result.evidence.market_currency is None
    assert "Valuation: market currency unknown, not checked" in caplog.text


@pytest.mark.unit
async def test_fundamentals_of_a_euro_filer_leave_out_price_to_book_and_sales(
    session_factory,
) -> None:
    llm = FakeLLM()

    result = await _run(session_factory, INFO_EUR, FakeFmp(), llm, name="fundamentals")

    detail = "P/E=28.0 P/B=N/A P/S=N/A"
    assert result.factors[3].detail == detail
    assert detail in llm.calls[0]["prompt"]
    assert "40.0" not in llm.calls[0]["prompt"]


@pytest.mark.unit
def test_a_result_stored_before_the_currencies_still_loads() -> None:
    old = {
        "signal": "bearish",
        "confidence": 40.0,
        "reasoning": "r",
        "summary": "s",
        "dcf": {"base": 1e12},
        "earnings_power_value": None,
        "ev_ebitda_value": None,
        "avg_intrinsic_value": 1e12,
        "margin_of_safety": -0.5,
        "market_cap": 2e12,
        "growth_rate": 0.1,
        "growth_source": "s",
        "discount_rate": 0.1,
        "implied_growth": None,
        "evidence": {"cash_flow": 1e11, "rule_signal": "bearish"},
    }

    evidence = ValuationResult.model_validate(old).evidence

    assert (evidence.statement_currency, evidence.market_currency) == (None, None)
    assert evidence.currencies_differ is None
