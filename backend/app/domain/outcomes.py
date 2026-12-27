"""
Forward returns of a stored decision — pure functions, no I/O.

A decision dated D (the pipeline's market date) is scored as a position entered at
the first close *after* D and held `horizon` trading sessions of the stock. Not D's
own close: a manual run can happen intraday, before that close was known. The
benchmark is valued at its last close on or before the stock's entry and exit
sessions, so both returns span the same dates even when the calendars differ.

A window is scored only once it has fully traded; until then the outcome is
pending, never a partial return.

A call is right when the alpha points its way: bullish needs alpha > 0, bearish
alpha < 0, and neutral (HOLD) an alpha within a band that widens with the horizon.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

import pandas as pd

from app.domain.market_calendar import session_number

# Trading sessions held: about one week, one month and one quarter
HORIZONS: tuple[int, ...] = (5, 20, 60)
# The horizon lessons and track records are judged on (about a month)
REVIEW_HORIZON = 20
# A HOLD is right when |alpha| stays within this over REVIEW_HORIZON sessions
HOLD_BAND = 0.02

OutcomeStatus = Literal["pending", "settled", "unavailable"]
Missing = Literal["stock", "benchmark"]


@dataclass(frozen=True)
class ForwardReturn:
    entry_date: date
    exit_date: date
    entry_price: float
    exit_price: float
    raw_return: float
    benchmark_return: float

    @property
    def alpha(self) -> float:
        return self.raw_return - self.benchmark_return


@dataclass(frozen=True)
class Scored:
    """A forward return, or which series has not traded through the window yet."""

    outcome: ForwardReturn | None
    missing: Missing | None = None


def daily_closes(closes: pd.Series) -> pd.Series:
    """
    Closes keyed by the calendar day of their session, sorted, one per day.

    Yahoo stamps a daily bar at midnight in its exchange's time zone, so two series
    meet on their dates, not their instants. A missing or non-positive close is no
    price at all and is dropped.
    """
    closes = pd.to_numeric(closes, errors="coerce").dropna()
    closes = closes[closes > 0]
    index = pd.DatetimeIndex(closes.index)
    if index.tz is not None:
        index = index.tz_localize(None)
    closes = closes.set_axis(index.normalize())
    return closes[~closes.index.duplicated(keep="last")].sort_index()


def window_end(decision_date: date, horizon: int) -> date:
    """
    The calendar day by which a `horizon`-session window has surely traded: about
    7 calendar days per 5 sessions, plus a week for holidays. Past it, a window that
    is still incomplete points at missing data, not at a window still running.
    """
    return decision_date + timedelta(days=round((horizon + 1) * 7 / 5) + 7)


def score(stock: pd.Series, benchmark: pd.Series, decision_date: date, horizon: int) -> Scored:
    """Forward return over `horizon` sessions after `decision_date`, against the benchmark."""
    if horizon < 1:
        raise ValueError(f"horizon must be at least one session, got {horizon}")
    closes = daily_closes(stock)
    after = closes[closes.index > pd.Timestamp(decision_date)]
    if len(after) <= horizon:
        return Scored(None, "stock")
    entry_at, exit_at = after.index[0], after.index[horizon]

    bench = daily_closes(benchmark)
    # It needs a close on or before entry, and must have traded through the exit
    if bench.empty or bench.index[0] > entry_at or bench.index[-1] < exit_at:
        return Scored(None, "benchmark")

    entry, exit_ = float(after.iloc[0]), float(after.iloc[horizon])
    bench_entry, bench_exit = float(bench.asof(entry_at)), float(bench.asof(exit_at))
    return Scored(
        ForwardReturn(
            entry_date=entry_at.date(),
            exit_date=exit_at.date(),
            entry_price=entry,
            exit_price=exit_,
            raw_return=(exit_ - entry) / entry,
            benchmark_return=(bench_exit - bench_entry) / bench_entry,
        )
    )


def hold_band(horizon: int) -> float:
    """The neutral band at `horizon` sessions: returns spread with the square root of time."""
    return HOLD_BAND * math.sqrt(horizon / REVIEW_HORIZON)


def is_hit(signal: str, alpha: float, horizon: int) -> bool:
    if signal == "bullish":
        return alpha > 0
    if signal == "bearish":
        return alpha < 0
    return abs(alpha) <= hold_band(horizon)


def captured_alpha(signal: str, alpha: float) -> float:
    """What following the call earned against the benchmark: long, short, or out (0)."""
    if signal == "bullish":
        return alpha
    if signal == "bearish":
        return -alpha
    return 0.0


@dataclass(frozen=True)
class SettledCall:
    """An agent's stored call on a symbol, with the settled outcome that followed it."""

    symbol: str
    decision_date: date
    exit_date: date
    horizon: int
    benchmark: str
    signal: str
    confidence: float
    reasoning: str
    raw_return: float
    alpha: float

    @property
    def hit(self) -> bool:
        return is_hit(self.signal, self.alpha, self.horizon)


@dataclass(frozen=True)
class Lesson:
    """What the outcome review concluded about one settled call."""

    symbol: str
    decision_date: date
    signal: str
    alpha: float
    text: str


@dataclass(frozen=True)
class TrackRecord:
    """Settled calls of one agent on one symbol, plus lessons, as of a date."""

    horizon: int
    benchmark: str
    calls: Sequence[SettledCall]
    lessons: Sequence[Lesson]

    @property
    def hits(self) -> int:
        return sum(1 for c in self.calls if c.hit)

    @property
    def mean_captured_alpha(self) -> float | None:
        if not self.calls:
            return None
        return sum(captured_alpha(c.signal, c.alpha) for c in self.calls) / len(self.calls)


# ------------------------------------------------------------------ track records
# Confidence buckets for calibration: a well-calibrated agent is right more often
# in its higher buckets
CONFIDENCE_BUCKETS: tuple[tuple[str, float, float], ...] = (
    ("0-40", 0.0, 40.0),
    ("40-60", 40.0, 60.0),
    ("60-80", 60.0, 80.0),
    ("80-100", 80.0, 100.01),
)
_SIGNAL_ORDER = ("bullish", "neutral", "bearish")


@dataclass(frozen=True)
class TrackStats:
    """Hits and alpha captured over a set of settled calls."""

    calls: int
    hits: int
    mean_alpha_captured: float | None

    @property
    def hit_rate(self) -> float | None:
        return self.hits / self.calls if self.calls else None


@dataclass(frozen=True)
class AgentTrack:
    agent: str
    overall: TrackStats
    by_signal: dict[str, TrackStats]
    by_confidence: dict[str, TrackStats]
    # Calls that changed the signal on their symbol: a result reused for weeks repeats
    # one decision every day, so `overall.calls` overstates how much evidence there is
    decisions: int = 0


def track_stats(calls: Sequence[SettledCall]) -> TrackStats:
    record = TrackRecord(calls[0].horizon if calls else REVIEW_HORIZON, "", calls, ())
    return TrackStats(len(calls), record.hits, record.mean_captured_alpha)


def confidence_bucket(confidence: float) -> str:
    for label, low, high in CONFIDENCE_BUCKETS:
        if low <= confidence < high:
            return label
    return CONFIDENCE_BUCKETS[-1][0]


def decisions(calls: Sequence[SettledCall]) -> int:
    """Calls whose signal differs from the previous call on the same symbol."""
    previous: dict[str, str] = {}
    changed = 0
    for call in sorted(calls, key=lambda c: (c.symbol, c.decision_date)):
        if previous.get(call.symbol) != call.signal:
            changed += 1
        previous[call.symbol] = call.signal
    return changed


def _by_agent(calls: Sequence[tuple[str, SettledCall]]) -> list[tuple[str, list[SettledCall]]]:
    """Each agent's calls, the recommendation first, then by name."""
    by_agent: dict[str, list[SettledCall]] = {}
    for agent, call in calls:
        by_agent.setdefault(agent, []).append(call)
    return sorted(by_agent.items(), key=lambda item: (item[0] != "recommendation", item[0]))


def _by_signal(calls: Sequence[SettledCall]) -> dict[str, list[SettledCall]]:
    groups = {s: [c for c in calls if c.signal == s] for s in _SIGNAL_ORDER}
    return {key: own for key, own in groups.items() if own}


def _by_confidence(calls: Sequence[SettledCall]) -> dict[str, list[SettledCall]]:
    groups = {
        label: [c for c in calls if confidence_bucket(c.confidence) == label]
        for label, _, _ in CONFIDENCE_BUCKETS
    }
    return {key: own for key, own in groups.items() if own}


def agent_tracks(calls: Sequence[tuple[str, SettledCall]]) -> list[AgentTrack]:
    """Per agent: overall, per signal and per confidence bucket. Recommendation first."""
    return [
        AgentTrack(
            agent=agent,
            overall=track_stats(own),
            by_signal={s: track_stats(c) for s, c in _by_signal(own).items()},
            by_confidence={b: track_stats(c) for b, c in _by_confidence(own).items()},
            decisions=decisions(own),
        )
        for agent, own in _by_agent(calls)
    ]


# ------------------------------------------------------------------ evidence
# What the API and the pages show. A daily run repeats one judgement over windows that
# overlap, so only independent calls are evidence (docs/plans/verification-lab.md).
# The CLI reports, the backtest and the prompts still count every daily row above.
MIN_INDEPENDENT_CALLS = 30
MIN_MARKET_PERIODS = 8
MARKET_PERIODS_START = date(2026, 11, 3)


@dataclass(frozen=True)
class Evidence:
    """A group of settled calls; rates exist only with enough independent ones."""

    daily_rows: int
    calls: int  # independent calls
    hits: int  # of the independent calls
    periods: int  # market periods the independent calls cover
    hit_rate: float | None
    mean_alpha_captured: float | None


@dataclass(frozen=True)
class AgentEvidence:
    agent: str
    overall: Evidence
    by_signal: dict[str, Evidence]
    by_confidence: dict[str, Evidence]


def independent_calls(calls: Sequence[SettledCall]) -> list[SettledCall]:
    """
    One agent's calls at one horizon that don't share a window: per symbol by date, the
    first one, then each next one decided on or after the last counted call's exit.
    A signal that flips inside an open window is not counted either.
    """
    open_until: dict[str, date] = {}
    counted = []
    for call in sorted(calls, key=lambda c: (c.symbol, c.decision_date)):
        if call.symbol not in open_until or call.decision_date >= open_until[call.symbol]:
            counted.append(call)
            open_until[call.symbol] = call.exit_date
    return counted


def market_period(decision_date: date, horizon: int) -> int:
    """Which block of `horizon` sessions, counted from MARKET_PERIODS_START, a call is in."""
    return session_number(decision_date, MARKET_PERIODS_START) // horizon


def evidence(rows: Sequence[SettledCall], counted: Sequence[SettledCall]) -> Evidence:
    """`counted`: the independent calls among `rows`."""
    hits = sum(1 for c in counted if c.hit)
    periods = len({market_period(c.decision_date, c.horizon) for c in counted})
    enough = len(counted) >= MIN_INDEPENDENT_CALLS and periods >= MIN_MARKET_PERIODS
    captured = [captured_alpha(c.signal, c.alpha) for c in counted] if enough else []
    return Evidence(
        daily_rows=len(rows),
        calls=len(counted),
        hits=hits,
        periods=periods,
        hit_rate=hits / len(counted) if enough else None,
        mean_alpha_captured=sum(captured) / len(captured) if captured else None,
    )


def agent_evidence(calls: Sequence[tuple[str, SettledCall]]) -> list[AgentEvidence]:
    """
    Per agent: overall, per signal and per confidence bucket. Independence is decided
    over all of an agent's calls, so a group never counts a call the whole didn't.
    """
    result = []
    for agent, own in _by_agent(calls):
        counted = independent_calls(own)
        signals, buckets = _by_signal(counted), _by_confidence(counted)
        result.append(
            AgentEvidence(
                agent=agent,
                overall=evidence(own, counted),
                by_signal={k: evidence(r, signals.get(k, [])) for k, r in _by_signal(own).items()},
                by_confidence={
                    k: evidence(r, buckets.get(k, [])) for k, r in _by_confidence(own).items()
                },
            )
        )
    return result
