from datetime import date

import pytest

from app.domain.market_calendar import session_number

START = date(2026, 11, 3)  # a Tuesday


@pytest.mark.unit
@pytest.mark.parametrize(
    ("day", "number"),
    [
        (START, 0),
        (date(2026, 11, 6), 3),  # Friday
        (date(2026, 11, 8), 3),  # Sunday: still Friday's session
        (date(2026, 11, 25), 16),
        (date(2026, 11, 26), 16),  # Thanksgiving
        (date(2026, 11, 27), 17),
        (date(2026, 11, 2), -1),
        (date(2026, 11, 1), -2),  # Sunday: Friday's session
        (date(2026, 10, 30), -2),
    ],
)
def test_sessions_are_counted_from_the_start(day: date, number: int) -> None:
    assert session_number(day, START) == number


@pytest.mark.unit
@pytest.mark.parametrize(
    "holiday",
    [
        date(2026, 12, 25),
        date(2027, 1, 1),
        date(2027, 1, 18),
        date(2027, 2, 15),
        date(2027, 3, 26),  # Good Friday
        date(2027, 5, 31),
        date(2027, 6, 18),  # Juneteenth on a Saturday, observed Friday
        date(2027, 7, 5),
        date(2027, 9, 6),
        date(2027, 12, 24),
    ],
)
def test_an_exchange_holiday_is_not_a_session(holiday: date) -> None:
    before = date.fromordinal(holiday.toordinal() - 1)
    assert session_number(holiday, START) == session_number(before, START)


@pytest.mark.unit
def test_new_year_on_a_saturday_keeps_the_friday_open() -> None:
    assert session_number(date(2027, 12, 31), START) == (
        session_number(date(2027, 12, 30), START) + 1
    )
