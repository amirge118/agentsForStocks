"""
Field types for the evidence an agent stores with its result (`result.evidence`):
the figures and texts its prompt showed, kept for the person reading the analysis.

Every value is cleaned when the model is built, so nothing an agent passes in can
put NaN, control characters or an unsafe link into the stored JSON. A missing or
unusable value is None, never 0. External text is untrusted: it goes through the
same `sanitize` as prompt text, without the prompt's delimiter wrapping.

Evidence is additive: every field has a default, so results stored before it
existed (and copies of them, app/agents/refresh.py) still validate.
"""

import math
import unicodedata
from datetime import date
from numbers import Real
from typing import Annotated, Any
from urllib.parse import urlsplit

from pydantic import BeforeValidator

from app.agents.formatting import iso_day
from app.llm.untrusted import sanitize

MAX_LINK_CHARS = 500


def finite(value: Any) -> float | None:
    """A real, finite number; anything else (None, NaN, inf, a string) is unknown."""
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _whole(value: Any) -> int | None:
    number = finite(value)
    return None if number is None else int(number)


def _day(value: Any) -> str | None:
    if not isinstance(value, str | date):  # a Timestamp is a date; pandas' NA is neither
        return None
    text = iso_day(value)
    return None if text == "?" else text


def _web_link(value: Any) -> str | None:
    """An http(s) URL as given, or None: never a `javascript:`, `data:` or relative one."""
    if not isinstance(value, str) or len(value) > MAX_LINK_CHARS:
        return None
    if any(c.isspace() or unicodedata.category(c).startswith("C") for c in value):
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    return None if "@" in parts.netloc else value  # no `https://bank.com@evil.example`


def _clean(max_chars: int, *, multiline: bool = False) -> BeforeValidator:
    def clean(value: Any) -> str | None:
        if not isinstance(value, str):
            return None
        return sanitize(value, max_chars, multiline=multiline) or None

    return BeforeValidator(clean)


Figure = Annotated[float | None, BeforeValidator(finite)]
Count = Annotated[int | None, BeforeValidator(_whole)]
Day = Annotated[str | None, BeforeValidator(_day)]  # YYYY-MM-DD
Link = Annotated[str | None, BeforeValidator(_web_link)]
Label = Annotated[str | None, _clean(80)]  # a name, role, period, source
Title = Annotated[str | None, _clean(300)]  # a headline (the prompt's cap)
Prose = Annotated[str | None, _clean(1_500, multiline=True)]  # a description
