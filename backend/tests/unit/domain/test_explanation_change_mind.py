"""What would change the rule's action, checked against the scoring code (T-39)."""

import random
from datetime import date
from typing import Any

import pytest

from app.domain.explanations.call import explain_call
from app.domain.explanations.change_mind import (
    change_mind,
    changing_analysts,
    nearest_limits,
    read_breakdown,
)
from app.domain.explanations.questions import StoredResult
from app.domain.explanations.sentence import Sentence
from app.domain.scoring import risk_capped, threshold_signal, to_action, weighted_score
from tests.unit.domain.explanation_cases import RUN, TODAY, WEIGHTS, recommendation


def _said(
    stored: dict[str, Any], next_report: object = "2027-01-28", today: date = TODAY
) -> dict[str, Sentence]:
    results = {
        "recommendation": StoredResult(RUN, stored),
        "earnings": StoredResult(RUN, {"next_earnings": next_report}),
    }
    return {s.id.removeprefix("change_mind."): s for s in change_mind(results, today)}


def _with_score(score: float, **others: tuple[str, float]) -> dict[str, Any]:
    """Analysts whose weighted sum is `score` exactly, four of them or more."""
    parts = {a: ("neutral", 50.0) for a in ("moat", "growth", "institutional", "earnings")}
    for agent in ("financial_history", "valuation", "moat", "broad_analysis", "growth"):
        take = min(abs(score), WEIGHTS[agent])
        if take:
            parts[agent] = ("bullish" if score > 0 else "bearish", take / WEIGHTS[agent] * 100)
            score -= take if score > 0 else -take
    return recommendation({**parts, **others})


@pytest.mark.unit
def test_sixteen_with_an_analyst_at_two_points() -> None:
    stored = recommendation(
        {
            "financial_history": ("bullish", 70),  # +14
            "moat": ("neutral", 50),
            "broad_analysis": ("bullish", 20),  # +2
            "risk": ("neutral", 50),
        }
    )
    said = _said(stored)
    assert said["distance"].filled() == (
        "הציון רחוק 1.0 נקודות מהסף לקנייה, +15. "
        "אם הציון היה מגיע לסף הזה, הקריאה לפי הציון לבדו הייתה משתנה להחזקה."
    )
    assert said["analysts_to_hold"].filled() == (
        "מספיק שאחד מהסוכנים האלה יהיה ניטרלי כדי שהקריאה לפי הציון לבדו תשתנה להחזקה: "
        "ההיסטוריה הפיננסית וסקירת החברה."
    )
    assert "decided_by" not in said
    assert "no_single_analyst" not in said


@pytest.mark.unit
def test_minus_sixteen() -> None:
    said = _said(_with_score(-16))
    assert said["distance"].filled().startswith("הציון רחוק 1.0 נקודות מהסף למכירה, -15.")
    assert "החזקה" in said["distance"].text
    assert said["analysts_to_hold"].filled().startswith("אם רק סוכן ההיסטוריה הפיננסית היה")


@pytest.mark.unit
@pytest.mark.parametrize(("score", "beyond"), [(15.0, "קנייה"), (-15.0, "מכירה")])
def test_exactly_on_a_limit_is_a_hold(score: float, beyond: str) -> None:
    distance = _said(_with_score(score))["distance"]
    assert distance.filled().startswith(f"הציון נמצא בדיוק על הסף ל{beyond}, {score:+.0f}.")
    assert "היא עדיין החזקה" in distance.text
    assert distance.text.endswith(f"ל{beyond}.")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("score", "shown"), [(15.04, "0.04"), (14.96, "0.04"), (15.06, "0.1"), (14.999999, "0.01")]
)
def test_a_distance_that_is_not_zero_never_shows_as_zero(score: float, shown: str) -> None:
    assert _said(_with_score(score))["distance"].figures[0].display == shown


@pytest.mark.unit
def test_zero_is_as_far_from_both_limits() -> None:
    distance = _said(_with_score(0))["distance"]
    assert "משני הספים" in distance.text
    assert [f.display for f in distance.figures] == ["15.0", "+15", "-15"]


@pytest.mark.unit
def test_an_active_risk_cap() -> None:
    stored = _with_score(30, risk=("bearish", 80))  # +18 after the risk analyst
    said = _said(stored)
    assert stored["action"] == "HOLD"
    assert "מגבלת הסיכון" in said["decided_by"].text
    assert next(iter(said)) == "decided_by"
    # +15 changes nothing under the cap: the limit that does is the other one
    assert said["distance"].filled().startswith("הציון רחוק 33.0 נקודות מהסף למכירה, -15.")
    assert "לפי הציון ומגבלת הסיכון" in said["distance"].text
    assert said["risk_cap"].text == (
        "לפי הציון לבדו הקריאה הייתה קנייה, אבל מגבלת הסיכון חוסמת אותה, "
        "כי סוכן הסיכונים שלילי בביטחון גבוה."
    )
    assert said["analysts_to_buy"].text.endswith("הקריאה הייתה משתנה לקנייה.")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("action", "capped", "who"),
    [
        ("SELL", False, "קבע המודל, ולא הציון"),
        ("HOLD", True, "קבעו מגבלת הסיכון או המודל"),
    ],
)
def test_the_first_sentence_says_who_decided(action: str, capped: bool, who: str) -> None:
    others = {"risk": ("bearish", 80.0)} if capped else {}
    stored = _with_score(-30 if capped else 9, **others)
    said = _said({**stored, "action": action, "risk_override_applied": capped})
    assert next(iter(said)) == "decided_by"
    assert who in said["decided_by"].text


@pytest.mark.unit
def test_an_active_cap_below_the_buy_limit_says_it_would_block() -> None:
    said = _said(_with_score(20, risk=("bearish", 80)))  # +8 after the risk analyst
    assert said["risk_cap"].filled() == (
        "מגבלת הסיכון פעילה, כי סוכן הסיכונים שלילי בביטחון גבוה. "
        "כל עוד זה המצב, המגבלה חוסמת קנייה, גם אם הציון יעבור את הסף לקנייה, +15."
    )


@pytest.mark.unit
def test_three_analysts_are_too_little_data_and_nothing_else_is_said() -> None:
    stored = recommendation({a: ("bullish", 90) for a in ("moat", "risk", "valuation")})
    said = _said(stored)
    assert [(s.tone, s.text, s.figures) for s in said.values()] == [
        ("no_data", "אין מספיק נתונים כדי לקבוע קריאה.", ())
    ]


@pytest.mark.unit
def test_no_single_analyst() -> None:
    said = _said(_with_score(60))
    assert said["no_single_analyst"].text == (
        "גם אם אחד הסוכנים היה הופך לניטרלי, הקריאה שלפי הציון לא הייתה משתנה."
    )
    assert not [k for k in said if k.startswith("analysts_to_")]
    capped = _said(_with_score(-60, risk=("bearish", 80)))
    assert capped["no_single_analyst"].text == (
        "גם אם אחד הסוכנים היה הופך לניטרלי, הקריאה שלפי הציון ומגבלת הסיכון לא הייתה משתנה."
    )


@pytest.mark.unit
def test_every_analyst_that_changes_the_call_is_named_heaviest_first() -> None:
    stored = recommendation(
        {
            "earnings": ("bullish", 100),  # +5
            "growth": ("bullish", 40),  # +4
            "moat": ("bullish", 30),  # +4.5
            "financial_history": ("bullish", 15),  # +3
        }
    )  # 16.5: each one alone takes it to 15 or below
    said = _said(stored)
    assert [k for k in said if k.startswith("analysts_to_")] == ["analysts_to_hold"]
    assert (
        said["analysts_to_hold"]
        .filled()
        .endswith(": ההיסטוריה הפיננסית, היתרון התחרותי, הצמיחה והדוחות מול התחזיות.")
    )


@pytest.mark.unit
def test_analysts_that_lead_to_different_calls_are_said_apart() -> None:
    stored = recommendation(
        {
            "financial_history": ("bullish", 100),  # +20
            "valuation": ("bearish", 100),  # -20
            "moat": ("neutral", 50),
            "growth": ("neutral", 50),
        }
    )
    said = _said(stored)
    assert [k for k in said if k.startswith("analysts_to_")] == [
        "analysts_to_sell",
        "analysts_to_buy",
    ]


@pytest.mark.unit
def test_a_stored_buy_the_cap_would_hold_says_so_first() -> None:
    capped = _with_score(30, risk=("bearish", 80))
    said = _said({**capped, "action": "BUY", "risk_override_applied": False})
    assert next(iter(said)) == "decided_by"
    assert said["decided_by"].text.startswith(
        "הקריאה הנוכחית לא תואמת את מגבלת הסיכון, שלפיה היא הייתה החזקה, "
        "כי סוכן הסיכונים שלילי בביטחון גבוה."
    )
    assert "risk_cap" not in said


@pytest.mark.unit
@pytest.mark.parametrize(
    ("score", "shown_score", "distance"),
    [
        (9.75, "+9.8", "5.2"),
        (-9.75, "-9.8", "5.2"),
        (14.96, "+14.96", "0.04"),
        (15.04, "+15.04", "0.04"),
        (14.999999, "+14.99", "0.01"),
        (15.06, "+15.1", "0.1"),
    ],
)
def test_the_distance_adds_up_with_the_score_and_the_limit_shown(
    score: float, shown_score: str, distance: str
) -> None:
    stored = _with_score(score)
    call = explain_call(
        action=stored["action"],
        score=stored["weighted_score"],
        analysts_reported=stored["agents_available"],
        risk_override_applied=False,
    )
    assert call is not None and shown_score in call.text
    assert _said(stored)["distance"].figures[0].display == distance


@pytest.mark.unit
def test_under_the_cap_a_hold_needs_the_limit_to_be_passed() -> None:
    distance = _said(_with_score(20, risk=("bearish", 80)))["distance"]
    assert distance.text.endswith(
        "הקריאה לפי הציון ומגבלת הסיכון הייתה משתנה למכירה רק אם הציון יעבור את הסף הזה."
    )


@pytest.mark.unit
@pytest.mark.parametrize("agent", ["moat\n", "Moat", "", "a b"])
def test_a_malformed_agent_id_gives_no_distance(agent: str) -> None:
    stored = _with_score(16)
    stored["agent_breakdown"][0]["agent"] = agent
    assert list(_said(stored)) == ["unavailable", "report"]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("report", "today", "text"),
    [
        ("2027-01-28", TODAY, "הדוח הבא צפוי בעוד 32 ימים, בתאריך 28.01.2027."),
        ("2026-12-30", TODAY, "הדוח הבא צפוי בעוד 3 ימים, בתאריך 30.12.2026."),
        ("2026-12-29", TODAY, "הדוח הבא צפוי בעוד יומיים, בתאריך 29.12.2026."),
        ("2026-12-28", TODAY, "הדוח הבא צפוי מחר, בתאריך 28.12.2026."),
        ("2026-12-27", TODAY, "הדוח הבא צפוי היום, בתאריך 27.12.2026."),
        ("2026-12-26", TODAY, "אין נתון על מועד הדוח הבא, כי התאריך שנשמר כבר עבר."),
        ("Unknown", TODAY, "אין נתון על מועד הדוח הבא, כי ספק הנתונים לא החזיר אותו."),
        (None, TODAY, "אין נתון על מועד הדוח הבא."),
    ],
)
def test_the_next_report(report: object, today: date, text: str) -> None:
    assert _said(_with_score(1), report, today)["report"].filled() == text


@pytest.mark.unit
@pytest.mark.parametrize(
    "changes",
    [
        {"agent_breakdown": None},
        {"agent_breakdown": []},
        {"agent_breakdown": ["x"]},
        {"agent_breakdown": [{"agent": "moat", "signal": "up", "confidence": 1, "weight": 1}]},
        {"weighted_score": 99.0},  # the rows don't add up to it
        {"weighted_score": None},
        {"action": "WAIT"},
        {"agents_available": None},
    ],
)
def test_a_result_that_cannot_be_recomputed_gives_no_distance(changes: dict) -> None:
    said = _said({**_with_score(9), **changes})
    assert list(said) == ["unavailable", "report"]
    assert said["unavailable"].tone == "no_data"


@pytest.mark.unit
def test_an_analyst_without_a_hebrew_name_is_a_figure() -> None:
    stored = _with_score(16)
    for row in stored["agent_breakdown"]:
        if row["agent"] == "financial_history":
            row["agent"] = "new_agent"
    sentence = _said(stored)["analysts_to_hold"]
    assert sentence.text.startswith("אם רק סוכן {name_new_agent} היה ניטרלי")
    assert sentence.figures[0].value == "new_agent"


@pytest.mark.unit
def test_every_variant_starts_in_hebrew_and_fills_every_slot() -> None:
    variants = [_with_score(s) for s in (-60, -16, -15, -9, 0, 9, 14.96, 15, 16, 60)]
    variants += [_with_score(30, risk=("bearish", 80)), {**_with_score(9), "action": "SELL"}]
    for stored in variants:
        for sentence in _said(stored).values():
            text = sentence.filled()
            assert "א" <= text[0] <= "ת", text
            assert "{" not in text and "--" not in text and "הכלל" not in text, text


@pytest.mark.unit
def test_without_a_recommendation() -> None:
    assert [s.id for s in change_mind({}, TODAY)] == ["change_mind.no_call", "change_mind.report"]


def _random_breakdowns(count: int = 2000) -> list[dict[str, Any]]:
    draw = random.Random(39)
    found = []
    for _ in range(count):
        analysts = {
            a: (draw.choice(["bullish", "bearish", "neutral"]), float(draw.randint(0, 100)))
            for a in draw.sample(list(WEIGHTS), draw.randint(4, len(WEIGHTS)))
        }
        found.append(recommendation(analysts))
    return found


def _at(score: float, rows: dict[str, dict[str, Any]]) -> str:
    return to_action(risk_capped(threshold_signal(score), 0.0, rows)[0])


@pytest.mark.unit
def test_every_stated_change_holds_in_the_scoring_code() -> None:
    changes = 0
    for stored in _random_breakdowns():
        breakdown = read_breakdown(stored)
        assert breakdown is not None
        rows = {
            r["agent"]: {"signal": r["signal"], "confidence": r["confidence"]}
            for r in stored["agent_breakdown"]
            if r["signal"] != "missing"
        }
        current = to_action(weighted_score(rows, WEIGHTS).base_signal)
        named = dict(changing_analysts(breakdown))
        for agent in rows:
            turned = {**rows, agent: {**rows[agent], "signal": "neutral"}}
            after = to_action(weighted_score(turned, WEIGHTS).base_signal)
            assert named.get(agent, current) == after
        changes += len(named)

        # Just past the stated distance the rule says the stated action; short of it, not
        score = stored["weighted_score"]
        for limit in nearest_limits(breakdown):
            step = 1 if limit.value > score else -1
            if limit.distance == 0:
                step = 1 if limit.value > 0 else -1
            past = score + step * (limit.distance + 1e-9)
            short = score + step * max(limit.distance - 1e-9, 0.0)
            assert limit.action != current
            assert limit.action in (_at(past, rows), _at(limit.value, rows))
            assert _at(short, rows) == current or limit.distance == 0
    assert changes > 100  # the draw really exercises the flips


@pytest.mark.unit
def test_several_analysts_under_the_cap_are_one_grammatical_sentence() -> None:
    held = recommendation(
        {
            "financial_history": ("bullish", 100),  # +20
            "valuation": ("bearish", 100),  # -20
            "moat": ("bearish", 100),  # -15
            "risk": ("bearish", 80),
        }
    )
    assert _said(held)["analysts_to_hold"].filled() == (
        "מספיק שאחד מהסוכנים האלה יהיה ניטרלי כדי שהקריאה לפי הציון ומגבלת הסיכון "
        "תשתנה להחזקה: הערכת השווי, היתרון התחרותי והסיכונים."
    )
