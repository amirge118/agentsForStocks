"""The rules of one home page row (ADR-0002 section 1, T-55). Invented results."""

import re
import unicodedata
from datetime import date
from typing import Any

import pytest

from app.domain.explanations.home import HomeStock, home_stock
from app.domain.explanations.page import explain_symbol
from app.domain.explanations.questions import StoredResult
from app.domain.explanations.stock import next_report, stock_state
from app.domain.market_calendar import sessions_after
from tests.unit.domain.explanation_cases import (
    RUN,
    TODAY,
    apple,
    bank,
    fund,
    recommendation,
)
from tests.unit.domain.test_explanation_page import _FORBIDDEN


def _rows(results: dict[str, StoredResult]) -> dict[str, tuple[date, Any]]:
    return {name: (s.run_date, s.result) for name, s in results.items()}


def _row(symbol: str, results: dict[str, StoredResult], today: date = TODAY) -> HomeStock:
    return home_stock(symbol, _rows(results), today)


def _company(analysts: dict[str, tuple[str, float]], **changes: Any) -> HomeStock:
    rec = recommendation(analysts, **changes)
    return _row("AAPL", {"recommendation": StoredResult(RUN, rec)})


def _filled(row: HomeStock) -> str:
    assert row.line is not None
    return row.line.filled()


# Six neutral analysts: enough to have a call, and none of them pulls
QUIET: dict[str, tuple[str, float]] = {
    name: ("neutral", 50)
    for name in (
        "financial_history",
        "valuation",
        "moat",
        "risk",
        "broad_analysis",
        "growth",
    )
}


@pytest.mark.unit
def test_the_line_names_what_adds_and_takes_most() -> None:
    row = _company(
        {
            **QUIET,
            "moat": ("bullish", 80),  # +12.0
            "growth": ("bullish", 60),  # +6.0
            "valuation": ("bearish", 45),  # -9.0
        }
    )
    assert (row.code, row.line.id, row.line.agent, row.line.data_date, row.line.tone) == (
        "rule",
        "home.pulls",
        "recommendation",
        RUN,
        "neutral",
    )
    assert row.line.text == (
        "הכי מוסיף לציון: סוכן היתרון התחרותי, {up}. הכי מוריד: סוכן הערכת השווי, {down}."
    )
    assert [(f.key, f.display) for f in row.line.figures] == [("up", "+12.0"), ("down", "-9.0")]


@pytest.mark.unit
@pytest.mark.parametrize(
    "analyst, shown",
    [
        # institutional weighs 5: confidence 20 is a part of 1.0, 18 is 0.9
        (("bullish", 20), ["up"]),
        (("bullish", 19.1), ["up"]),  # 0.955 reads "+1.0", so it is named
        (("bullish", 18.9), []),  # 0.945 reads "+0.9"
        (("bearish", 20), ["down"]),
        (("bearish", 18), []),
    ],
)
def test_a_part_is_named_only_from_one_point(analyst: tuple[str, float], shown: list[str]) -> None:
    row = _company({**QUIET, "institutional": analyst})
    assert [f.key for f in row.line.figures] == shown
    assert row.line.id == ("home.pulls" if shown else "home.no_pull")
    if not shown:
        assert row.line.text == "אף סוכן לא מושך בבירור לאף כיוון."


@pytest.mark.unit
@pytest.mark.parametrize("breakdown", [None, [], "moat", [{"agent": "moat"}]])
def test_unreadable_analyst_rows_are_never_read_as_no_pull(breakdown: object) -> None:
    row = _company(QUIET, agent_breakdown=breakdown)
    assert (row.readable, row.line.id) == (True, "call.rule")


@pytest.mark.unit
def test_an_analyst_without_a_hebrew_name_stays_a_figure() -> None:
    breakdown = [{"agent": "newcomer", "signal": "bullish", "confidence": 50, "weight": 20}]
    row = _company(QUIET, agent_breakdown=breakdown, weighted_score=10.0)
    assert row.line.text == "הכי מוסיף לציון: סוכן {name_newcomer}, {up}."
    assert _filled(row) == "הכי מוסיף לציון: סוכן newcomer, +10.0."


@pytest.mark.unit
def test_a_model_call_says_so_without_waiting_for_the_reason() -> None:
    row = _row("JPM", bank())
    page = explain_symbol("JPM", bank(), TODAY)
    assert (row.code, row.line.id, row.action) == ("model", "home.model", "SELL")
    assert row.line.text.endswith("המודל בחר בקריאת מכירה.")
    # The same opening as the stock's page, which goes on to the stored reason
    assert page.call.text.startswith(row.line.text)
    assert page.call.text.endswith(":")


@pytest.mark.unit
def test_a_capped_hold_against_a_sell_score_keeps_its_wording() -> None:
    bearish = {name: ("bearish", 60) for name in QUIET}
    row = _company(bearish, action="HOLD", risk_override_applied=True)
    assert row.line.id == "home.model"
    assert row.line.text.endswith("בגלל מגבלת הסיכון או בהחלטת המודל.")


@pytest.mark.unit
@pytest.mark.parametrize(
    "analysts, code",
    [
        ({"moat": ("bullish", 80), "risk": ("neutral", 50)}, "thin_evidence"),
        (
            {name: ("bullish", 80) for name in QUIET if name != "risk"} | {"risk": ("bearish", 80)},
            "risk_cap",
        ),
    ],
)
def test_thin_evidence_and_the_risk_cap_use_the_call_sentence(
    analysts: dict[str, tuple[str, float]], code: str
) -> None:
    rec = {"recommendation": StoredResult(RUN, recommendation(analysts))}
    row = _row("AAPL", rec)
    assert (row.code, row.line) == (code, explain_symbol("AAPL", rec, TODAY).call)


@pytest.mark.unit
def test_a_recommendation_without_a_score_says_it_cant_be_explained() -> None:
    row = _row("AAPL", {"recommendation": StoredResult(RUN, {"action": "BUY"})})
    assert (row.readable, row.action, row.score, row.confidence, row.code, row.line.id) == (
        True,
        "BUY",
        None,
        None,
        None,
        "call.unavailable",
    )


@pytest.mark.unit
def test_a_company_row() -> None:
    row = _row("AAPL", apple())
    assert (row.state, row.name, row.action, row.confidence, row.data_date) == (
        "company",
        "Apple Inc.",
        "HOLD",
        None,
        RUN,
    )
    assert row.score == pytest.approx(34.5)
    assert row.sessions_since == 0  # 25.12 is a holiday, 26-27.12 a weekend
    assert (row.next_report.date, row.next_report.days_left) == (date(2027, 1, 28), 32)
    assert row.day_change is None  # the scan didn't store a move: unknown, not 0


@pytest.mark.unit
@pytest.mark.parametrize(
    "results, state, line",
    [
        ({}, "no_analysis", "home.not_analysed"),
        (fund(), "fund", "call.fund"),
        ({"moat": StoredResult(RUN, {})}, "no_call", "call.missing"),
        ({"recommendation": StoredResult(RUN, {})}, "company", "call.unavailable"),
    ],
)
def test_the_state_and_its_line(results: dict[str, StoredResult], state: str, line: str) -> None:
    row = _row("SPY", results)
    assert (stock_state(results), row.state, row.line.id) == (state, state, line)
    assert (row.action, row.score, row.confidence, row.code) == (None, None, None, None)
    if results and state != "company":  # the very sentence of the stock's page
        assert row.line == explain_symbol("SPY", results, TODAY).call


@pytest.mark.unit
def test_a_fund_stays_a_fund_with_an_old_recommendation() -> None:
    results = {**apple(), "market_scanner": fund()["market_scanner"]}
    row = _row("SPY", results)
    assert (row.state, row.action, row.score, row.next_report) == ("fund", None, None, None)


@pytest.mark.unit
def test_a_stock_never_analysed_has_nothing_but_its_line() -> None:
    row = _row("ZED", {})
    assert (row.name, row.data_date, row.sessions_since, row.day_change) == (None,) * 4
    assert (row.next_report.date, row.next_report.missing) == (None, "unknown")


@pytest.mark.unit
def test_without_a_call_the_date_is_the_newest_result() -> None:
    results = {
        "moat": StoredResult(date(2026, 12, 21), {}),
        "growth": StoredResult(date(2026, 12, 23), {}),
    }
    row = _row("AAPL", results)
    assert (row.data_date, row.sessions_since) == (date(2026, 12, 23), 1)


@pytest.mark.unit
def test_a_reused_result_keeps_the_day_it_was_produced() -> None:
    rec = recommendation(QUIET, reused_from="2026-12-18")
    row = _row("AAPL", {"recommendation": StoredResult(RUN, rec)})
    assert (row.data_date, row.sessions_since) == (date(2026, 12, 18), 4)


@pytest.mark.unit
@pytest.mark.parametrize(
    "after, through, sessions",
    [
        (date(2026, 12, 28), date(2026, 12, 29), 1),
        (date(2026, 12, 28), date(2026, 12, 28), 0),
        (date(2026, 12, 24), date(2026, 12, 28), 1),  # holiday and weekend
        (date(2026, 12, 26), date(2026, 12, 28), 1),  # from a Saturday
        (date(2026, 12, 29), date(2026, 12, 28), 0),  # never negative
    ],
)
def test_sessions_after(after: date, through: date, sessions: int) -> None:
    assert sessions_after(after, through) == sessions


@pytest.mark.unit
@pytest.mark.parametrize(
    "stored, expected",
    [
        ({"next_earnings": "2027-01-28"}, (date(2027, 1, 28), 32, RUN, None)),
        ({"next_earnings": "2026-12-27"}, (date(2026, 12, 27), 0, RUN, None)),
        ({"next_earnings": "2026-12-26"}, (None, None, RUN, "passed")),
        ({"next_earnings": "Unknown"}, (None, None, RUN, "unknown")),
        ({}, (None, None, RUN, "unknown")),
        (
            {"next_earnings": "2027-01-28", "next_earnings_read_on": "2026-12-26"},
            (date(2027, 1, 28), 32, date(2026, 12, 26), None),
        ),
        (
            {"next_earnings": "Unknown", "reused_from": "2026-12-01"},
            (None, None, date(2026, 12, 1), "unknown"),
        ),
    ],
)
def test_the_next_report(stored: dict[str, Any], expected: tuple) -> None:
    found = next_report(StoredResult(RUN, stored), TODAY)
    assert (found.date, found.days_left, found.read_on, found.missing) == expected


@pytest.mark.unit
def test_without_an_earnings_result_nothing_was_read() -> None:
    found = next_report(None, TODAY)
    assert (found.date, found.days_left, found.read_on, found.missing) == (None,) * 3 + ("unknown",)


@pytest.mark.unit
@pytest.mark.parametrize(
    "metrics, pct",
    [
        ({"change_pct": -0.6}, -0.6),
        ({"change_pct": 0.0}, 0.0),
        ({"change_pct": None}, None),
        ({"change_pct": float("nan")}, None),
        ({"change_pct": "1.2"}, None),
        ({}, None),
        ("nothing", None),
    ],
)
def test_the_daily_move(metrics: object, pct: float | None) -> None:
    scan = StoredResult(date(2026, 12, 23), {"metrics": metrics})
    move = _row("AAPL", {"market_scanner": scan}).day_change
    assert (move.pct if move else None) == pct
    if move:
        assert move.date == date(2026, 12, 23)


@pytest.mark.unit
@pytest.mark.parametrize(
    "name, expected",
    [
        ("Apple Inc.", "Apple Inc."),
        ("aapl", None),  # what is stored when the provider has no name
        ("Unknown", None),
        (None, None),
        (["Apple"], None),
        ("<b>Evil</b>\u202eCo\ud800", "[b]Evil[/b]Co"),
        ("A" * 300, "A" * 79 + "…"),
    ],
)
def test_the_name_is_provider_text(name: object, expected: str | None) -> None:
    results = {"broad_analysis": StoredResult(RUN, {"company_name": name})}
    assert _row("AAPL", results).name == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    "agent", ["broad_analysis", "market_scanner", "earnings", "recommendation"]
)
@pytest.mark.parametrize("broken", [["x"], "text", 3, None])
def test_a_row_that_isnt_an_object_makes_the_stock_unreadable(agent: str, broken: object) -> None:
    rows = _rows(apple()) | {agent: (RUN, broken)}
    assert home_stock("AAPL", rows, TODAY) == HomeStock("AAPL", readable=False)


@pytest.mark.unit
def test_a_row_that_breaks_the_reading_costs_only_its_stock() -> None:
    rec = recommendation(QUIET, reused_from="9999-12-31")  # no day follows it
    row = _row("AAPL", {"recommendation": StoredResult(RUN, rec)})
    assert row == HomeStock("AAPL", readable=False)


@pytest.mark.unit
@pytest.mark.parametrize(
    "results",
    [
        apple(),
        bank(),
        fund(),
        {},
        {"moat": StoredResult(RUN, {})},
        {"recommendation": StoredResult(RUN, recommendation(QUIET))},
        {"recommendation": StoredResult(RUN, recommendation(QUIET | {"moat": ("bullish", 90)}))},
    ],
)
def test_every_line_keeps_the_rules_of_a_sentence(results: dict[str, StoredResult]) -> None:
    line = _row("AAPL", results).line
    assert "\u05d0" <= line.text[0] <= "\u05ea"
    assert not _FORBIDDEN.search(line.text)
    assert not any(unicodedata.category(c) == "Cf" for c in line.filled())
    assert sorted(re.findall(r"\{(\w+)\}", line.text)) == sorted(f.key for f in line.figures)
    assert not line.text.endswith(":")
