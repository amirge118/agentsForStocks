"""Each matched string, taken from the code that writes it (T-37)."""

from datetime import datetime

import pytest

from app.agents.sentiment import SentimentAgent
from app.domain.explanations.stored_markers import (
    factor_has_data,
    insider_data_missing,
    known_multiples,
    news_missing_reason,
    no_recent_insider_trades,
)
from app.domain.fundamentals import vote
from app.domain.sentiment import score_insider_trades
from tests.factories import FakeLLM, make_context

_NOW = datetime(2026, 12, 24)
_OLD_SALE = {"Transaction": "Sale", "Start Date": "2026-01-05", "Insider": "A Person"}


@pytest.mark.unit
def test_no_trades_received_is_missing_data() -> None:
    detail = score_insider_trades([], _NOW).detail
    assert insider_data_missing(detail)
    assert not no_recent_insider_trades(detail)


@pytest.mark.unit
def test_no_recent_trades_is_a_real_absence() -> None:
    detail = score_insider_trades([_OLD_SALE], _NOW).detail
    assert no_recent_insider_trades(detail)
    assert not insider_data_missing(detail)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("titles", "reason"), [([], "לא נמצאו כותרות"), (["A headline"], "הכותרות לא סווגו")]
)
async def test_news_that_was_not_read(titles: list[str], reason: str) -> None:
    agent = SentimentAgent(make_context(llm=FakeLLM(fail=True)))
    score = await agent._classify_news("AAPL", titles)
    assert news_missing_reason(score.detail) == reason


@pytest.mark.unit
async def test_news_that_was_read_is_a_finding() -> None:
    agent = SentimentAgent(make_context(llm=FakeLLM()))
    score = await agent._classify_news("AAPL", ["A headline"])
    assert news_missing_reason(score.detail) is None


@pytest.mark.unit
def test_a_factor_without_data() -> None:
    assert not any(factor_has_data(vars(f)) for f in vote({}).factors)
    known = vote(
        {"returnOnEquity": 0.2, "revenueGrowth": 0.2, "currentRatio": 2.0, "trailingPE": 9}
    )
    assert all(factor_has_data(vars(f)) for f in known.factors)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("info", "known"),
    [
        ({}, []),
        ({"trailingPE": 9.5, "priceToSalesTrailing12Months": 2.0}, ["P/E", "P/S"]),
        ({"trailingPE": -3.0, "priceToBook": 0.0, "priceToSalesTrailing12Months": 2.0}, ["P/S"]),
    ],
)
def test_the_multiples_that_have_a_value(info: dict, known: list[str]) -> None:
    factor = next(f for f in vote(info).factors if f.name == "valuation")
    assert known_multiples(factor.detail) == known


@pytest.mark.unit
def test_a_stored_multiple_below_zero_is_not_known() -> None:
    assert known_multiples("P/E=-4.0 P/B=1.2 P/S=N/A") == ["P/B"]


@pytest.mark.unit
def test_a_multiple_stored_twice_is_named_once() -> None:
    assert known_multiples("P/S=2.0 P/E=9.0 P/S=2.0 P/E=9.0") == ["P/S", "P/E"]
