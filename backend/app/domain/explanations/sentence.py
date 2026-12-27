"""
One explanation sentence: Hebrew text with `{key}` slots and one figure per slot, so the
frontend can set each figure left to right without invisible direction marks (ADR-0001).
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from app.llm.untrusted import sanitize

Tone = Literal["good", "bad", "neutral", "no_data"]

_SLOT = re.compile(r"\{(\w+)\}")
_PROVIDER_TEXT_CHARS = 80


@dataclass(frozen=True)
class Figure:
    key: str
    value: float | str | None
    display: str


@dataclass(frozen=True)
class Sentence:
    id: str
    agent: str | None
    data_date: date | None
    tone: Tone
    text: str
    figures: tuple[Figure, ...]

    def filled(self) -> str:
        """The text with the figures in place, in one pass: a figure can't add a slot."""
        shown = {f.key: f.display for f in self.figures}
        return _SLOT.sub(lambda slot: shown[slot.group(1)], self.text)


def number(value: object) -> float | None:
    """A stored figure; anything that isn't a finite number is unknown."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if abs(value) < float("inf") else None  # NaN compares False too


def _rounded(value: float, places: int) -> Decimal:
    """Half up, as the dashboard's toFixed does (9.25 → 9.3)."""
    return Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def decimal(key: str, value: float, places: int = 2) -> Figure:
    return Figure(key, value, str(_rounded(value, places)))


def signed(key: str, value: float, places: int = 1, *, suffix: str = "") -> Figure:
    rounded = _rounded(value, places)
    shown = f"+{abs(rounded)}" if value >= 0 else str(rounded)
    return Figure(key, value, shown + suffix)


def percent(key: str, fraction: float, *, sign: bool = True) -> Figure:
    """A fraction (0.46) shown as a percent (46.0%)."""
    if sign:
        return Figure(key, fraction, signed(key, fraction * 100, suffix="%").display)
    return Figure(key, fraction, f"{_rounded(fraction * 100, 1)}%")


def whole(key: str, value: int) -> Figure:
    return Figure(key, value, str(value))


def day(key: str, value: date) -> Figure:
    return Figure(key, value.isoformat(), f"{value:%d.%m.%Y}")


def money(key: str, billions: float) -> Figure:
    if billions >= 1000:
        shown = f"${_rounded(billions / 1000, 2)}T"
    elif billions >= 1:
        shown = f"${_rounded(billions, 1)}B"
    else:
        shown = f"${_rounded(billions * 1000, 0)}M"
    return Figure(key, billions, shown)


def provider_text(key: str, value: object) -> Figure | None:
    """A provider's words, sanitised (which also drops direction marks); None when empty."""
    if not isinstance(value, str):
        return None
    text = sanitize(value, _PROVIDER_TEXT_CHARS)
    return Figure(key, text, text) if text and text.lower() != "unknown" else None
