"""
Why the call differs from what the score alone says (or that it doesn't).

Computed when a recommendation is read, so stored results get it too. Nothing here
changes a call: the model (and the risk cap) decided it, this only names why. Each
reason code has one sentence function.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, get_args

from app.domain.explanations.sentence import Figure, Sentence, number, whole
from app.domain.scoring import (
    BUY_THRESHOLD,
    MIN_ANALYSTS_FOR_CONVICTION,
    SELL_THRESHOLD,
    Action,
    threshold_signal,
    to_action,
)

ReasonCode = Literal["thin_evidence", "rule", "risk_cap", "model"]

ACTION_WORDS: dict[Action, str] = {"BUY": "קנייה", "HOLD": "החזקה", "SELL": "מכירה"}


@dataclass(frozen=True)
class CallExplanation:
    code: ReasonCode
    score_action: Action  # what the score alone gives
    against_score: bool  # a SELL on a score above 0, or a BUY on one below 0
    analysts_reported: int
    text: str  # for "model" it ends with ":" and the stored reasoning follows it


@dataclass(frozen=True)
class _Facts:
    code: ReasonCode
    action: Action
    score: float
    score_action: Action
    against_score: bool
    analysts_reported: int
    reasoning_replaced: bool
    risk_override_applied: bool


def explain_call(
    *,
    action: object,
    score: object,
    analysts_reported: int,
    risk_override_applied: bool,
    reasoning_replaced: bool = False,
) -> CallExplanation | None:
    """
    None when the stored result has no score or an unknown action: there is nothing to
    compare. The first matching code wins.
    """
    facts = _facts(action, score, analysts_reported, risk_override_applied, reasoning_replaced)
    if facts is None:
        return None
    return CallExplanation(
        facts.code,
        facts.score_action,
        facts.against_score,
        analysts_reported,
        _sentence(facts, None).filled(),
    )


def call_sentence(
    *,
    action: object,
    score: object,
    analysts_reported: int,
    risk_override_applied: bool,
    reasoning_replaced: bool,
    data_date: date,
    brief: bool = False,
) -> Sentence | None:
    """
    The same explanation with its figures apart, for /explanations. `brief` is for a line
    that stands without the model's stored reasoning (the home page): it differs only
    for the "model" code, and takes another id.
    """
    facts = _facts(action, score, analysts_reported, risk_override_applied, reasoning_replaced)
    return None if facts is None else _sentence(facts, data_date, brief)


def _facts(
    action: object,
    score: object,
    analysts_reported: int,
    risk_override_applied: bool,
    reasoning_replaced: bool,
) -> _Facts | None:
    known = next((a for a in get_args(Action) if a == action), None)
    score = number(score)
    if known is None or score is None:
        return None

    score_action = to_action(threshold_signal(score))
    code: ReasonCode
    if analysts_reported < MIN_ANALYSTS_FOR_CONVICTION:
        code = "thin_evidence"
    elif known == score_action:
        code = "rule"
    elif risk_override_applied and known == "HOLD" and score_action == "BUY":
        # The cap only holds back a BUY: against a SELL score, HOLD was the model's choice
        code = "risk_cap"
    else:
        code = "model"

    # A score that prints as 0.0 has no direction to go against (float residue)
    side = 0.0 if _rounded(score) == 0 else score
    against = (known == "SELL" and side > 0) or (known == "BUY" and side < 0)
    return _Facts(
        code,
        known,
        score,
        score_action,
        against,
        analysts_reported,
        reasoning_replaced,
        risk_override_applied,
    )


def _rounded(score: float, step: str = "0.1") -> Decimal:
    """Rounded as the dashboard's toFixed does (9.25 → 9.3)."""
    return Decimal(score).quantize(Decimal(step), rounding=ROUND_HALF_UP)


def shown_score(score: float) -> str:
    """
    One decimal with a sign; zero has none. A score that would print as a limit it isn't
    on gets two decimals, kept on its own side of the limit (15.04 is a BUY, 15.0 isn't).
    """
    rounded = _rounded(score)
    if rounded == 0:
        return "0.0"
    for limit in (BUY_THRESHOLD, SELL_THRESHOLD):
        if rounded == Decimal(limit) and score != limit:
            rounded = _rounded(score, "0.01")
            if rounded == Decimal(limit):
                rounded += Decimal("0.01").copy_sign(Decimal(score) - Decimal(limit))
    return f"{rounded:+}"


def _sentence(facts: _Facts, data_date: date | None, brief: bool = False) -> Sentence:
    if brief and facts.code == "model":
        finding, (body, extra) = "home.model", (_model_choice(facts), ())
    else:
        finding, (body, extra) = f"call.{facts.code}", _SENTENCES[facts.code](facts)
    opening = f"לפי הציון לבדו, שהוא {{score}}, הקריאה היא {ACTION_WORDS[facts.score_action]}."
    if facts.against_score:
        opening += " הקריאה בפועל הולכת נגד כיוון הציון."
    return Sentence(
        finding,
        "recommendation",
        data_date,
        "neutral",  # a call is never good or bad (docs/DESIGN.md decision 5)
        f"{opening} {body}",
        (Figure("score", facts.score, shown_score(facts.score)), *extra),
    )


_Body = tuple[str, tuple[Figure, ...]]


def _thin_evidence(f: _Facts) -> _Body:
    figures: tuple[Figure, ...] = (whole("needed", MIN_ANALYSTS_FOR_CONVICTION),)
    if f.analysts_reported == 0:
        reported = "אף סוכן לא דיווח"
    elif f.analysts_reported == 1:
        reported = "רק סוכן אחד דיווח"
    else:
        reported = "רק {reported} סוכנים דיווחו"
        figures = (whole("reported", f.analysts_reported), *figures)
    text = f"{reported}, וזה מעט מדי כדי להסתמך על התוצאה. " "לקריאה נדרשים לפחות {needed} סוכנים."
    if f.action != f.score_action:
        text += f" הקריאה בפועל היא {ACTION_WORDS[f.action]}."
    return text, figures


def _rule(f: _Facts) -> _Body:
    return "זו גם הקריאה בפועל.", ()


def _risk_cap(f: _Facts) -> _Body:
    return (
        "הקריאה בפועל היא החזקה, כי הסוכן שבודק סיכונים נתן סימן שלילי בביטחון גבוה.",
        (),
    )


def _capped_or_chosen(f: _Facts) -> bool:
    # With the cap on, a HOLD against a SELL score may be the model's own or a capped BUY;
    # the stored result can't tell them apart
    return f.risk_override_applied and f.action == "HOLD"


def _model_choice(f: _Facts) -> str:
    """That the call isn't the score's, without the reason."""
    if _capped_or_chosen(f):
        return "הקריאה נשארה החזקה, בגלל מגבלת הסיכון או בהחלטת המודל."
    return f"המודל בחר בקריאת {ACTION_WORDS[f.action]}."


def _model(f: _Facts) -> _Body:
    if _capped_or_chosen(f):
        stored = (
            "הנימוק השמור לא עבר את בדיקת התקינות, ובמקומו מופיע הטקסט הזה"
            if f.reasoning_replaced
            else "זה הנימוק השמור"
        )
        return f"{_model_choice(f)} {stored}:", ()
    # A reason that failed the compliance review was replaced, so it isn't the model's
    reason = (
        "הנימוק שלו לא עבר את בדיקת התקינות, ובמקומו מופיע הטקסט הזה"
        if f.reasoning_replaced
        else "זה הנימוק שלו"
    )
    return f"{_model_choice(f)} {reason}:", ()


_SENTENCES: dict[ReasonCode, Callable[[_Facts], _Body]] = {
    "thin_evidence": _thin_evidence,
    "rule": _rule,
    "risk_cap": _risk_cap,
    "model": _model,
}
