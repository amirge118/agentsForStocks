"""A company that reports in another currency than its market cap gets no valuation (T-72)."""

from typing import Any

import pytest

from app.domain.explanations.questions import StoredResult, company_questions
from app.domain.fundamentals import vote
from app.domain.valuation import currency_code, read_currencies, summarize
from tests.factories import INFO
from tests.unit.domain.explanation_cases import RUN, TODAY

EUR = {"reportedCurrency": "EUR"}
USD = {"reportedCurrency": "USD"}

CASES = [
    # info, rows, profile → the statement's currency, the market's, whether they differ
    ({"currency": "USD", "financialCurrency": "USD"}, [], None, "USD", "USD", False),
    ({"currency": "USD", "financialCurrency": "EUR"}, [], None, "EUR", "USD", True),
    ({"currency": "USD"}, [EUR, EUR], None, "EUR", "USD", True),  # FMP's rows alone
    ({"currency": "USD"}, [USD, {}], None, "USD", "USD", False),
    ({}, [EUR], {"currency": "USD"}, "EUR", "USD", True),  # the profile's market currency
    ({"currency": "EUR"}, [EUR], {"currency": "USD"}, "EUR", "EUR", False),  # info wins
    ({"currency": "GBp", "financialCurrency": "GBP"}, [], None, "GBP", "GBp", True),
    ({"currency": " USD ", "financialCurrency": "USD "}, [], None, "USD", "USD", False),
    # one side unknown isn't different
    ({"currency": "USD"}, [{}], None, None, "USD", False),
    ({"financialCurrency": "EUR"}, [], None, "EUR", None, False),
    ({}, [], {}, None, None, False),
    # two statement sources that disagree differ, whatever the market's is
    ({"currency": "USD", "financialCurrency": "USD"}, [EUR], None, None, "USD", True),
    ({"currency": "USD"}, [USD, EUR], None, None, "USD", True),
    ({"financialCurrency": "USD"}, [EUR], None, None, None, True),
]


@pytest.mark.unit
@pytest.mark.parametrize(("info", "rows", "profile", "statement", "market", "differ"), CASES)
def test_the_two_currencies_are_compared(
    info: dict,
    rows: list[dict],
    profile: dict | None,
    statement: str | None,
    market: str | None,
    differ: bool,
) -> None:
    found = read_currencies(info, rows, profile)
    assert (found.statement, found.market, found.differ) == (statement, market, differ)


@pytest.mark.unit
@pytest.mark.parametrize("value", [None, "", "  ", 840, True, ["USD"], "US dollars", "<b>"])
def test_what_isnt_a_currency_code_is_unknown(value: Any) -> None:
    assert currency_code(value) is None
    assert read_currencies({"currency": "USD", "financialCurrency": value}).differ is False


@pytest.mark.unit
def test_no_value_is_computed_from_two_currencies() -> None:
    info = {**INFO, "currency": "USD"}
    usual = summarize({**info, "financialCurrency": "USD"}, [4e11, 3.7e11])
    other = summarize({**info, "financialCurrency": "EUR"}, [4e11, 3.7e11])

    assert usual.avg_intrinsic_value > 0 and usual.margin_of_safety is not None
    assert usual == summarize(INFO, [4e11, 3.7e11])  # a dollar filer: as before
    assert other.dcf == {"bear": 0.0, "base": 0.0, "bull": 0.0}
    assert other.avg_intrinsic_value == 0.0
    assert (other.ev_ebitda_value, other.earnings_power_value) == (None, None)
    assert (other.margin_of_safety, other.implied_growth) == (None, None)
    assert (other.signal, other.confidence) == ("neutral", 0.0)
    kept = ("market_cap", "growth", "discount_rate", "cash_flow", "cash_flow_source")
    assert [getattr(other, k) for k in kept] == [getattr(usual, k) for k in kept]


@pytest.mark.unit
def test_price_to_book_and_sales_count_as_missing_for_another_currency() -> None:
    info = {**INFO, "currency": "USD", "financialCurrency": "EUR"}

    valuation = vote(info).factors[3]

    assert valuation.detail == "P/E=28.0 P/B=N/A P/S=N/A"
    assert valuation.signal == "neutral"  # P/E alone is expensive: 1 of 1 known
    assert vote({**info, "financialCurrency": "USD"}) == vote(INFO)
    assert "P/B=40.0 P/S=7.0" in vote(INFO).factors[3].detail
    # The other factors compare statement figures with each other
    assert vote(info).factors[:3] == vote(INFO).factors[:3]


@pytest.mark.unit
def test_negative_equity_still_drops_roe_for_another_currency() -> None:
    info = {"currency": "USD", "financialCurrency": "EUR", "priceToBook": -4.0}

    factors = vote({**info, "returnOnEquity": 0.9, "debtToEquity": 10.0}).factors

    assert "ROE=N/A" in factors[0].detail and "D/E=N/A" in factors[2].detail


@pytest.mark.unit
def test_the_price_question_says_the_reports_are_in_another_currency() -> None:
    result = {
        "avg_intrinsic_value": 0.0,
        "margin_of_safety": None,
        "market_cap": 2.0e12,
        "evidence": {"currencies_differ": True},
    }

    price = dict(company_questions("AAPL", {"valuation": StoredResult(RUN, result)}, TODAY))
    said = [s for s in price["price"] if s.agent == "valuation"]

    assert [(s.id, s.tone, s.figures) for s in said] == [("price.model_unfit", "no_data", ())]
    assert "במטבע אחר משווי השוק" in said[0].text
    assert "זול" not in said[0].text and "נמוך" not in said[0].text


@pytest.mark.unit
@pytest.mark.parametrize("evidence", [None, "text", {}, {"currencies_differ": False}])
def test_a_result_without_the_mark_reads_as_before(evidence: Any) -> None:
    result = {"avg_intrinsic_value": 0.0, "evidence": evidence}

    price = dict(company_questions("AAPL", {"valuation": StoredResult(RUN, result)}, TODAY))

    assert price["price"][0].id == "price.margin"
