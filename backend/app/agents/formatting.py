"""Prompt formatting helpers shared by agents. Presentation only — no calculations."""

import math
from collections.abc import Callable, Sequence
from datetime import date

from app.llm.untrusted import untrusted_items

MEMORY_ITEM_CHARS = 600


def billions(value: float | None) -> str:
    return "N/A" if value is None else f"${value / 1e9:.2f}B"


def pct(value: float | None) -> str:
    """Fraction → percent string (0.123 → 12.3%)."""
    return "N/A" if value is None else f"{value * 100:.1f}%"


def signed_pct(value: float | None) -> str:
    """A fraction as a signed percent (0.123 → +12.3%), for a change or a gap."""
    return "N/A" if value is None else f"{value:+.1%}"


def num(value: float | None, spec: str = ".2f") -> str:
    """A number, or N/A when the source didn't report it — never 0 for unknown."""
    return "N/A" if value is None else format(value, spec)


def plain_number(value: object) -> int | float | None:
    """A provider value as a number, or None: a string from a provider never reaches a prompt."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if isinstance(value, int):
        return value if abs(value) < 10**15 else None  # also keeps isfinite from overflowing
    return value if math.isfinite(value) else None


def iso_day(value: object) -> str:
    """A provider date as YYYY-MM-DD, or '?' when it is anything else."""
    text = str(value or "")[:10]
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return "?"


def knowledge_block(memory: list[str]) -> str:
    """The prompt section with what the knowledge base recalled for this symbol."""
    wrapped = untrusted_items("memory", memory, MEMORY_ITEM_CHARS)  # stored text: untrusted
    items = "\n".join(f"- {item}" for item in wrapped) if wrapped else "None"
    return f"Knowledge base context:\n{items}"


def table(
    header: str,
    rows: Sequence[dict],
    columns: Sequence[tuple[str, Callable[[object], str]]],
    limit: int | None = None,
) -> str:
    """Pipe-separated table: first column is the row's year (date[:4])."""
    lines = [header]
    for row in rows[:limit]:
        cells = [str(row.get("date") or "?")[:4]]
        cells += [fmt(row.get(key)) for key, fmt in columns]
        lines.append(" | ".join(cells))
    return "\n".join(lines)
