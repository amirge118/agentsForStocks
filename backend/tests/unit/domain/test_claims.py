"""Claim rules that don't need an agent: which earnings row is the consensus, and due dates."""

from dataclasses import replace
from datetime import date

import pytest

from app.domain.claims import (
    ClaimDraft,
    Consensus,
    NoClaim,
    Reported,
    annual_claim,
    consensus_on,
    number,
    same_test,
    versus_consensus,
)

RUN_DATE = date(2026, 10, 23)


def _row(day: str, **fields: object) -> dict:
    return {"date": day, **fields}


UPCOMING = _row(
    "2026-10-30",
    epsActual=None,
    epsEstimated=1.7,
    revenueActual=None,
    revenueEstimated=1.2e11,
)
LATER = _row("2027-01-29", epsActual=None, epsEstimated=2.4, revenueEstimated=1.5e11)
REPORTED = [
    _row("2026-07-30", epsActual=1.6, epsEstimated=1.5, revenueActual=1.1e11),
    _row("2026-04-30", epsActual=1.4, epsEstimated=1.3, revenueActual=1.0e11),
]


@pytest.mark.unit
def test_consensus_comes_from_the_nearest_unreported_row_after_the_run_date() -> None:
    consensus = consensus_on([LATER, UPCOMING, *REPORTED], RUN_DATE)
    assert consensus == Consensus(
        report_date=date(2026, 10, 30),
        eps=1.7,
        revenue=1.2e11,
        source="fmp",
        last_eps=Reported(1.6, date(2026, 7, 30)),
        last_revenue=Reported(1.1e11, date(2026, 7, 30)),
    )


@pytest.mark.unit
def test_a_report_dated_the_run_date_gives_nothing_not_the_quarter_after() -> None:
    consensus = consensus_on([LATER, {**UPCOMING, "date": "2026-10-23"}, *REPORTED], RUN_DATE)
    assert consensus.report_date is None
    assert "dated the run date" in consensus.missing


@pytest.mark.unit
def test_an_unreported_row_in_the_past_is_not_the_consensus() -> None:
    stale = {**UPCOMING, "date": "2026-10-22"}  # reported yesterday, the actual not filled in
    assert consensus_on([LATER, stale, *REPORTED], RUN_DATE).report_date == date(2027, 1, 29)
    assert consensus_on([stale, *REPORTED], RUN_DATE).report_date is None
    assert consensus_on([], RUN_DATE).report_date is None
    assert consensus_on([{"date": None, "epsEstimated": 1.0}], RUN_DATE).report_date is None


@pytest.mark.unit
def test_a_missing_estimate_stays_missing() -> None:
    consensus = consensus_on(
        [_row("2026-10-30", epsActual=None, revenueEstimated=0, source="yahoo")], RUN_DATE
    )
    assert (consensus.eps, consensus.revenue, consensus.source) == (None, None, "yahoo")
    assert consensus.last_eps is None and consensus.last_revenue is None
    for metric in ("eps", "revenue"):
        claim = versus_consensus("eps_vs_consensus", metric, "bullish", consensus)
        assert isinstance(claim, NoClaim) and f"no {metric} consensus" in claim.reason


@pytest.mark.unit
def test_a_zero_eps_consensus_is_a_real_figure() -> None:
    consensus = consensus_on([_row("2026-10-30", epsActual=None, epsEstimated=0.0)], RUN_DATE)
    claim = versus_consensus("eps_vs_consensus", "eps", "bearish", consensus)
    assert isinstance(claim, ClaimDraft)
    assert (claim.direction, claim.threshold, claim.baseline_value) == ("lt", 0.0, None)


@pytest.mark.unit
@pytest.mark.parametrize("value", [None, float("nan"), float("inf"), "1.5", True])
def test_only_a_finite_number_is_a_figure(value: object) -> None:
    assert number(value) is None


@pytest.mark.unit
@pytest.mark.parametrize(
    ("year_end", "due"),
    [("2025-09-30", date(2026, 12, 29)), ("2028-02-29", date(2029, 5, 29))],
)
def test_an_annual_claim_is_due_a_year_and_a_filing_lag_after_the_year_ends(
    year_end: str, due: date
) -> None:
    claim = annual_claim(
        "gross_margin", "gross_margin", "gte", 0.43, latest={"date": year_end}, baseline=0.45
    )
    assert isinstance(claim, ClaimDraft)
    assert (claim.due_event, claim.due_by, claim.baseline_source) == ("annual_report", due, "fmp")


@pytest.mark.unit
def test_an_annual_claim_needs_the_fiscal_year_it_starts_from() -> None:
    claim = annual_claim("gross_margin", "gross_margin", "gte", 0.4, latest={}, baseline=0.45)
    assert isinstance(claim, NoClaim)


@pytest.mark.unit
def test_the_same_test_is_about_the_same_report_to_six_decimals() -> None:
    draft = annual_claim(
        "revenue_growth",
        "revenue_growth_yoy",
        "gte",
        0.0300000001,
        latest={"date": "2025-09-30"},
        baseline=0.08,
    )
    assert isinstance(draft, ClaimDraft)
    stored = {
        "rule_version": 1,
        "direction": "gte",
        "threshold": 0.03,
        "baseline_period": date(2025, 9, 30),
    }
    assert same_test(draft, **stored)
    for change in (
        {"threshold": 0.030001},
        {"rule_version": 2},
        {"direction": "lt"},
        {"baseline_period": date(2024, 9, 30)},  # another report
        {"baseline_period": None},
    ):
        assert not same_test(draft, **{**stored, **change})
    unknown = replace(draft, baseline_period=None)  # nothing reported yet, both times
    assert same_test(unknown, **{**stored, "baseline_period": None})
