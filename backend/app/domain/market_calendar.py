"""
NYSE trading sessions from the exchange's holiday rules — pure functions, no I/O.

Nothing stores a list of sessions (settlement fetches prices and keeps only the
entry and exit days), so market periods are counted on this calendar. One-off
closures (a national day of mourning, a storm) are not in the rules.
"""

from datetime import date, timedelta
from functools import lru_cache

import pandas as pd
from pandas.tseries.holiday import (
    AbstractHolidayCalendar,
    GoodFriday,
    Holiday,
    USLaborDay,
    USMartinLutherKingJr,
    USMemorialDay,
    USPresidentsDay,
    USThanksgivingDay,
    nearest_workday,
    sunday_to_monday,
)


class _NyseHolidays(AbstractHolidayCalendar):
    rules = [
        # A New Year's Day on a Saturday is not made up on the Friday before
        Holiday("New Year's Day", month=1, day=1, observance=sunday_to_monday),
        USMartinLutherKingJr,
        USPresidentsDay,
        GoodFriday,
        USMemorialDay,
        Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
        Holiday("Independence Day", month=7, day=4, observance=nearest_workday),
        USLaborDay,
        USThanksgivingDay,
        Holiday("Christmas Day", month=12, day=25, observance=nearest_workday),
    ]


_SESSION = pd.offsets.CustomBusinessDay(calendar=_NyseHolidays())


def _sessions(first: date, last: date) -> int:
    """Sessions from `first` through `last`, both included."""
    return len(pd.date_range(first, last, freq=_SESSION)) if first <= last else 0


@lru_cache(maxsize=4096)
def session_number(day: date, start: date) -> int:
    """
    The position of `day` counted in sessions from `start` (0 = the first session on
    or after `start`), negative before it. A day without a session belongs to the
    one before it.
    """
    if day >= start:
        return _sessions(start, day) - 1
    return -_sessions(day + timedelta(days=1), start - timedelta(days=1)) - 1


@lru_cache(maxsize=4096)
def sessions_after(day: date, through: date) -> int:
    """Sessions after `day` up to and including `through`; 0 when there are none."""
    return _sessions(day + timedelta(days=1), through)
