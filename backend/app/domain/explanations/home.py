"""
The home page's rows (ADR-0002 section 1), built when read from stored results only.

One stock's bad data costs that stock: its row comes back with `readable=False`.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, get_args

from app.domain.explanations import thresholds as limit
from app.domain.explanations.call import ReasonCode
from app.domain.explanations.change_mind import agent_names, read_breakdown
from app.domain.explanations.page import FUND_CALL, recommendation_call
from app.domain.explanations.questions import StoredResult, company_name
from app.domain.explanations.sentence import Figure, Sentence, number, shown, signed
from app.domain.explanations.stock import (
    NextReport,
    StockState,
    next_report,
    stock_state,
)
from app.domain.market_calendar import sessions_after
from app.domain.scoring import Action, weighted_score

logger = logging.getLogger(__name__)

# The agents whose stored figures a row shows; a row of theirs that isn't an object
# makes the stock unreadable
_READ = ("broad_analysis", "market_scanner", "earnings", "recommendation")
_NOT_ANALYSED = Sentence("home.not_analysed", None, None, "no_data", "המניה עוד לא נותחה.", ())

# {agent: (run_date, result_json)} as stored, before anything is assumed about it
StoredRows = Mapping[str, tuple[date, Any]]


@dataclass(frozen=True)
class DayChange:
    pct: float
    date: date


@dataclass(frozen=True)
class HomeStock:
    symbol: str
    readable: bool = True
    name: str | None = None
    state: StockState | None = None
    action: Action | None = None
    score: float | None = None
    confidence: float | None = None
    code: ReasonCode | None = None
    data_date: date | None = None
    sessions_since: int | None = None
    line: Sentence | None = None
    next_report: NextReport | None = None
    day_change: DayChange | None = None


def home_stock(symbol: str, rows: StoredRows, today: date) -> HomeStock:
    """The stock's row; never raises, so one stock can't fail the list."""
    try:
        return _stock(symbol, rows, today)
    except Exception:
        logger.exception("Stored results can't be read", extra={"symbol": symbol})
        return HomeStock(symbol, readable=False)


def _stock(symbol: str, rows: StoredRows, today: date) -> HomeStock:
    broken = [agent for agent in _READ if agent in rows and not isinstance(rows[agent][1], Mapping)]
    if broken:
        logger.warning(
            "Stored results aren't objects",
            extra={"symbol": symbol, "agents": broken},
        )
        return HomeStock(symbol, readable=False)

    stored = {agent: StoredResult(run_date, result) for agent, (run_date, result) in rows.items()}
    state = stock_state(stored)
    profile = stored.get("broad_analysis")
    name = company_name(profile.result, symbol) if profile else None
    report = None if state == "fund" else next_report(stored.get("earnings"), today)

    action: Action | None = None
    score = confidence = None
    code: ReasonCode | None = None
    data_date = max((s.data_date for s in stored.values()), default=None)
    if state == "company":
        recommendation = stored["recommendation"]
        result = recommendation.result
        data_date = recommendation.data_date
        action = next((a for a in get_args(Action) if a == result.get("action")), None)
        score = number(result.get("weighted_score"))
        confidence = number(result.get("confidence"))
        line = recommendation_call(recommendation, brief=True)
        suffix = line.id.rpartition(".")[2]
        code = next((c for c in get_args(ReasonCode) if c == suffix), None)
        if code == "rule":
            line = _pulls(recommendation) or line
    elif state == "fund":
        line = FUND_CALL
    elif state == "no_call":
        line = recommendation_call(None)
    else:
        line = _NOT_ANALYSED

    return HomeStock(
        symbol,
        name=name.display if name else None,
        state=state,
        action=action,
        score=score,
        confidence=confidence,
        code=code,
        data_date=data_date,
        sessions_since=None if data_date is None else sessions_after(data_date, today),
        line=line,
        next_report=report,
        day_change=_day_change(stored.get("market_scanner")),
    )


def _pulls(recommendation: StoredResult) -> Sentence | None:
    """
    The analyst that adds most to the score and the one that takes most off it. None
    when the stored analyst rows can't be read: then nothing is said about them.
    """
    breakdown = read_breakdown(recommendation.result)
    if breakdown is None:
        return None
    parts = weighted_score(breakdown.results, breakdown.weights).contributions

    texts: list[str] = []
    figures: list[Figure] = []
    for key, lead, pick, sign in (
        ("up", "הכי מוסיף לציון", max, 1),
        ("down", "הכי מוריד", min, -1),
    ):
        part = pick(parts, key=lambda c: c.contribution)
        figure = signed(key, part.contribution)
        # Judged as shown, so the line never names a figure below the limit
        if shown(figure) * sign < limit.HOME_PULL_FROM:
            continue
        (name,), extra = agent_names([part.agent])
        texts.append(f"{lead}: סוכן {name}, {{{key}}}.")
        figures += [*extra, figure]

    finding = "home.pulls" if texts else "home.no_pull"
    text = " ".join(texts) or "אף סוכן לא מושך בבירור לאף כיוון."
    return Sentence(
        finding, "recommendation", recommendation.data_date, "neutral", text, tuple(figures)
    )


def _day_change(scan: StoredResult | None) -> DayChange | None:
    metrics = scan.result.get("metrics") if scan else None
    pct = number(metrics.get("change_pct")) if isinstance(metrics, Mapping) else None
    return None if scan is None or pct is None else DayChange(pct, scan.data_date)
