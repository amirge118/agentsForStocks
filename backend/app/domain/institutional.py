"""Institutional (13F) ownership metrics from FMP holder rows."""

from typing import Literal

# "unknown": no holder rows — no evidence of a flow either way, not a flat one
FlowDirection = Literal["accumulating", "distributing", "flat", "unknown"]


def net_share_change(holders: list[dict], top_n: int = 20) -> float | None:
    """
    Summed change of the top holders that report one; None when none does (no rows, or
    holders listed without a change), so an unknown flow isn't read as flat.
    """
    changes = [h["change"] for h in holders[:top_n] if h.get("change") is not None]
    return float(sum(changes)) if changes else None


def top5_concentration(holders: list[dict]) -> float | None:
    """Share of listed institutional holdings owned by the five largest holders (0-1)."""
    total = sum(h.get("shares") or 0 for h in holders)
    top5 = sum(h.get("shares") or 0 for h in holders[:5])
    return top5 / total if total > 0 else None


def flow_direction(net_change: float | None) -> FlowDirection:
    if net_change is None:
        return "unknown"
    if net_change > 0:
        return "accumulating"
    if net_change < 0:
        return "distributing"
    return "flat"
