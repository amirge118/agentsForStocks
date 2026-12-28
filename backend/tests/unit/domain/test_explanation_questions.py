"""Every limit of the wording from both sides, and every missing figure (T-37)."""

from datetime import date
from typing import Any

import pytest

from app.agents.valuation import IMPLAUSIBLE_MARGIN_OF_SAFETY
from app.domain.explanations.questions import (
    UNFIT_MARGIN_ABOVE,
    StoredResult,
    company_questions,
)
from app.domain.explanations.sentence import Sentence
from app.domain.fundamentals import vote
from app.domain.valuation import MAX_GROWTH, growth_estimate
from tests.unit.domain.explanation_cases import RUN, TODAY


def _say(agent: str, result: dict[str, Any], sentence_id: str) -> Sentence:
    found = {
        s.id: s
        for _, sentences in company_questions("AAPL", {agent: StoredResult(RUN, result)}, TODAY)
        for s in sentences
    }
    return found[sentence_id]


def _valuation(**changes: Any) -> dict[str, Any]:
    return {
        "avg_intrinsic_value": 100.0,
        "margin_of_safety": 0.0,
        "market_cap": 100.0,
        "implied_growth": 0.05,
        "growth_rate": 0.08,
        "growth_source": "revenue, 4-year history",
        **changes,
    }


def _earnings(rate: float, quarters: int = 8) -> dict[str, Any]:
    return {"beat_rate": rate, "quarters_analyzed": quarters}


def _growth(rate: float) -> dict[str, Any]:
    return {"evidence": {"revenue_growth": [{"year": "2026", "growth": rate}]}}


def _technicals(composite: float) -> dict[str, Any]:
    return {"composite": composite, "strategies": {"trend": composite}}


LIMITS = [
    # agent, stored result, sentence id, tone, a word the text must hold
    ("moat", {"avg_gross_margin": 0.40}, "business.gross_margin", "good", "גבוהה"),
    ("moat", {"avg_gross_margin": 0.3994}, "business.gross_margin", "neutral", "בינונית"),
    ("moat", {"avg_gross_margin": 0.20}, "business.gross_margin", "neutral", "בינונית"),
    ("moat", {"avg_gross_margin": 0.1994}, "business.gross_margin", "bad", "נמוכה"),
    ("moat", {"avg_gross_margin": -0.05}, "business.gross_margin", "bad", "נמוכה"),
    ("financial_history", {"fcf_cagr": 0.001}, "business.cash_flow", "good", "גדל"),
    ("financial_history", {"fcf_cagr": -0.001}, "business.cash_flow", "bad", "קטן"),
    ("growth", _growth(0.15), "growth.latest_revenue", "good", "מהיר"),
    ("growth", _growth(0.1494), "growth.latest_revenue", "good", "בינוני"),
    ("growth", _growth(0.05), "growth.latest_revenue", "good", "בינוני"),
    ("growth", _growth(0.0494), "growth.latest_revenue", "neutral", "לאט"),
    ("growth", _growth(0.001), "growth.latest_revenue", "neutral", "לאט"),
    ("growth", _growth(-0.001), "growth.latest_revenue", "bad", "ירדו"),
    ("financial_history", {"revenue_cagr": 0.15}, "growth.revenue_trend", "good", "מהיר"),
    ("earnings", _earnings(0.75), "growth.beats", "good", "לרוב"),
    ("earnings", _earnings(0.625), "growth.beats", "neutral", "לפעמים"),
    ("earnings", _earnings(0.375), "growth.beats", "neutral", "לפעמים"),
    ("earnings", _earnings(0.25), "growth.beats", "bad", "רחוקות"),
    ("earnings", _earnings(1.0, 4), "growth.beats", "good", "לרוב"),
    ("earnings", _earnings(1.0, 3), "growth.beats", "no_data", "פחות מדי"),
    ("valuation", _valuation(margin_of_safety=0.201), "price.margin", "good", "נמוך"),
    ("valuation", _valuation(margin_of_safety=0.20), "price.margin", "neutral", "קרוב"),
    ("valuation", _valuation(margin_of_safety=-0.20), "price.margin", "neutral", "קרוב"),
    ("valuation", _valuation(margin_of_safety=-0.201), "price.margin", "bad", "גבוה"),
    ("valuation", _valuation(margin_of_safety=1.0), "price.margin", "good", "נמוך"),
    ("valuation", _valuation(margin_of_safety=1.01), "price.model_unfit", "no_data", "לא מתאים"),
    ("valuation", _valuation(implied_growth=0.081), "price.implied_growth", "bad", "זה יותר"),
    ("valuation", _valuation(implied_growth=0.079), "price.implied_growth", "good", "זה פחות"),
    ("risk", {"debt_to_equity": 3.01}, "risk.debt", "bad", "כבד"),
    ("risk", {"debt_to_equity": 3.0}, "risk.debt", "neutral", "מתון"),
    ("risk", {"debt_to_equity": 1.0}, "risk.debt", "neutral", "מתון"),
    ("risk", {"debt_to_equity": 0.99}, "risk.debt", "good", "נמוך"),
    ("risk", {"debt_to_equity": 0.0}, "risk.debt", "good", "נמוך"),
    ("risk", {"debt_to_equity": -2.0}, "risk.debt", "bad", "שלילי"),
    ("risk", {"current_ratio": 1.5}, "risk.current_ratio", "good", "היטב"),
    ("risk", {"current_ratio": 1.49}, "risk.current_ratio", "neutral", "בלי מרווח גדול"),
    ("risk", {"current_ratio": 1.0}, "risk.current_ratio", "neutral", "בלי מרווח גדול"),
    ("risk", {"current_ratio": 0.99}, "risk.current_ratio", "bad", "לא מספיקים"),
    ("risk", {"beta": 1.31}, "risk.beta", "bad", "יותר מהשוק"),
    ("risk", {"beta": 1.3}, "risk.beta", "neutral", "כמו השוק"),
    ("risk", {"beta": 0.8}, "risk.beta", "neutral", "כמו השוק"),
    ("risk", {"beta": 0.79}, "risk.beta", "good", "פחות מהשוק"),
    ("technicals", _technicals(0.2), "now.trend", "good", "כלפי מעלה"),
    ("technicals", _technicals(0.19), "now.trend", "neutral", "לאף כיוון"),
    ("technicals", _technicals(-0.19), "now.trend", "neutral", "לאף כיוון"),
    ("technicals", _technicals(-0.2), "now.trend", "bad", "כלפי מטה"),
    (
        "market_scanner",
        {"metrics": {"price_vs_sma20_pct": 0.1}},
        "now.price_vs_average",
        "neutral",
        "מעל",
    ),
    (
        "market_scanner",
        {"metrics": {"price_vs_sma20_pct": -0.1}},
        "now.price_vs_average",
        "neutral",
        "מתחת",
    ),
    (
        "market_scanner",
        {"metrics": {"price_vs_sma20_pct": 0.04}},
        "now.price_vs_average",
        "neutral",
        "כמעט שווה",
    ),
    ("institutional", {"direction": "accumulating"}, "now.institutions", "good", "הגדילו"),
    ("institutional", {"direction": "distributing"}, "now.institutions", "bad", "הקטינו"),
    ("institutional", {"direction": "flat"}, "now.institutions", "neutral", "כמעט לא"),
    ("sentiment", {"insider": {"signal": "bullish"}}, "now.insiders", "good", "קניות"),
    ("sentiment", {"insider": {"signal": "bearish"}}, "now.insiders", "bad", "מכירות"),
    ("sentiment", {"insider": {"signal": "neutral"}}, "now.insiders", "neutral", "אין נטייה"),
    ("sentiment", {"news": {"signal": "bullish"}}, "now.news", "good", "חיובי"),
    ("sentiment", {"news": {"signal": "bearish"}}, "now.news", "bad", "שלילי"),
    ("earnings", {"next_earnings": TODAY.isoformat()}, "now.next_report", "neutral", "צפוי"),
]


@pytest.mark.unit
@pytest.mark.parametrize(("agent", "result", "sentence_id", "tone", "word"), LIMITS)
def test_wording_at_each_limit(
    agent: str, result: dict, sentence_id: str, tone: str, word: str
) -> None:
    found = _say(agent, result, sentence_id)
    assert found.tone == tone, found.text
    assert word in found.text
    assert (found.agent, found.data_date) == (agent, RUN)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("variance", "tone", "word"),
    [
        (0.02**2, "good", "יציב משנה"),
        (0.0206**2, "neutral", "מתונה"),
        (0.05**2, "neutral", "מתונה"),
        (0.0506**2, "bad", "לא יציב"),
    ],
)
def test_margin_swing_limits(variance: float, tone: str, word: str) -> None:
    result = {"avg_gross_margin": 0.5, "gross_margin_variance": variance}
    found = _say("moat", result, "business.margin_swing")
    assert (found.tone, word in found.text) == (tone, True), found.text


@pytest.mark.unit
@pytest.mark.parametrize(
    ("positive", "tone"), [(4, "good"), (3, "good"), (2, "neutral"), (1, "bad"), (0, "bad")]
)
def test_factor_count(positive: int, tone: str) -> None:
    factors = [
        {"signal": "bullish" if i < positive else "bearish", "detail": "x"} for i in range(4)
    ]
    found = _say("fundamentals", {"factors": factors}, "business.factors")
    assert found.tone == tone
    assert [f.display for f in found.figures] == [str(positive), "4"]


MISSING = [
    # agent, stored result, sentence id
    ("broad_analysis", {}, "company.profile"),
    ("moat", {"avg_gross_margin": 0.0}, "business.gross_margin"),
    ("moat", {"avg_gross_margin": None}, "business.gross_margin"),
    ("moat", {"avg_gross_margin": 0.4, "gross_margin_variance": 0.0}, "business.margin_swing"),
    ("moat", {"avg_gross_margin": 0.4}, "business.margin_swing"),
    ("financial_history", {"fcf_cagr": None}, "business.cash_flow"),
    ("fundamentals", {"factors": [{"detail": "x (no data)"}] * 4}, "business.factors"),
    ("growth", {"evidence": None}, "growth.latest_revenue"),
    ("growth", {"evidence": {"revenue_growth": []}}, "growth.latest_revenue"),
    ("financial_history", {}, "growth.revenue_trend"),
    ("earnings", _earnings(0.0, 0), "growth.beats"),
    ("earnings", {"quarters_analyzed": 8}, "growth.beats"),
    ("valuation", _valuation(avg_intrinsic_value=0.0), "price.margin"),
    ("valuation", _valuation(avg_intrinsic_value=None), "price.margin"),
    ("valuation", _valuation(margin_of_safety=None), "price.margin"),
    ("valuation", _valuation(market_cap=0.0), "price.margin"),
    ("valuation", _valuation(implied_growth=None), "price.implied_growth"),
    ("valuation", _valuation(growth_rate=None), "price.implied_growth"),
    ("risk", {"debt_to_equity": None}, "risk.debt"),
    ("risk", {}, "risk.current_ratio"),
    ("risk", {"beta": float("nan")}, "risk.beta"),
    ("technicals", {"composite": 0.0, "strategies": {}}, "now.trend"),
    (
        "sentiment",
        {"insider": {"signal": "neutral", "detail": "No insider trade data"}},
        "now.insiders",
    ),
    ("sentiment", {}, "now.insiders"),
    ("sentiment", {"news": {"signal": "neutral", "detail": "No news available"}}, "now.news"),
    ("sentiment", {}, "now.news"),
    ("market_scanner", {"metrics": {"price_vs_sma20_pct": None}}, "now.price_vs_average"),
    ("institutional", {"direction": "unknown"}, "now.institutions"),
    ("earnings", {"next_earnings": "Unknown"}, "now.next_report"),
    ("fundamentals", {"factors": []}, "price.multiples"),
    (
        "fundamentals",
        {"factors": [{"name": "valuation", "signal": "neutral", "detail": "P/E=N/A (no data)"}]},
        "price.multiples",
    ),
    ("earnings", {"next_earnings": "2026-12-26"}, "now.next_report"),
    ("risk", {"current_ratio": 0.0}, "risk.current_ratio"),
    ("risk", {"beta": 0.0}, "risk.beta"),
]


@pytest.mark.unit
@pytest.mark.parametrize(("agent", "result", "sentence_id"), MISSING)
def test_a_missing_figure_is_no_data_and_never_zero(
    agent: str, result: dict, sentence_id: str
) -> None:
    found = _say(agent, result, sentence_id)
    assert found.tone == "no_data"
    assert found.text.startswith("אין נתון")
    assert found.figures == ()
    assert "0" not in found.text.replace("20", "")


@pytest.mark.unit
def test_the_reason_names_the_empty_inputs_the_run_recorded() -> None:
    result = {"data_gaps": ["ratios", "balance"]}
    assert _say("risk", result, "risk.debt").text.endswith("כי חסרים: היחסים הפיננסיים.")
    # a gap that this figure doesn't depend on isn't offered as its reason
    assert _say("risk", result, "risk.beta").text.endswith("מול השוק.")


@pytest.mark.unit
def test_an_agent_that_has_not_run_says_so_once_per_question() -> None:
    questions = dict(company_questions("AAPL", {}, TODAY))
    assert [s.id for s in questions["risk"]] == ["risk.risk_not_run"]
    assert [s.id for s in questions["now"]] == [
        "now.technicals_not_run",
        "now.sentiment_not_run",
        "now.market_scanner_not_run",
        "now.institutional_not_run",
        "now.earnings_not_run",
    ]
    assert questions["change_mind"] == []
    assert questions["risk"][0].data_date is None


@pytest.mark.unit
def test_a_weak_fit_takes_the_colour_off_the_price() -> None:
    result = _valuation(margin_of_safety=0.5, cash_flow_dcf_fits=False)
    assert _say("valuation", result, "price.margin").tone == "neutral"
    assert _say("valuation", result, "price.implied_growth").tone == "neutral"
    assert "בנקים" in _say("valuation", result, "price.weak_fit").text


@pytest.mark.unit
def test_an_unfit_model_leaves_only_its_own_sentence() -> None:
    result = StoredResult(RUN, _valuation(margin_of_safety=31.53, cash_flow_dcf_fits=False))
    price = dict(company_questions("AAPL", {"valuation": result}, TODAY))["price"]
    assert [(s.id, s.figures) for s in price if s.agent == "valuation"] == [
        ("price.model_unfit", ())
    ]
    assert UNFIT_MARGIN_ABOVE == IMPLAUSIBLE_MARGIN_OF_SAFETY


@pytest.mark.unit
def test_company_with_parts_missing() -> None:
    only_name = _say(
        "broad_analysis",
        {"company_name": "Apple Inc.", "industry": "Unknown", "sector": "Technology"},
        "company.profile",
    )
    assert only_name.filled() == (
        "החברה Apple Inc. פועלת בסקטור Technology. אין נתון על הענף. אין נתון על שווי השוק."
    )
    cap_only = _say("broad_analysis", {"market_cap_b": 0.5}, "company.profile")
    assert cap_only.filled().startswith("שווי השוק של החברה הוא 500 מיליון דולר.")


@pytest.mark.unit
def test_provider_text_cannot_bring_marks_or_slots() -> None:
    found = _say(
        "broad_analysis",
        {"company_name": "\u200fEvil {sector} <b>", "sector": "Technology"},
        "company.profile",
    )
    assert "\u200f" not in found.filled()
    assert "Evil {sector} [b]" in found.filled()


@pytest.mark.unit
def test_a_reused_result_shows_the_day_it_was_produced() -> None:
    stored = StoredResult(RUN, {"beta": 1.0, "reused_from": "2026-11-30"})
    risk = dict(company_questions("AAPL", {"risk": stored}, TODAY))["risk"]
    assert {s.data_date for s in risk} == {date(2026, 11, 30)}


def _multiples(signal: str) -> dict[str, Any]:
    return {"factors": [{"name": "valuation", "signal": signal, "detail": "P/E=20 P/B=2"}]}


@pytest.mark.unit
@pytest.mark.parametrize(
    ("signal", "tone", "word"),
    [
        ("bullish", "good", "לא נראית יקרה"),
        ("neutral", "neutral", "מעורבת"),
        ("bearish", "bad", "המניה נראית יקרה"),
    ],
)
def test_fundamentals_also_answer_whether_it_is_expensive(
    signal: str, tone: str, word: str
) -> None:
    found = _say("fundamentals", _multiples(signal), "price.multiples")
    assert (found.tone, word in found.text) == (tone, True), found.text


@pytest.mark.unit
def test_the_symbol_is_not_a_company_name_and_unknown_is_never_printed() -> None:
    found = _say(
        "broad_analysis",
        {"company_name": "AAPL", "industry": "Unknown", "sector": "Unknown", "market_cap_b": 2.0},
        "company.profile",
    )
    assert "AAPL" not in found.filled()
    assert "Unknown" not in found.filled()
    assert found.filled().startswith("שווי השוק של החברה הוא 2.0 מיליארד דולר.")


@pytest.mark.unit
@pytest.mark.parametrize("implied", [0.09, None])
def test_the_default_growth_is_not_the_companys_own(implied: float | None) -> None:
    result = _valuation(
        implied_growth=implied, growth_rate=0.04, growth_source="no revenue history: default"
    )
    found = _say("valuation", result, "price.implied_growth")
    assert found.tone == "neutral"
    assert found.filled().startswith("אין היסטוריית הכנסות, ולכן המודל הניח צמיחה של 4.0%.")
    assert "החברה עצמה" not in found.text
    assert ("+9.0%" in found.filled()) is (implied is not None)


@pytest.mark.unit
def test_an_unread_news_neutral_at_50_is_not_a_finding() -> None:
    news = {"signal": "neutral", "confidence": 50.0, "detail": "News classification unavailable"}
    found = _say("sentiment", {"news": news}, "now.news")
    assert (found.tone, found.figures) == ("no_data", ())


@pytest.mark.unit
def test_no_recent_trades_is_said_as_such() -> None:
    insider = {"signal": "neutral", "detail": "No recent insider trades (90d)"}
    found = _say("sentiment", {"insider": insider}, "now.insiders")
    assert found.tone == "neutral"
    assert found.filled() == "לא דווחו קניות או מכירות של מנהלים ב-90 הימים האחרונים."


@pytest.mark.unit
def test_only_factors_with_data_are_counted() -> None:
    factors = [
        {"signal": "bullish", "detail": "x"},
        {"signal": "bullish", "detail": "x (no data)"},
        {"signal": "neutral", "detail": "x (no data)"},
        {"signal": "bearish", "detail": "x"},
    ]
    found = _say("fundamentals", {"factors": factors}, "business.factors")
    assert [(f.key, f.value) for f in found.figures] == [
        ("positive", 1),
        ("total", 2),
        ("unknown", 2),
    ]


# Stored just under a limit, shown on it: the words follow what is shown
AS_SHOWN = [
    ("moat", {"avg_gross_margin": 0.39996}, "business.gross_margin", "40.0%", "גבוהה"),
    ("growth", _growth(0.14996), "growth.latest_revenue", "+15.0%", "מהיר"),
    ("financial_history", {"revenue_cagr": 0.04996}, "growth.revenue_trend", "+5.0%", "בינוני"),
    ("valuation", _valuation(margin_of_safety=0.2004), "price.margin", "+20.0%", "קרוב"),
    ("valuation", _valuation(margin_of_safety=-0.2004), "price.margin", "-20.0%", "קרוב"),
    ("risk", {"debt_to_equity": 0.996}, "risk.debt", "1.00", "מתון"),
    ("risk", {"debt_to_equity": 3.004}, "risk.debt", "3.00", "מתון"),
    ("risk", {"debt_to_equity": -0.001}, "risk.debt", "0.00", "נמוך"),
    ("risk", {"current_ratio": 1.496}, "risk.current_ratio", "1.50", "היטב"),
    ("risk", {"beta": 0.796}, "risk.beta", "0.80", "כמו השוק"),
    ("risk", {"beta": 1.304}, "risk.beta", "1.30", "כמו השוק"),
    ("technicals", _technicals(0.196), "now.trend", "+0.20", "כלפי מעלה"),
]


@pytest.mark.unit
@pytest.mark.parametrize(("agent", "result", "sentence_id", "display", "word"), AS_SHOWN)
def test_the_band_is_decided_on_the_shown_figure(
    agent: str, result: dict, sentence_id: str, display: str, word: str
) -> None:
    found = _say(agent, result, sentence_id)
    assert found.figures[-1].display == display
    assert word in found.text, found.text


@pytest.mark.unit
@pytest.mark.parametrize("value", [0.0, 0.0004, -0.0004])
@pytest.mark.parametrize(
    ("agent", "field", "sentence_id", "words"),
    [
        ("financial_history", "fcf_cagr", "business.cash_flow", "כמעט לא השתנה"),
        ("financial_history", "revenue_cagr", "growth.revenue_trend", "כמעט לא השתנו"),
        ("growth", "latest", "growth.latest_revenue", "כמעט לא השתנו"),
        ("market_scanner", "gap", "now.price_vs_average", "כמעט שווה"),
    ],
)
def test_no_direction_word_beside_a_shown_zero(
    value: float, agent: str, field: str, sentence_id: str, words: str
) -> None:
    stored = {
        "latest": _growth(value),
        "gap": {"metrics": {"price_vs_sma20_pct": value * 100}},
    }.get(field, {field: value})
    found = _say(agent, stored, sentence_id)
    assert (found.tone, words in found.text) == ("neutral", True), found.text
    assert found.figures[-1].display == "0.0%"


@pytest.mark.unit
def test_implied_growth_that_shows_like_the_companys_own() -> None:
    result = _valuation(implied_growth=0.0801, growth_rate=0.08)
    found = _say("valuation", result, "price.implied_growth")
    assert (found.tone, "זה דומה לקצב" in found.text) == ("neutral", True)


@pytest.mark.unit
def test_factors_say_the_total_and_mention_missing_ones_only_when_there_are() -> None:
    factors = [{"signal": "bullish", "detail": "x"}] * 4
    found = _say("fundamentals", {"factors": factors}, "business.factors")
    assert found.filled().endswith("מספר המדדים החיוביים הוא 4 מתוך 4.")


@pytest.mark.unit
@pytest.mark.parametrize("rate", [0.0, MAX_GROWTH])
@pytest.mark.parametrize("implied", [-0.05, 0.4])
def test_a_growth_rate_on_a_bound_is_not_compared(rate: float, implied: float) -> None:
    result = _valuation(growth_rate=rate, implied_growth=implied)
    found = _say("valuation", result, "price.implied_growth")
    assert found.tone == "neutral"
    assert "מגביל את ההנחה" in found.text
    assert "זה יותר" not in found.text and "זה פחות" not in found.text
    assert [f.display for f in found.figures][1:] == ["0.0%", "25.0%"]


@pytest.mark.unit
def test_the_bounds_are_the_valuation_models() -> None:
    shrinking = growth_estimate({}, [80.0, 100.0, 120.0])
    fast = growth_estimate({}, [300.0, 200.0, 100.0])
    assert (shrinking.rate, fast.rate) == (0.0, MAX_GROWTH)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("info", "named"),
    [
        ({"trailingPE": 9.0, "priceToSalesTrailing12Months": 1.0}, "לרווח ולמכירות"),
        ({"trailingPE": 9.0, "priceToBook": 1.0}, "לרווח ולהון"),
        (
            {"trailingPE": 9.0, "priceToBook": 1.0, "priceToSalesTrailing12Months": 1.0},
            "לרווח, להון ולמכירות",
        ),
        ({"trailingPE": 9.0}, None),
        # A loss maker with negative equity: only the sales multiple says anything
        ({"trailingPE": -4.0, "priceToBook": -2.0, "priceToSalesTrailing12Months": 12.0}, None),
        ({}, None),
    ],
)
def test_only_the_known_multiples_are_named(info: dict, named: str | None) -> None:
    stored = {"factors": [vars(f) for f in vote(info).factors]}
    found = _say("fundamentals", stored, "price.multiples")
    if named is None:
        assert (found.tone, found.figures) == ("no_data", ())
        assert "פחות משניים" in found.text
    else:
        assert f"מכפילי המחיר, {named}," in found.text


@pytest.mark.unit
@pytest.mark.parametrize(
    "factors",
    [
        # nothing is negative: not a bad picture
        [{"signal": "neutral", "detail": "x"}] * 4,
        # a negative one, but not every factor has data
        [{"signal": "bearish", "detail": "x"}] * 3 + [{"signal": "neutral", "detail": "(no data)"}],
    ],
)
def test_factors_are_bad_only_with_a_bearish_one_and_all_known(factors: list) -> None:
    assert _say("fundamentals", {"factors": factors}, "business.factors").tone == "neutral"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("ratio", "lender", "tone", "word"),
    [
        (9.0, True, "neutral", "חלק מהעסק"),
        (0.5, True, "neutral", "חלק מהעסק"),
        (-2.0, True, "bad", "שלילי"),
        (9.0, False, "bad", "כבד"),
    ],
)
def test_debt_of_a_lender_is_part_of_the_business(
    ratio: float, lender: bool, tone: str, word: str
) -> None:
    results = {
        "risk": StoredResult(RUN, {"debt_to_equity": ratio}),
        "valuation": StoredResult(RUN, _valuation(cash_flow_dcf_fits=not lender)),
    }
    risk = dict(company_questions("JPM", results, TODAY))["risk"]
    assert risk[0].id == "risk.debt"
    assert (risk[0].tone, word in risk[0].text) == (tone, True), risk[0].text


@pytest.mark.unit
@pytest.mark.parametrize(
    ("agent", "result", "sentence_id"),
    [
        ("risk", {"debt_to_equity": None}, "risk.debt"),
        ("risk", {"current_ratio": None}, "risk.current_ratio"),
        ("risk", {"beta": None}, "risk.beta"),
        (
            "sentiment",
            {"insider": {"signal": "neutral", "detail": "No insider trade data"}},
            "now.insiders",
        ),
        ("institutional", {"direction": "unknown"}, "now.institutions"),
        ("earnings", {"next_earnings": "Unknown"}, "now.next_report"),
    ],
)
def test_the_reason_when_only_the_provider_can_be_behind_it(
    agent: str, result: dict, sentence_id: str
) -> None:
    assert _say(agent, result, sentence_id).text.endswith("כי ספק הנתונים לא החזיר אותו.")


@pytest.mark.unit
@pytest.mark.parametrize("rate", [-0.1, 1.5])
def test_a_beat_rate_outside_its_range_is_unknown(rate: float) -> None:
    found = _say("earnings", _earnings(rate), "growth.beats")
    assert (found.tone, found.figures) == ("no_data", ())


@pytest.mark.unit
@pytest.mark.parametrize(
    ("agent", "result", "sentence_id"),
    [
        ("valuation", _valuation(margin_of_safety=1e30), "price.margin"),
        ("valuation", _valuation(avg_intrinsic_value=10**400), "price.margin"),
        ("broad_analysis", {"market_cap_b": 1e30}, "company.profile"),
        ("risk", {"beta": 10**400}, "risk.beta"),
    ],
)
def test_an_absurd_stored_figure_is_no_data_not_a_crash(
    agent: str, result: dict, sentence_id: str
) -> None:
    assert _say(agent, result, sentence_id).tone == "no_data"


@pytest.mark.unit
@pytest.mark.parametrize("year", ["26", "20261", "2" * 40, "٢٠٢٦", "2026.0", ""])
def test_a_year_is_exactly_four_digits(year: str) -> None:
    stored = {"evidence": {"revenue_growth": [{"year": year, "growth": 0.1}]}}
    found = _say("growth", stored, "growth.latest_revenue")
    assert (found.tone, found.figures) == ("no_data", ())


@pytest.mark.unit
@pytest.mark.parametrize(
    ("agent", "result", "sentence_id", "reason"),
    [
        (
            "moat",
            {"avg_gross_margin": 0.0},
            "business.gross_margin",
            "כי לא התקבל ערך כזה, או שהמדד לא קיים בעסק מהסוג הזה.",
        ),
        (
            "growth",
            {"evidence": None},
            "growth.latest_revenue",
            "כי בתוצאה השמורה אין השוואה תקינה בין שתי שנים.",
        ),
    ],
)
def test_no_data_on_margin_and_growth_says_why(
    agent: str, result: dict, sentence_id: str, reason: str
) -> None:
    assert _say(agent, result, sentence_id).text.endswith(reason)
