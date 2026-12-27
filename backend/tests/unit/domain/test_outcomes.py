from datetime import date, timedelta

import pandas as pd
import pytest

from app.domain.market_calendar import session_number
from app.domain.outcomes import (
    MARKET_PERIODS_START,
    SettledCall,
    TrackRecord,
    TrackStats,
    agent_evidence,
    agent_tracks,
    captured_alpha,
    confidence_bucket,
    daily_closes,
    evidence,
    hold_band,
    independent_calls,
    is_hit,
    market_period,
    score,
    window_end,
)


def closes(start: str, values: list[float], tz: str | None = "America/New_York") -> pd.Series:
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values), tz=tz))


# Mon 2026-10-05 … : decision on Mon, entry Tue
STOCK = closes("2026-10-05", [100, 101, 102, 103, 104, 105, 106, 107])
BENCH = closes("2026-10-05", [50, 50, 50.5, 50.5, 51, 51, 51.5, 51.5])


@pytest.mark.unit
def test_entry_is_first_close_after_the_decision_day() -> None:
    scored = score(STOCK, BENCH, date(2026, 10, 5), horizon=5)
    o = scored.outcome
    assert o is not None and scored.missing is None
    assert (o.entry_date, o.exit_date) == (date(2026, 10, 6), date(2026, 10, 13))
    assert (o.entry_price, o.exit_price) == (101, 106)
    assert o.raw_return == pytest.approx(5 / 101)
    assert o.benchmark_return == pytest.approx(1.5 / 50)
    assert o.alpha == pytest.approx(5 / 101 - 1.5 / 50)


@pytest.mark.unit
def test_partial_window_is_pending_not_a_partial_return() -> None:
    # 7 sessions after the decision: a 7-session window needs an 8th
    assert score(STOCK, BENCH, date(2026, 10, 5), horizon=7).missing == "stock"
    assert score(STOCK, BENCH, date(2026, 10, 5), horizon=6).outcome is not None


@pytest.mark.unit
def test_weekend_decision_enters_on_monday() -> None:
    o = score(STOCK, BENCH, date(2026, 10, 10), horizon=2).outcome  # a Saturday
    assert o is not None and o.entry_date == date(2026, 10, 12)


@pytest.mark.unit
def test_benchmark_must_cover_entry_and_exit() -> None:
    short = BENCH.iloc[:5]  # stops before the exit
    assert score(STOCK, short, date(2026, 10, 5), horizon=5).missing == "benchmark"
    late = BENCH.iloc[3:]  # starts after the entry
    assert score(STOCK, late, date(2026, 10, 5), horizon=2).missing == "benchmark"
    assert score(STOCK, pd.Series(dtype=float), date(2026, 10, 5), 1).missing == "benchmark"


@pytest.mark.unit
def test_benchmark_holiday_uses_its_last_close() -> None:
    # Benchmark has no bar on the stock's exit day: valued at the close before it
    bench = BENCH.drop(BENCH.index[6])
    o = score(STOCK, bench, date(2026, 10, 5), horizon=5).outcome  # exit 2026-10-13
    assert o is not None and o.benchmark_return == pytest.approx((51 - 50) / 50)


@pytest.mark.unit
def test_calendars_meet_on_dates_not_instants() -> None:
    # A UTC-stamped series and a New York one: same sessions, different instants
    stock = closes("2026-10-05", [10, 11, 12, 13], tz="UTC")
    o = score(stock, BENCH, date(2026, 10, 5), horizon=2).outcome
    assert o is not None and o.benchmark_return == pytest.approx(0.5 / 50)


@pytest.mark.unit
def test_missing_and_bad_closes_are_dropped() -> None:
    raw = closes("2026-10-05", [100, float("nan"), 0, -1, 104])
    clean = daily_closes(raw)
    assert list(clean) == [100, 104]
    assert clean.index.tz is None
    assert daily_closes(pd.Series(dtype=float)).empty


@pytest.mark.unit
def test_duplicate_days_keep_the_last_bar() -> None:
    index = pd.DatetimeIndex(["2026-10-06 00:00", "2026-10-05 00:00", "2026-10-06 16:00"])
    clean = daily_closes(pd.Series([1.0, 2.0, 3.0], index=index))
    assert list(clean) == [2.0, 3.0]


@pytest.mark.unit
def test_window_end_leaves_room_for_weekends_and_holidays() -> None:
    assert window_end(date(2026, 10, 5), 5) == date(2026, 10, 5) + timedelta(days=15)
    assert window_end(date(2026, 10, 5), 20) > date(2026, 11, 2)  # 20 sessions ≈ 4 weeks


@pytest.mark.unit
def test_horizon_must_be_positive() -> None:
    with pytest.raises(ValueError):
        score(STOCK, BENCH, date(2026, 10, 5), horizon=0)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("signal", "alpha", "horizon", "hit"),
    [
        ("bullish", 0.01, 20, True),
        ("bullish", -0.01, 20, False),
        ("bearish", -0.01, 20, True),
        ("bearish", 0.0, 20, False),
        ("neutral", 0.019, 20, True),
        ("neutral", -0.021, 20, False),
        ("neutral", 0.03, 60, True),  # the band widens with the horizon (±3.5% at 60)
        ("neutral", 0.015, 5, False),  # and narrows below it (±1% at 5)
    ],
)
def test_hit_rules(signal: str, alpha: float, horizon: int, hit: bool) -> None:
    assert is_hit(signal, alpha, horizon) is hit


@pytest.mark.unit
def test_hold_band_scales_with_the_square_root_of_time() -> None:
    assert hold_band(20) == pytest.approx(0.02)
    assert hold_band(80) == pytest.approx(0.04)


@pytest.mark.unit
def test_track_record_counts_hits_and_captured_alpha() -> None:
    def call(signal: str, alpha: float) -> SettledCall:
        return SettledCall(
            "AAPL", date(2026, 9, 1), date(2026, 9, 30), 20, "SPY", signal, 60.0, "", 0.0, alpha
        )

    track = TrackRecord(
        20, "SPY", (call("bullish", 0.04), call("bearish", 0.02), call("neutral", 0.01)), ()
    )
    assert track.hits == 2
    # long +4%, short against +2% = -2%, out = 0  → mean +0.67%
    assert track.mean_captured_alpha == pytest.approx(0.02 / 3)
    assert TrackRecord(20, "SPY", (), ()).mean_captured_alpha is None
    assert captured_alpha("bearish", -0.03) == pytest.approx(0.03)


@pytest.mark.unit
def test_confidence_buckets_cover_0_to_100() -> None:
    assert [confidence_bucket(c) for c in (0, 39.9, 40, 79.9, 80, 100)] == [
        "0-40",
        "0-40",
        "40-60",
        "60-80",
        "80-100",
        "80-100",
    ]


@pytest.mark.unit
def test_agent_tracks_group_by_signal_and_confidence() -> None:
    def call(signal: str, alpha: float, confidence: float) -> SettledCall:
        return SettledCall(
            "AAPL",
            date(2026, 9, 1),
            date(2026, 9, 30),
            20,
            "SPY",
            signal,
            confidence,
            "",
            0.0,
            alpha,
        )

    tracks = agent_tracks(
        [
            ("moat", call("bullish", 0.03, 85)),
            ("recommendation", call("bullish", 0.02, 70)),
            ("recommendation", call("bearish", 0.01, 70)),
            ("recommendation", call("neutral", 0.005, 30)),
        ]
    )
    assert [t.agent for t in tracks] == ["recommendation", "moat"]  # recommendation first
    rec = tracks[0]
    assert (rec.overall.calls, rec.overall.hits) == (3, 2)
    assert rec.overall.hit_rate == pytest.approx(2 / 3)
    assert list(rec.by_signal) == ["bullish", "neutral", "bearish"]
    assert rec.by_signal["bearish"].hits == 0
    assert {k: v.calls for k, v in rec.by_confidence.items()} == {"0-40": 1, "60-80": 2}
    assert TrackStats(0, 0, None).hit_rate is None


@pytest.mark.unit
def test_a_repeated_call_is_not_a_new_decision() -> None:
    # The same SELL on CIFR four days running is one decision; a change of mind is another
    def call(symbol: str, day: int, signal: str) -> SettledCall:
        return SettledCall(
            symbol, date(2026, 11, day), date(2026, 11, 30), 5, "SPY", signal, 70, "", 0.0, 0.01
        )

    calls = [
        call("CIFR", 18, "bearish"),
        call("CIFR", 13, "bearish"),  # out of order: sorted by date per symbol
        call("CIFR", 25, "bearish"),
        call("CIFR", 27, "neutral"),
        call("MSFT", 13, "bullish"),
        call("MSFT", 18, "bullish"),
    ]
    (track,) = agent_tracks([("recommendation", c) for c in calls])
    assert track.overall.calls == 6
    assert track.decisions == 3  # CIFR bearish, CIFR neutral, MSFT bullish


# 70 weekdays with the NYSE holidays taken out, from the first market period on
SESSIONS = [
    d.date()
    for d in pd.bdate_range(MARKET_PERIODS_START, periods=90)
    if session_number(d.date(), MARKET_PERIODS_START)
    != session_number(d.date() - timedelta(days=1), MARKET_PERIODS_START)
]


def settled(
    session: int,
    *,
    symbol: str = "AAPL",
    horizon: int = 20,
    signal: str = "bullish",
    confidence: float = 70,
    alpha: float = 0.01,
) -> SettledCall:
    """A call decided on the given session: entry the next one, exit `horizon` later."""
    return SettledCall(
        symbol=symbol,
        decision_date=SESSIONS[session],
        exit_date=SESSIONS[session + horizon + 1],
        horizon=horizon,
        benchmark="SPY",
        signal=signal,
        confidence=confidence,
        reasoning="",
        raw_return=alpha,
        alpha=alpha,
    )


@pytest.mark.unit
def test_sixty_identical_daily_rows_are_three_independent_calls() -> None:
    rows = [settled(n) for n in range(60)]
    counted = independent_calls(rows[::-1])

    assert [c.decision_date for c in counted] == [SESSIONS[0], SESSIONS[21], SESSIONS[42]]
    found = evidence(rows, counted)
    assert (found.daily_rows, found.calls, found.hits, found.periods) == (60, 3, 3, 3)
    assert found.hit_rate is None and found.mean_alpha_captured is None


@pytest.mark.unit
def test_a_call_decided_on_the_exit_date_is_counted() -> None:
    rows = [settled(0), settled(20), settled(21)]
    assert [c.decision_date for c in independent_calls(rows)] == [SESSIONS[0], SESSIONS[21]]


@pytest.mark.unit
def test_symbols_have_their_own_windows() -> None:
    assert len(independent_calls([settled(0), settled(1, symbol="MSFT")])) == 2


def spread(calls: int, periods: int) -> list[SettledCall]:
    """Independent calls (one per symbol) spread over `periods` blocks of 5 sessions."""
    return [
        settled(
            5 * (n % periods),
            symbol=f"S{n}",
            horizon=5,
            alpha=0.01 if n % 3 else -0.01,
        )
        for n in range(calls)
    ]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("calls", "periods", "enough"),
    [(29, 8, False), (30, 8, True), (30, 7, False), (31, 9, True)],
)
def test_rates_need_thirty_calls_over_eight_periods(calls: int, periods: int, enough: bool) -> None:
    rows = spread(calls, periods)
    found = evidence(rows, independent_calls(rows))

    assert (found.calls, found.periods) == (calls, periods)
    assert (found.hit_rate is not None) is enough
    assert (found.mean_alpha_captured is not None) is enough


@pytest.mark.unit
def test_rates_are_computed_on_the_independent_calls_only() -> None:
    rows = spread(30, 8)
    # Wrong repeats inside the open windows must not move the rate
    repeats = [settled(1, symbol=f"S{n}", horizon=5, alpha=-0.5) for n in range(0, 30, 8)]
    found = evidence([*rows, *repeats], independent_calls([*rows, *repeats]))

    assert (found.daily_rows, found.calls, found.hits) == (34, 30, 20)
    assert found.hit_rate == pytest.approx(20 / 30)
    assert found.mean_alpha_captured == pytest.approx((20 - 10) * 0.01 / 30)


@pytest.mark.unit
def test_market_periods_are_blocks_of_sessions() -> None:
    assert [market_period(SESSIONS[n], 20) for n in (0, 19, 20)] == [0, 0, 1]
    assert market_period(date(2026, 11, 2), 20) == -1


@pytest.mark.unit
def test_a_signal_flip_inside_an_open_window_is_not_counted_in_any_group() -> None:
    rows = [
        settled(0, signal="bullish", confidence=85),
        settled(5, signal="bearish", confidence=50),
        settled(21, signal="bearish", confidence=85),
    ]
    (found,) = agent_evidence([("recommendation", c) for c in rows])

    assert (found.overall.daily_rows, found.overall.calls) == (3, 2)
    assert {k: (e.daily_rows, e.calls) for k, e in found.by_signal.items()} == {
        "bullish": (1, 1),
        "bearish": (2, 1),
    }
    assert {k: (e.daily_rows, e.calls) for k, e in found.by_confidence.items()} == {
        "40-60": (1, 0),
        "80-100": (2, 2),
    }


@pytest.mark.unit
def test_evidence_lists_the_recommendation_first() -> None:
    found = agent_evidence([("moat", settled(0)), ("recommendation", settled(0))])
    assert [a.agent for a in found] == ["recommendation", "moat"]
