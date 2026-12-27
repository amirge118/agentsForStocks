"""
Why the call differs from what the score alone says (or that it doesn't).

Computed when a recommendation is read, so stored results get it too. Nothing here
changes a call: the model (and the risk cap) decided it, this only names why. Each
reason code has one sentence function, which is what a translation replaces.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, get_args

from app.domain.scoring import (
    BUY_THRESHOLD,
    MIN_ANALYSTS_FOR_CONVICTION,
    SELL_THRESHOLD,
    Action,
    threshold_signal,
    to_action,
)

ReasonCode = Literal["thin_evidence", "rule", "risk_cap", "model"]


@dataclass(frozen=True)
class CallExplanation:
    code: ReasonCode
    score_action: Action  # what the score alone gives
    against_score: bool  # a SELL on a score above 0, or a BUY on one below 0
    analysts_reported: int
    text: str  # for "model" it ends with ":" and the stored reasoning follows it


@dataclass(frozen=True)
class _Facts:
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
    known = next((a for a in get_args(Action) if a == action), None)
    if known is None or isinstance(score, bool) or not isinstance(score, int | float):
        return None
    if not math.isfinite(score):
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
    facts = _Facts(
        known,
        score,
        score_action,
        against,
        analysts_reported,
        reasoning_replaced,
        risk_override_applied,
    )
    return CallExplanation(code, score_action, against, analysts_reported, _SENTENCES[code](facts))


def _rounded(score: float, step: str = "0.1") -> Decimal:
    """Rounded as the dashboard's toFixed does (9.25 → 9.3)."""
    return Decimal(score).quantize(Decimal(step), rounding=ROUND_HALF_UP)


def _signed(score: float) -> str:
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


def _opening(f: _Facts) -> str:
    opening = f"The score alone says {f.score_action} ({_signed(f.score)})."
    if f.against_score:
        opening += " The call goes against the direction of the score."
    return opening


def _thin_evidence(f: _Facts) -> str:
    analysts = "analyst" if f.analysts_reported == 1 else "analysts"
    return (
        f"{_opening(f)} Only {f.analysts_reported} {analysts} reported, too few to rely on it: "
        f"a call needs at least {MIN_ANALYSTS_FOR_CONVICTION}."
    )


def _rule(f: _Facts) -> str:
    return f"{_opening(f)} The call follows it."


def _risk_cap(f: _Facts) -> str:
    return (
        f"{_opening(f)} The call is HOLD because the risk analyst is bearish with high confidence."
    )


def _model(f: _Facts) -> str:
    # With the cap on, a HOLD against a SELL score may be the model's own or a capped BUY;
    # the stored result can't tell them apart
    if f.risk_override_applied and f.action == "HOLD":
        stored = "the stored reason"
        if f.reasoning_replaced:
            stored = "the stored reason failed the compliance review and was replaced with"
        return f"{_opening(f)} The call was held at HOLD by the risk cap or by the model; {stored}:"
    # A reason that failed the compliance review was replaced, so it isn't the model's
    reason = (
        "its reason failed the compliance review and was replaced with"
        if f.reasoning_replaced
        else "the reason it gave"
    )
    return f"{_opening(f)} The model chose {f.action}; {reason}:"


_SENTENCES: dict[ReasonCode, Callable[[_Facts], str]] = {
    "thin_evidence": _thin_evidence,
    "rule": _rule,
    "risk_cap": _risk_cap,
    "model": _model,
}
