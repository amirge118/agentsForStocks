"""The whole page: the call, the fund answer, and rules every sentence keeps (T-37)."""

import re
import unicodedata

import pytest

from app.domain.explanations.page import Explanations, explain_symbol
from app.domain.explanations.questions import QUESTION_IDS, StoredResult
from app.domain.explanations.sentence import Sentence
from tests.unit.domain.explanation_cases import RUN, TODAY, apple, bank, fund


def _page(results: dict[str, StoredResult]) -> Explanations:
    return explain_symbol("AAPL", results, TODAY)


def _sentences(page: Explanations) -> list[Sentence]:
    return [page.call, *(s for q in page.questions for s in q.sentences)]


def _with_gaps(results: dict[str, StoredResult]) -> dict[str, StoredResult]:
    """Every agent ran and stored nothing usable."""
    return {name: StoredResult(RUN, {}) for name in results}


# Telling the reader to act, or promising what will happen
_FORBIDDEN = re.compile(
    r"כדאי|מומלץ|המלצה לקנות|(?<![א-ת])קנו |תקנו|תקנה|(?<![א-ת])מכרו |תמכרו|תמכור|"
    r"מובטח|מבטיח|בטוח ש|בוודאות ש|יעלה|תעלה|ירוויח|תניב"
)
_PAGES = [apple(), bank(), fund(), _with_gaps(apple()), {"outcome_review": apple()["moat"]}]


@pytest.mark.unit
@pytest.mark.parametrize("results", _PAGES)
def test_every_sentence_keeps_the_rules(results: dict[str, StoredResult]) -> None:
    page = _page(results)
    assert [q.id for q in page.questions] == list(QUESTION_IDS)
    texts = [page.disclaimer, *(s.text for s in _sentences(page))]
    for text in texts:
        assert "\u05d0" <= text[0] <= "\u05ea", text
        assert not any(unicodedata.category(c) == "Cf" for c in text), text
        assert not _FORBIDDEN.search(text), text
    for sentence in _sentences(page):
        assert sorted(re.findall(r"\{(\w+)\}", sentence.text)) == sorted(
            f.key for f in sentence.figures
        )
        assert not any(unicodedata.category(c) == "Cf" for c in sentence.filled())
    assert len({s.id for s in _sentences(page)}) == len(_sentences(page))


@pytest.mark.unit
def test_the_call_keeps_its_figures_apart() -> None:
    call = _page(apple()).call
    assert (call.id, call.agent, call.data_date, call.tone) == (
        "call.risk_cap",
        "recommendation",
        RUN,
        "neutral",
    )
    assert [(f.key, f.value, f.display) for f in call.figures] == [("score", 34.5, "+34.5")]
    assert "{score}" in call.text


@pytest.mark.unit
def test_a_fund_has_no_call_and_only_the_current_picture() -> None:
    page = _page(fund())
    assert (page.call.id, page.call.tone, page.run_date) == ("call.fund", "no_data", RUN)
    for question in page.questions:
        if question.id == "now":
            assert {s.id for s in question.sentences} >= {"now.trend", "now.price_vs_average"}
            assert not {s.agent for s in question.sentences} & {"institutional", "earnings"}
        else:
            assert [(s.id, s.tone) for s in question.sentences] == [
                (f"fund.{question.id}", "no_data")
            ]


@pytest.mark.unit
@pytest.mark.parametrize("evidence", [None, {}, {"quote_type": None}])
def test_a_kind_that_was_not_stored_is_not_guessed(evidence: dict | None) -> None:
    results = fund()
    results["market_scanner"] = StoredResult(RUN, {"evidence": evidence})
    page = _page(results)
    assert page.call.id == "call.missing"
    assert [s.id for s in page.questions[0].sentences] == ["company.broad_analysis_not_run"]


@pytest.mark.unit
def test_a_recommendation_without_a_score_has_no_explanation() -> None:
    page = _page({"recommendation": StoredResult(RUN, {"action": "BUY"})})
    assert (page.call.id, page.call.tone) == ("call.unavailable", "no_data")


@pytest.mark.unit
@pytest.mark.parametrize("results", _PAGES)
def test_a_hebrew_unit_is_the_one_beside_its_slot(results: dict[str, StoredResult]) -> None:
    for sentence in _sentences(_page(results)):
        for figure in sentence.figures:
            if figure.unit is None:
                continue
            assert not re.search(r"[א-ת]", figure.display)
            assert re.search(r"[א-ת]", figure.unit)
            # "{days} הימים" takes the article in running text
            assert f"{{{figure.key}}} {figure.unit}" in sentence.text.replace("} ה", "} ")


@pytest.mark.unit
def test_which_figures_have_a_unit() -> None:
    units = {f.key: f.unit for s in _sentences(_page(apple())) for f in s.figures if f.unit}
    assert units == {
        "market_cap": "טריליון דולר",
        "swing": "נקודות אחוז",
        "days": "ימים",
        "distance": "נקודות",
    }
