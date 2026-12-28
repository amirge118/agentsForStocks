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
# No stored figure is near this; far above it, rounding one for display raises
_ABSURD_FROM = 10**18


@dataclass(frozen=True)
class Figure:
    key: str
    value: float | str | None
    display: str
    # Only a unit that is Hebrew words: the sentence has it beside the slot, and a figure
    # shown on its own needs it. Signs like % and $ stay inside `display`
    unit: str | None = None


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
    """A stored figure; anything that isn't a finite number of a sane size is unknown."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    # Compared before float(), which overflows on a huge integer; NaN compares False too
    return float(value) if abs(value) < _ABSURD_FROM else None


def _rounded(value: float, places: int) -> Decimal:
    """Half up, as the dashboard's toFixed does (9.25 → 9.3)."""
    return Decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def shown(figure: Figure) -> float:
    """
    The number as the reader sees it, a percent back as a fraction. Wording bands are
    decided on this, so a sentence never disagrees with the figure beside it.
    """
    if figure.display.endswith("%"):
        return float(figure.display[:-1]) / 100
    return float(figure.display)


def _plain(rounded: Decimal) -> str:
    """A zero has no minus sign: "-0.0" would read as a fall."""
    return str(abs(rounded) if rounded == 0 else rounded)


def decimal(key: str, value: float, places: int = 2) -> Figure:
    return Figure(key, value, _plain(_rounded(value, places)))


def signed(key: str, value: float, places: int = 1, *, suffix: str = "") -> Figure:
    rounded = _rounded(value, places)
    text = f"+{rounded}" if rounded > 0 else _plain(rounded)
    return Figure(key, value, text + suffix)


def percent(key: str, fraction: float, *, sign: bool = True) -> Figure:
    """A fraction (0.46) shown as a percent (46.0%)."""
    if sign:
        return Figure(key, fraction, signed(key, fraction * 100, suffix="%").display)
    return Figure(key, fraction, _plain(_rounded(fraction * 100, 1)) + "%")


def whole(key: str, value: int) -> Figure:
    return Figure(key, value, str(value))


def day(key: str, value: date) -> Figure:
    return Figure(key, value.isoformat(), f"{value:%d.%m.%Y}")


def money(key: str, billions: float) -> Figure:
    """
    The number alone, with its Hebrew unit apart: Hebrew inside a figure that is set left
    to right would break.
    """
    if _rounded(billions, 1) >= 1000:
        number_shown, unit = _rounded(billions / 1000, 2), "טריליון"
    elif _rounded(billions * 1000, 0) >= 1000:
        number_shown, unit = _rounded(billions, 1), "מיליארד"
    else:
        number_shown, unit = _rounded(billions * 1000, 0), "מיליון"
    return Figure(key, billions, str(number_shown), f"{unit} דולר")


def provider_text(key: str, value: object) -> Figure | None:
    """A provider's words, sanitised (which also drops direction marks); None when empty."""
    if not isinstance(value, str):
        return None
    text = sanitize(value, _PROVIDER_TEXT_CHARS)
    return Figure(key, text, text) if text and text.lower() != "unknown" else None
