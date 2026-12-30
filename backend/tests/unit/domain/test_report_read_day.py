"""Both next-report sentences are dated by the day the report date was read (T-74)."""

from datetime import date, timedelta
from typing import Any

import pytest

from app.domain.explanations.change_mind import change_mind
from app.domain.explanations.questions import StoredResult, company_questions
from app.domain.explanations.sentence import Sentence
from tests.unit.domain.explanation_cases import RUN, TODAY

SOURCE = RUN - timedelta(days=30)
READ = RUN - timedelta(days=1)
AHEAD = (TODAY + timedelta(days=30)).isoformat()


def _sentences(stored: dict[str, Any]) -> tuple[Sentence, Sentence]:
    """now.next_report and change_mind.report for one stored earnings result."""
    results = {"earnings": StoredResult(RUN, {"reused_from": SOURCE.isoformat(), **stored})}
    now = dict(company_questions("AAPL", results, TODAY))["now"]
    return (
        next(s for s in now if s.id == "now.next_report"),
        next(s for s in change_mind(results, TODAY) if s.id == "change_mind.report"),
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("read_on", "expected"),
    [(READ.isoformat(), READ), (None, SOURCE), ("garbage", SOURCE)],
    ids=["read-day", "without-one", "malformed"],
)
@pytest.mark.parametrize(
    "report",
    [AHEAD, "Unknown", (TODAY - timedelta(days=1)).isoformat()],
    ids=["ahead", "unknown", "passed"],
)
def test_the_date_of_both_sentences(report: str, read_on: str | None, expected: date) -> None:
    stored = {"next_earnings": report}
    if read_on:
        stored["next_earnings_read_on"] = read_on
    assert [s.data_date for s in _sentences(stored)] == [expected, expected]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("stored", "text"),
    [
        ({"next_earnings": "Unknown"}, "אין נתון על מועד הדוח הבא, כי ספק הנתונים לא החזיר אותו."),
        ({"next_earnings": "soon"}, "אין נתון על מועד הדוח הבא."),
        ({}, "אין נתון על מועד הדוח הבא."),
        (
            {"next_earnings": "Unknown", "data_gaps": ["earnings_dates"]},
            "אין נתון על מועד הדוח הבא, כי חסרים: לוח הדוחות.",
        ),
        (
            {"next_earnings": "2020-01-01"},
            "אין נתון על מועד הדוח הבא, כי התאריך שנשמר כבר עבר.",
        ),
    ],
    ids=["unknown", "not-a-date", "absent", "empty-input", "passed"],
)
def test_the_now_sentence_keeps_its_words(stored: dict[str, Any], text: str) -> None:
    assert _sentences(stored)[0].filled() == text
