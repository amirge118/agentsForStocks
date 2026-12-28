"""The reason a call matches or differs from what the score alone says (T-30)."""

import math
from datetime import date, datetime

import pytest

from app.domain.explanations.call import explain_call
from app.domain.scoring import weighted_score
from app.schemas.api import Recommendation


def _explain(action: object, score: object, *, analysts: int = 8, capped: bool = False):
    return explain_call(
        action=action, score=score, analysts_reported=analysts, risk_override_applied=capped
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("score", "expected"),
    [(15.0, "HOLD"), (-15.0, "HOLD"), (15.1, "BUY"), (-15.1, "SELL"), (0.0, "HOLD")],
)
def test_score_action_and_its_limits(score: float, expected: str) -> None:
    found = _explain(expected, score)
    assert found is not None
    assert (found.score_action, found.code) == (expected, "rule")


@pytest.mark.unit
def test_score_action_is_the_one_the_scoring_uses() -> None:
    for confidence in (99.0, 100.0):
        result = weighted_score({"a": {"signal": "bullish", "confidence": confidence}}, {"a": 15})
        found = _explain("HOLD", result.score)
        assert found is not None
        assert found.score_action == ("BUY" if result.base_signal == "bullish" else "HOLD")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("action", "score", "analysts", "capped", "code"),
    [
        # thin_evidence wins over everything, even a call that follows the score
        ("HOLD", 3.0, 3, False, "thin_evidence"),
        ("HOLD", 69.0, 0, True, "thin_evidence"),
        ("BUY", 69.0, 4, False, "rule"),
        # rule wins over the cap: it only lowered the confidence
        ("HOLD", 3.0, 8, True, "rule"),
        ("HOLD", 69.0, 8, True, "risk_cap"),
        # the cap only holds back a BUY: a HOLD against a SELL score is the model's
        ("HOLD", -69.0, 8, True, "model"),
        ("BUY", 3.0, 8, True, "model"),
        ("HOLD", 69.0, 8, False, "model"),
        ("SELL", 9.75, 8, False, "model"),
    ],
)
def test_first_matching_code(action: str, score: float, analysts: int, capped: bool, code: str):
    found = _explain(action, score, analysts=analysts, capped=capped)
    assert found is not None
    assert found.code == code
    assert found.analysts_reported == analysts


@pytest.mark.unit
@pytest.mark.parametrize(
    ("action", "score", "against"),
    [
        ("SELL", 9.75, True),
        ("BUY", -4.0, True),
        ("SELL", 0.0, False),
        ("BUY", 0.0, False),
        ("SELL", -9.0, False),
        ("BUY", 9.0, False),
        ("HOLD", 69.0, False),
    ],
)
def test_call_against_the_direction_of_the_score(action: str, score: float, against: bool):
    found = _explain(action, score)
    assert found is not None
    assert found.against_score is against
    assert ("הולכת נגד כיוון הציון" in found.text) is against


@pytest.mark.unit
def test_sentences() -> None:
    def text(*args: object, **kwargs: object) -> str:
        found = _explain(*args, **kwargs)  # type: ignore[arg-type]
        assert found is not None
        return found.text

    assert text("HOLD", 69.0, capped=True) == (
        "לפי הציון לבדו, שהוא +69.0, הקריאה היא קנייה. "
        "הקריאה בפועל היא החזקה, כי הסוכן שבודק סיכונים נתן סימן שלילי בביטחון גבוה."
    )
    assert text("BUY", -4.0) == (
        "לפי הציון לבדו, שהוא -4.0, הקריאה היא החזקה. הקריאה בפועל הולכת נגד כיוון הציון. "
        "המודל בחר בקריאת קנייה. זה הנימוק שלו:"
    )
    assert text("BUY", 69.0) == (
        "לפי הציון לבדו, שהוא +69.0, הקריאה היא קנייה. זו גם הקריאה בפועל."
    )
    assert text("HOLD", 9.25, analysts=1) == (
        "לפי הציון לבדו, שהוא +9.3, הקריאה היא החזקה. רק סוכן אחד דיווח, "
        "וזה מעט מדי כדי להסתמך על התוצאה. לקריאה נדרשים לפחות 4 סוכנים."
    )
    assert "רק 3 סוכנים דיווחו" in text("HOLD", 69.0, analysts=3)
    assert text("HOLD", 69.0, analysts=3).endswith("הקריאה בפועל היא החזקה.")
    assert "אף סוכן לא דיווח" in text("HOLD", 0.0, analysts=0)


@pytest.mark.unit
@pytest.mark.parametrize("score", [0.0, -0.0, -8.9e-16, 8.9e-16, -0.04, 0.04])
@pytest.mark.parametrize("action", ["BUY", "SELL"])
def test_a_score_that_rounds_to_zero_has_no_sign_or_direction(action: str, score: float):
    found = _explain(action, score)
    assert found is not None
    assert "שהוא 0.0," in found.text
    assert found.against_score is False


@pytest.mark.unit
@pytest.mark.parametrize(
    ("action", "score", "shown"),
    [
        ("BUY", 15.04, "שהוא +15.04, הקריאה היא קנייה."),
        ("BUY", 15.000000000000002, "שהוא +15.01, הקריאה היא קנייה."),
        ("HOLD", 14.96, "שהוא +14.96, הקריאה היא החזקה."),
        ("HOLD", 14.999, "שהוא +14.99, הקריאה היא החזקה."),
        ("HOLD", 15.0, "שהוא +15.0, הקריאה היא החזקה."),
        ("SELL", -15.04, "שהוא -15.04, הקריאה היא מכירה."),
        ("HOLD", -15.0, "שהוא -15.0, הקריאה היא החזקה."),
        ("BUY", 15.06, "שהוא +15.1, הקריאה היא קנייה."),
    ],
)
def test_a_score_off_a_limit_is_never_printed_as_the_limit(action: str, score: float, shown: str):
    found = _explain(action, score)
    assert found is not None
    assert shown in found.text


@pytest.mark.unit
@pytest.mark.parametrize("replaced", [False, True])
def test_a_hold_against_a_sell_score_with_the_cap_names_no_chooser(replaced: bool) -> None:
    # The model may have answered BUY and been capped: what is stored can't tell
    found = explain_call(
        action="HOLD",
        score=-64.5,
        analysts_reported=8,
        risk_override_applied=True,
        reasoning_replaced=replaced,
    )
    assert found is not None
    assert found.code == "model"
    assert "המודל בחר" not in found.text
    assert found.text.startswith(
        "לפי הציון לבדו, שהוא -64.5, הקריאה היא מכירה. "
        "הקריאה נשארה החזקה, בגלל מגבלת הסיכון או בהחלטת המודל. "
    )
    assert ("לא עבר את בדיקת התקינות" in found.text) is replaced
    assert found.text.endswith(":")


@pytest.mark.unit
@pytest.mark.parametrize(("status", "replaced"), [("pass", False), ("fail", True)])
def test_a_stored_row_says_when_its_reason_was_replaced(status: str, replaced: bool) -> None:
    stored = {
        "signal": "bearish",
        "confidence": 60.0,
        "reasoning": "r",
        "summary": "s",
        "action": "SELL",
        "weighted_score": 9.75,
        "agents_available": 8,
        "agents_missing": [],
        "risk_override_applied": False,
        "compliance": {"status": status, "findings": [], "original_reasoning": None},
        "disclaimer": "d",
        "agent_breakdown": [],
    }
    found = Recommendation.from_row("JPM", date(2026, 10, 23), datetime(2026, 10, 23), stored)
    assert found.explanation is not None
    assert ("לא עבר את בדיקת התקינות" in found.explanation.text) is replaced


@pytest.mark.unit
def test_a_replaced_reason_is_not_called_the_models() -> None:
    found = explain_call(
        action="SELL",
        score=9.75,
        analysts_reported=8,
        risk_override_applied=False,
        reasoning_replaced=True,
    )
    assert found is not None
    assert found.text.endswith(
        "המודל בחר בקריאת מכירה. הנימוק שלו לא עבר את בדיקת התקינות, ובמקומו מופיע הטקסט הזה:"
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("action", "score"),
    [("BUY", None), (None, 9.0), ("WAIT", 9.0), ("BUY", "69"), ("BUY", math.nan), ("BUY", True)],
)
def test_no_explanation_without_a_score_or_a_known_action(action: object, score: object) -> None:
    assert _explain(action, score) is None


@pytest.mark.unit
@pytest.mark.parametrize("score", [1e30, -1e30, 10**400])
def test_an_absurd_score_has_no_explanation(score: float) -> None:
    assert _explain("BUY", score) is None
