"""What would change the rule's action, checked against the scoring code (T-39)."""

import random
from datetime import date
from typing import Any

import pytest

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
    assert said["analyst.broad_analysis"].filled() == (
        "אם רק סוכן סקירת החברה היה ניטרלי, לפי הציון לבדו הקריאה הייתה משתנה להחזקה."
    )
    assert "analyst.financial_history" in said
    assert "decided_by" not in said
    assert "no_single_analyst" not in said


@pytest.mark.unit
def test_minus_sixteen() -> None:
    said = _said(_with_score(-16))
    assert said["distance"].filled().startswith("הציון רחוק 1.0 נקודות מהסף למכירה, -15.")
    assert "החזקה" in said["distance"].text
    assert "analyst.financial_history" in said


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
    assert said["analyst.risk"].text.endswith("הקריאה הייתה משתנה לקנייה.")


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
        "גם אם הציון יעבור את הסף לקנייה, +15, היא תחסום קנייה."
    )


@pytest.mark.unit
def test_three_analysts_are_too_little_data_and_nothing_else_is_said() -> None:
    stored = recommendation({a: ("bullish", 90) for a in ("moat", "risk", "valuation")})
    said = _said(stored)
    assert [(s.tone, s.text, s.figures) for s in said.values()] == [
        ("no_data", "יש מעט מדי נתונים לקריאה.", ())
    ]


@pytest.mark.unit
def test_no_single_analyst() -> None:
    said = _said(_with_score(60))
    assert said["no_single_analyst"].text == (
        "אף סוכן לבדו לא היה משנה את הקריאה שלפי הציון, גם אם היה ניטרלי."
    )
    assert not [k for k in said if k.startswith("analyst.")]


@pytest.mark.unit
def test_more_than_three_names_the_heaviest_and_counts() -> None:
    stored = recommendation(
        {
            "earnings": ("bullish", 100),  # +5
            "growth": ("bullish", 40),  # +4
            "moat": ("bullish", 30),  # +4.5
            "financial_history": ("bullish", 15),  # +3
        }
    )  # 16.5: each one alone takes it to 15 or below
    said = _said(stored)
    assert [k for k in said if k.startswith("analyst.")] == [
        "analyst.financial_history",
        "analyst.moat",
        "analyst.growth",
    ]
    assert (
        said["more_analysts"]
        .filled()
        .startswith("יש 4 סוכנים שכל אחד מהם לבדו היה משנה את הקריאה שלפי הציון. ")
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("report", "today", "text"),
    [
        ("2027-01-28", TODAY, "הדוח הבא צפוי בעוד 32 ימים, בתאריך 28.01.2027."),
        ("2026-12-29", TODAY, "הדוח הבא צפוי בעוד 2 ימים, בתאריך 29.12.2026."),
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
    sentence = _said(stored)["analyst.new_agent"]
    assert sentence.text.startswith("אם רק סוכן {name} היה ניטרלי")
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
