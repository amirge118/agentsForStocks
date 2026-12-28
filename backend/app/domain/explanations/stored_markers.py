"""
"No data" that a stored result only says in words: a neutral score beside a detail
string. Each helper matches one string, and a test ties it to the code that writes it,
so changing the wording there fails the test instead of turning a gap into a finding.
"""

import re
from collections.abc import Mapping

# domain/sentiment.py score_insider_trades
_NO_INSIDER_DATA = "No insider trade data"
_NO_RECENT_INSIDER_TRADES = "No recent insider trades"
# agents/sentiment.py
_NO_NEWS = "No news available"
_NEWS_NOT_CLASSIFIED = "News classification unavailable"
# domain/fundamentals.py
_FACTOR_WITHOUT_DATA = "(no data)"
_MULTIPLE = re.compile(r"(P/[EBS])=(-?\d+(?:\.\d+)?)")


def insider_data_missing(detail: str) -> bool:
    """No trades were received at all: nothing is known."""
    return detail == _NO_INSIDER_DATA


def no_recent_insider_trades(detail: str) -> bool:
    """Trades were received and none is recent: a real absence, not a gap."""
    return detail.startswith(_NO_RECENT_INSIDER_TRADES)


def news_missing_reason(detail: str) -> str | None:
    """Why there is no news reading, in Hebrew; None when the headlines were read."""
    if detail == _NO_NEWS:
        return "לא נמצאו כותרות"
    if detail == _NEWS_NOT_CLASSIFIED:
        return "הכותרות לא סווגו"
    return None


def factor_has_data(factor: Mapping[str, object]) -> bool:
    """A factor with no data is stored as neutral; only its detail says so."""
    return not str(factor.get("detail", "")).endswith(_FACTOR_WITHOUT_DATA)


def known_multiples(detail: str) -> list[str]:
    """
    The multiples the valuation factor had a value for: "P/E", "P/B", "P/S". One of 0
    or less (stored before such values counted as missing) says nothing about price.
    """
    known = [name for name, value in _MULTIPLE.findall(detail) if float(value) > 0]
    return list(dict.fromkeys(known))
