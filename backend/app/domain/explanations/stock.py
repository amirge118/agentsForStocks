"""
What one stock is, read from its stored results: its state and its next report. Shared
by /explanations, /home and (T-67) /comparison, so the same stock never gets two answers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Literal

from app.domain.assets import is_fund

if TYPE_CHECKING:  # questions.py imports next_report from here
    from app.domain.explanations.questions import Results, StoredResult

StockState = Literal["no_analysis", "fund", "no_call", "company"]
ReportMissing = Literal["unknown", "passed"]


@dataclass(frozen=True)
class NextReport:
    date: date | None  # None when unknown, or when the stored date has passed
    days_left: int | None
    read_on: date | None  # the day the date was read; None without an earnings result
    missing: ReportMissing | None


def stock_state(results: Results) -> StockState:
    """`results`: each agent's latest stored result for the symbol. First match wins."""
    if not results:
        return "no_analysis"
    if is_stored_fund(results.get("market_scanner")):
        return "fund"
    return "company" if "recommendation" in results else "no_call"


def is_stored_fund(scan: StoredResult | None) -> bool:
    """The kind of security is only known from what the daily market scan stored."""
    evidence = scan.result.get("evidence") if scan else None
    if not isinstance(evidence, dict):
        return False  # stored before the kind was kept: unknown, so not guessed
    return is_fund({"quoteType": evidence.get("quote_type")})


def next_report(earnings: StoredResult | None, today: date) -> NextReport:
    if earnings is None:
        return NextReport(None, None, None, "unknown")
    read_on = _day(earnings.result.get("next_earnings_read_on")) or earnings.data_date
    report = _day(earnings.result.get("next_earnings"))
    if report is None:
        return NextReport(None, None, read_on, "unknown")
    days_left = (report - today).days
    if days_left < 0:
        return NextReport(None, None, read_on, "passed")
    return NextReport(report, days_left, read_on, None)


def _day(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None
