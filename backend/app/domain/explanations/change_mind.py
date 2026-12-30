"""
"What would change our mind": how far the score is from a limit, which analysts would
change the rule's action on their own, and when the next report is.

"The rule" is the scoring code itself (app/domain/scoring.py): the limits and the risk
cap. It is run again on the stored breakdown, with its stored weights; nothing here
repeats the formula.
"""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Any, get_args

from app.domain.explanations.call import ACTION_WORDS, explain_call, shown_score
from app.domain.explanations.questions import AGENT_WORDS, Results, StoredResult
from app.domain.explanations.sentence import (
    Figure,
    Sentence,
    Tone,
    day,
    number,
    provider_text,
)
from app.domain.explanations.stock import NextReport, next_report
from app.domain.scoring import (
    BUY_THRESHOLD,
    MIN_ANALYSTS_FOR_CONVICTION,
    SELL_THRESHOLD,
    Action,
    risk_capped,
    threshold_signal,
    to_action,
    weighted_score,
)

QUESTION = "change_mind"
_SIGNALS = ("bullish", "bearish", "neutral")
_LIMIT_WORDS = {BUY_THRESHOLD: "הסף לקנייה", SELL_THRESHOLD: "הסף למכירה"}
_AGENT_ID = re.compile(r"[a-z_]+")


@dataclass(frozen=True)
class Breakdown:
    """The stored analyst rows, as the scoring code takes them."""

    results: dict[str, dict[str, Any]]  # only the analysts that reported
    weights: dict[str, float]

    def score(self) -> float:
        return weighted_score(self.results, self.weights).score

    def rule_action(self) -> Action:
        """What the rule says: the limits and the risk cap."""
        return to_action(weighted_score(self.results, self.weights).base_signal)

    def action_at(self, score: float) -> Action:
        """What the rule would say at another score, with these analysts."""
        return to_action(risk_capped(threshold_signal(score), 0.0, self.results)[0])

    def with_neutral(self, agent: str) -> "Breakdown":
        """The analyst still reported, and adds 0."""
        turned = {**self.results[agent], "signal": "neutral"}
        return Breakdown({**self.results, agent: turned}, self.weights)

    @property
    def cap_active(self) -> bool:
        return risk_capped("bullish", 100.0, self.results)[2]


def read_breakdown(result: Mapping[str, Any]) -> Breakdown | None:
    """None when the rows are missing, malformed or don't add up to the stored score."""
    rows = result.get("agent_breakdown")
    stored = number(result.get("weighted_score"))
    if not isinstance(rows, list) or not rows or stored is None:
        return None
    results: dict[str, dict[str, Any]] = {}
    weights: dict[str, float] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            return None
        agent, signal = row.get("agent"), row.get("signal")
        weight, confidence = number(row.get("weight")), number(row.get("confidence"))
        if not isinstance(agent, str) or not _AGENT_ID.fullmatch(agent) or weight is None:
            return None
        weights[agent] = weight
        if signal == "missing":
            continue
        if signal not in _SIGNALS or confidence is None:
            return None
        results[agent] = {"signal": signal, "confidence": confidence}
    breakdown = Breakdown(results, weights)
    return breakdown if math.isclose(breakdown.score(), stored, abs_tol=1e-6) else None


@dataclass(frozen=True)
class Limit:
    value: float  # +15 or -15
    distance: float
    action: Action  # what the rule says on the other side of it


def nearest_limits(breakdown: Breakdown) -> list[Limit]:
    """
    The limit nearest to the score among those that change the rule's action; both when
    they are equally near. A score exactly on a limit is a HOLD.
    """
    score, current = breakdown.score(), breakdown.rule_action()
    found = []
    for value, outward in ((BUY_THRESHOLD, math.inf), (SELL_THRESHOLD, -math.inf)):
        beyond = score > value if outward > 0 else score < value
        # Coming back ends on the limit itself; going out has to pass it
        across = breakdown.action_at(value if beyond else math.nextafter(value, outward))
        if across != current:
            found.append(Limit(value, abs(score - value), across))
    nearest = min((limit.distance for limit in found), default=0.0)
    return [limit for limit in found if math.isclose(limit.distance, nearest, abs_tol=1e-9)]


def changing_analysts(breakdown: Breakdown) -> list[tuple[str, Action]]:
    """Analysts that alone change the rule's action by turning neutral, heaviest first."""
    current = breakdown.rule_action()
    found = [
        (agent, action)
        for agent, result in breakdown.results.items()
        if result["signal"] != "neutral"
        and (action := breakdown.with_neutral(agent).rule_action()) != current
    ]
    return sorted(found, key=lambda item: -breakdown.weights[item[0]])


def change_mind(results: Results, today: date) -> list[Sentence]:
    """The question's sentences for a company. `today` counts the days to the report."""
    recommendation = results.get("recommendation")
    report = _report(results.get("earnings"), today)
    if recommendation is None:
        text = "אין עדיין קריאה, ולכן אין מה שישנה אותה."
        return [_say(None, "no_call", "no_data", text), report]

    stored = recommendation.result
    reported = number(stored.get("agents_available"))
    if reported is not None and reported < MIN_ANALYSTS_FOR_CONVICTION:
        return [
            _say(recommendation, "too_little_data", "no_data", "אין מספיק נתונים כדי לקבוע קריאה.")
        ]

    breakdown = read_breakdown(stored)
    call = explain_call(
        action=stored.get("action"),
        score=stored.get("weighted_score"),
        analysts_reported=int(reported or 0),
        risk_override_applied=stored.get("risk_override_applied") is True,
    )
    if breakdown is None or call is None or reported is None:
        text = "אין נתון על מה שהיה משנה את הקריאה, כי בתוצאה השמורה חסר פירוט הציון."
        return [_say(recommendation, "unavailable", "no_data", text), report]

    sentences = []
    action = next(a for a in get_args(Action) if a == stored.get("action"))
    # A call that isn't the rule's, even when it matches the score (a BUY the cap would hold)
    if call.code in ("risk_cap", "model") or action != breakdown.rule_action():
        sentences.append(_who_decided(recommendation, breakdown, call.code, action))
    sentences.append(_distance(recommendation, breakdown))
    # "The cap blocks a BUY" would be false beside a stored BUY
    if breakdown.cap_active and action != "BUY":
        sentences.append(_cap(recommendation, breakdown))
    sentences.extend(_analysts(recommendation, breakdown))
    sentences.append(report)
    return sentences


def _say(
    stored: StoredResult | None,
    finding: str,
    tone: Tone,
    text: str,
    *figures: Figure,
    agent: str = "recommendation",
) -> Sentence:
    data_date = stored.data_date if stored else None
    return Sentence(f"{QUESTION}.{finding}", agent, data_date, tone, text, figures)


def _basis(breakdown: Breakdown) -> str:
    """What the distance and the analysts are measured by, in the reader's words."""
    return "לפי הציון ומגבלת הסיכון" if breakdown.cap_active else "לפי הציון לבדו"


_CAP_REASON = "כי סוכן הסיכונים שלילי בביטחון גבוה"


def _who_decided(
    recommendation: StoredResult, breakdown: Breakdown, code: str, action: Action
) -> Sentence:
    capped = recommendation.result.get("risk_override_applied") is True
    about = "את הציון ואת מגבלת הסיכון" if breakdown.cap_active else "רק את הציון"
    scope = f"מה שכתוב כאן על המרחק ועל הסוכנים מתאר {about}."
    if code not in ("risk_cap", "model"):  # it matches the score, not the cap
        word = ACTION_WORDS[breakdown.rule_action()]
        text = (
            f"הקריאה הנוכחית לא תואמת את מגבלת הסיכון, שלפיה היא הייתה {word}, {_CAP_REASON}. "
            f"{scope}"
        )
        return _say(recommendation, "decided_by", "neutral", text)
    if code == "risk_cap":
        who = "קבעה מגבלת הסיכון, ולא הציון"
    elif capped and action == "HOLD":  # as call.py: the stored result can't tell them apart
        who = "קבעו מגבלת הסיכון או המודל, ולא הציון"
    else:
        who = "קבע המודל, ולא הציון"
    text = f"את הקריאה הנוכחית {who}. {scope}"
    return _say(recommendation, "decided_by", "neutral", text)


def _cap(recommendation: StoredResult, breakdown: Breakdown) -> Sentence:
    limit = _limit("limit", BUY_THRESHOLD)
    if breakdown.score() > BUY_THRESHOLD:
        text = f"לפי הציון לבדו הקריאה הייתה קנייה, אבל מגבלת הסיכון חוסמת אותה, {_CAP_REASON}."
        return _say(recommendation, "risk_cap", "neutral", text)
    text = (
        f"מגבלת הסיכון פעילה, {_CAP_REASON}. "
        "כל עוד זה המצב, המגבלה חוסמת קנייה, "
        f"גם אם הציון יעבור את {_LIMIT_WORDS[BUY_THRESHOLD]}, {{limit}}."
    )
    return _say(recommendation, "risk_cap", "neutral", text, limit)


def _points(distance: float, limit: float, score: float) -> Figure:
    """
    The gap between the limit and the score as the page shows it, so the three figures
    add up. A score off a limit never shows on it, so the gap never shows as zero.
    """
    gap = abs(Decimal(int(limit)) - Decimal(shown_score(score)))
    return Figure("distance", distance, str(gap), "נקודות")


def _limit(key: str, value: float) -> Figure:
    return Figure(key, value, f"{value:+.0f}")


def _distance(recommendation: StoredResult, breakdown: Breakdown) -> Sentence:
    limits = nearest_limits(breakdown)
    current = breakdown.rule_action()
    first = limits[0]
    score = number(recommendation.result.get("weighted_score")) or 0.0
    points = _points(first.distance, first.value, score)
    if len(limits) == 2:
        text = (
            f"הציון רחוק {{distance}} {points.unit} משני הספים: "
            f"{_LIMIT_WORDS[BUY_THRESHOLD]}, {{buy}}, ו{_LIMIT_WORDS[SELL_THRESHOLD]}, {{sell}}. "
            f"רק מעבר לאחד מהם הקריאה {_basis(breakdown)} הייתה משתנה, לקנייה או למכירה."
        )
        figures = (points, _limit("buy", BUY_THRESHOLD), _limit("sell", SELL_THRESHOLD))
        return _say(recommendation, "distance", "neutral", text, *figures)

    word = ACTION_WORDS[first.action]
    limit = _limit("limit", first.value)
    name = _LIMIT_WORDS[first.value]
    basis = _basis(breakdown)
    if first.distance == 0:
        text = (
            f"הציון נמצא בדיוק על {name}, {{limit}}. כאן הקריאה {basis} היא עדיין "
            f"{ACTION_WORDS[current]}, וכל צעד מעבר לסף היה משנה אותה ל{word}."
        )
        return _say(recommendation, "distance", "neutral", text, limit)
    if current != "HOLD":
        then = f"אם הציון היה מגיע לסף הזה, הקריאה {basis} הייתה משתנה ל{word}."
    elif breakdown.cap_active:
        then = f"הקריאה {basis} הייתה משתנה ל{word} רק אם הציון יעבור את הסף הזה."
    else:
        then = f"רק מעבר לסף הזה הקריאה {basis} הייתה משתנה ל{word}."
    text = f"הציון רחוק {{distance}} {points.unit} מ{name}, {{limit}}. {then}"
    return _say(recommendation, "distance", "neutral", text, points, limit)


def _analysts(recommendation: StoredResult, breakdown: Breakdown) -> list[Sentence]:
    """Every analyst that alone changes the call: one sentence per action it leads to."""
    basis = _basis(breakdown)
    by_action: dict[Action, list[str]] = {}
    for agent, action in changing_analysts(breakdown):  # heaviest first
        by_action.setdefault(action, []).append(agent)
    if not by_action:
        source = "הציון ומגבלת הסיכון" if breakdown.cap_active else "הציון"
        text = f"גם אם אחד הסוכנים היה הופך לניטרלי, הקריאה שלפי {source} לא הייתה משתנה."
        return [_say(recommendation, "no_single_analyst", "neutral", text)]
    sentences = []
    for action, agents in by_action.items():
        names, figures = agent_names(agents)
        change = f"{basis} הקריאה הייתה משתנה ל{ACTION_WORDS[action]}"
        text = (
            f"אם רק סוכן {names[0]} היה ניטרלי, {change}."
            if len(names) == 1
            else (
                f"מספיק שאחד מהסוכנים האלה יהיה ניטרלי כדי שהקריאה {basis} "
                f"תשתנה ל{ACTION_WORDS[action]}: {_listed(names)}."
            )
        )
        finding = f"analysts_to_{action.lower()}"
        sentences.append(_say(recommendation, finding, "neutral", text, *figures))
    return sentences


def agent_names(agents: list[str]) -> tuple[list[str], list[Figure]]:
    """Hebrew names; an agent without one stays a figure, set left to right."""
    names, figures = [], []
    for agent in agents:
        words = AGENT_WORDS.get(agent)
        if words is None and (figure := provider_text(f"name_{agent}", agent)):
            figures.append(figure)
            words = f"{{{figure.key}}}"
        names.append(words or agent)
    return names, figures


def _listed(names: list[str]) -> str:
    """ "א, ב וג"; before a slot the "and" takes a hyphen."""
    and_ = "ו-" if names[-1].startswith("{") else "ו"
    return f"{', '.join(names[:-1])} {and_}{names[-1]}"


def _report(earnings: StoredResult | None, today: date) -> Sentence:
    found = next_report(earnings, today)
    # Dated by the day the report date was read, not the day of the analysis
    return replace(_report_words(earnings, found), data_date=found.read_on)


def _report_words(earnings: StoredResult | None, found: NextReport) -> Sentence:
    report, days = found.date, found.days_left
    if report is None or days is None:
        if found.missing == "passed":
            text = "אין נתון על מועד הדוח הבא, כי התאריך שנשמר כבר עבר."
        # As the "now" question words it: a stored "Unknown" is the provider's silence
        elif earnings is not None and earnings.result.get("next_earnings") == "Unknown":
            text = "אין נתון על מועד הדוח הבא, כי ספק הנתונים לא החזיר אותו."
        else:
            text = "אין נתון על מועד הדוח הבא."
        return _say(earnings, "report", "no_data", text, agent="earnings")
    on = day("date", report)
    if days <= 2:  # Hebrew has a word for each of these
        when = ("היום", "מחר", "בעוד יומיים")[days]
        text = f"הדוח הבא צפוי {when}, בתאריך {{date}}."
        return _say(earnings, "report", "neutral", text, on, agent="earnings")
    left = Figure("days", days, str(days), "ימים")
    text = f"הדוח הבא צפוי בעוד {{days}} {left.unit}, בתאריך {{date}}."
    return _say(earnings, "report", "neutral", text, left, on, agent="earnings")
