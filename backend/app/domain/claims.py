"""
Claims: the testable assumptions a result rests on, stored when the result is (ADR-0001 §1),
so a later report can be held against what was assumed before it.

A claim is a test — metric, direction, threshold — and the report that decides it. Each
agent declares its claims as pure functions of (data, result, consensus)
(`@register_agent(claims=...)`); AgentRunner stores what they return. A function that
can't make its claim says why (NoClaim): a missing figure is never read as 0.

The thresholds are version 1 (docs/plans/verification-lab.md). Changing one is a new
RULE_VERSION, never an edit of stored rows.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, get_args

from app.domain.financials import REPORTING_LAG
from app.domain.signals import SignalLabel

RULE_VERSION = 1

ClaimType = Literal[
    "eps_vs_consensus",
    "revenue_vs_consensus",
    "revenue_growth",
    "debt_to_equity",
    "current_ratio",
    "gross_margin",
]
Direction = Literal["gte", "lt", "lte"]
DueEvent = Literal["quarterly_report", "annual_report"]
Source = Literal["fmp", "yahoo"]
FinalStatus = Literal["held", "broken", "cannot_check"]
FINAL_STATUSES: frozenset[str] = frozenset(get_args(FinalStatus))


@dataclass(frozen=True)
class ClaimDraft:
    claim_type: ClaimType
    metric: str
    direction: Direction
    threshold: float
    due_event: DueEvent
    due_by: date
    # The last reported figure, the date of the row it comes from, and who supplied it
    baseline_value: float | None
    baseline_period: date | None
    baseline_source: Source
    rule_version: int = RULE_VERSION


@dataclass(frozen=True)
class NoClaim:
    claim_type: ClaimType
    reason: str


@dataclass(frozen=True)
class Reported:
    value: float
    day: date


@dataclass(frozen=True)
class Consensus:
    """The consensus known on a run date for the next report, from one earnings row."""

    report_date: date | None = None
    eps: float | None = None
    revenue: float | None = None
    source: Source = "fmp"
    last_eps: Reported | None = None
    last_revenue: Reported | None = None
    missing: str = "no consensus was read"  # why report_date is None


NO_CONSENSUS = Consensus()

# (data, result, consensus) -> the claim, or why there is none
ClaimFunction = Callable[[Any, Any, Consensus], ClaimDraft | NoClaim]


def number(value: object) -> float | None:
    """A real, finite number; None for anything else (a missing value is not 0)."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) else None


def source_of(row: dict) -> Source:
    """Yahoo's rows say so (app/providers/yahoo_statements.py); FMP's carry no source."""
    return "yahoo" if row.get("source") == "yahoo" else "fmp"


def _day(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def consensus_on(rows: list[dict], run_date: date) -> Consensus:
    """
    EPS and revenue consensus from one earnings row: the nearest without an actual, dated
    after `run_date`. A report dated `run_date` gives nothing: it may already be out.
    """
    dated = [(day, row) for row in rows if (day := _day(row.get("date"))) is not None]
    dated.sort(key=lambda item: item[0])
    upcoming = [
        (day, row)
        for day, row in dated
        if day >= run_date and row.get("epsActual") is None and row.get("revenueActual") is None
    ]
    if not upcoming:
        return Consensus(missing="no upcoming report in the earnings rows")
    day, row = upcoming[0]
    if day == run_date:
        return Consensus(missing="the report is dated the run date and may already be out")
    return Consensus(
        report_date=day,
        eps=number(row.get("epsEstimated")),
        # No company expects no revenue: 0 here is a figure the provider doesn't have
        revenue=_positive(row.get("revenueEstimated")),
        source=source_of(row),
        last_eps=_last(dated, "epsActual", run_date),
        last_revenue=_last(dated, "revenueActual", run_date),
    )


def _positive(value: object) -> float | None:
    found = number(value)
    return found if found is not None and found > 0 else None


def _last(dated: list[tuple[date, dict]], key: str, run_date: date) -> Reported | None:
    """The newest reported figure up to `run_date`; `dated` is oldest first."""
    for day, row in reversed(dated):
        value = number(row.get(key))
        if day <= run_date and value is not None:
            return Reported(value, day)
    return None


def versus_consensus(
    claim_type: ClaimType,
    metric: Literal["eps", "revenue"],
    signal: SignalLabel,
    consensus: Consensus,
) -> ClaimDraft | NoClaim:
    """The next report at or above the consensus (bullish), or below it (bearish)."""
    if signal == "neutral":
        return NoClaim(claim_type, "a neutral signal expects neither a beat nor a miss")
    if consensus.report_date is None:
        return NoClaim(claim_type, consensus.missing)
    threshold = consensus.eps if metric == "eps" else consensus.revenue
    if threshold is None:
        return NoClaim(claim_type, f"no {metric} consensus ({consensus.source})")
    last = consensus.last_eps if metric == "eps" else consensus.last_revenue
    return ClaimDraft(
        claim_type=claim_type,
        metric=metric,
        direction="gte" if signal == "bullish" else "lt",
        threshold=threshold,
        due_event="quarterly_report",
        due_by=consensus.report_date,
        baseline_value=last.value if last else None,
        baseline_period=last.day if last else None,
        baseline_source=consensus.source,
    )


def annual_claim(
    claim_type: ClaimType,
    metric: str,
    direction: Direction,
    threshold: float,
    *,
    latest: dict,
    baseline: float,
) -> ClaimDraft | NoClaim:
    """
    A claim the next annual report decides. `latest` is the newest fiscal year's row: the
    next report is due a year and a filing lag after it ends.
    """
    year_end = _day(latest.get("date"))
    if year_end is None:
        return NoClaim(claim_type, "no date for the latest fiscal year")
    return ClaimDraft(
        claim_type=claim_type,
        metric=metric,
        direction=direction,
        threshold=threshold,
        due_event="annual_report",
        due_by=_a_year_after(year_end) + REPORTING_LAG,
        baseline_value=baseline,
        baseline_period=year_end,
        baseline_source=source_of(latest),
    )


def still_ahead(draft: ClaimDraft, rows: list[dict], run_date: date) -> ClaimDraft | NoClaim:
    """
    `draft`, unless the report that decides it may be out already: a claim can't be
    corrected once written.

    - Due on the run date or earlier: the statements behind it are over a year old.
    - Annual: statements can lag the announcement. An actual dated after the next fiscal
      year ends (`baseline_period` + 1 year) and up to `run_date` is that year's result.

    `rows` are the symbol's earnings rows. An annual claim is refused with none: a failed
    read returns [] too, and that isn't evidence that the result is still to come.
    """
    if draft.due_by <= run_date:
        return NoClaim(draft.claim_type, "its report was due already")
    if draft.due_event != "annual_report" or draft.baseline_period is None:
        return draft
    if not rows:
        return NoClaim(draft.claim_type, "no earnings rows: the result may be out already")
    year_end = _a_year_after(draft.baseline_period)
    for row in rows:
        day = _day(row.get("date"))
        if day is None or not year_end < day <= run_date:
            continue
        if any(number(row.get(key)) is not None for key in ("epsActual", "revenueActual")):
            return NoClaim(draft.claim_type, f"that year's result was already announced ({day})")
    return draft


def _a_year_after(day: date) -> date:
    if (day.month, day.day) == (2, 29):
        day = day.replace(day=28)
    return day.replace(year=day.year + 1)


def same_test(
    draft: ClaimDraft,
    *,
    rule_version: int,
    direction: str,
    threshold: float,
    baseline_period: date | None,
) -> bool:
    """
    Whether a stored claim of this type already states what `draft` would, about the same
    report. The period of the last reported figure tells reports apart; `due_by` can't:
    a company that reschedules a report moves it.
    """
    return (
        draft.rule_version == rule_version
        and draft.direction == direction
        and round(draft.threshold, 6) == round(threshold, 6)
        and draft.baseline_period == baseline_period
    )
