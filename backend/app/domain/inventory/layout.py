"""
Which blocks are on the regular stock page, and in what order (ADR-0001 §2). Pure.

The page draws each block in one way, whatever is saved (`drawing`); the rules for the
page are in docs/DESIGN.md section 3.1.1:
  fixed  — the header, the call panel and the warning that the valuation model fits badly:
           always on the page, never part of a layout
  native — the page's own form (its sentences, the description, the agent's row under
           "who said it", the lesson): the default layout
  card   — not on the default page: once added, the extended page's card
  none   — never stored, so it can't be added
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from app.domain.inventory.catalog import BLOCKS, RENAMED, Block

STOCK_PAGE = "stock"
MAX_BLOCKS = 100
MAX_ID_LENGTH = 64

Drawing = Literal["fixed", "native", "card", "none"]

FIXED: frozenset[str] = frozenset(
    {
        "broad_analysis.name",
        "market_scanner.price",
        "recommendation.call",
        "valuation.model_fit",  # a warning stays while the figures it is about can
    }
)

# What the regular page shows today, in the order it shows it within each question
DEFAULT_LAYOUT: tuple[str, ...] = (
    # company
    "broad_analysis.profile",
    "broad_analysis.description",
    "broad_analysis.view",
    # business
    "moat.gross_margin",
    "moat.margin_stability",
    "financial_history.fcf_growth",
    "fundamentals.factors",
    "financial_history.view",
    "moat.view",
    "fundamentals.view",
    # growth
    "growth.latest_revenue",
    "financial_history.revenue_growth",
    "earnings.beats",
    "growth.view",
    "earnings.view",
    # price
    "valuation.margin_of_safety",
    "valuation.implied_growth",
    "fundamentals.multiples",
    "valuation.view",
    # risk
    "risk.debt",
    "risk.current_ratio",
    "risk.beta",
    "risk.view",
    # now
    "technicals.trend",
    "sentiment.insiders",
    "sentiment.news",
    "market_scanner.vs_sma20",
    "institutional.direction",
    "earnings.next_report",
    "technicals.view",
    "sentiment.view",
    "market_scanner.view",
    "institutional.view",
    # change_mind
    "outcome_review.lessons",
    "recommendation.view",
    "outcome_review.view",
)
_NATIVE = frozenset(DEFAULT_LAYOUT)
_BY_ID: Mapping[str, Block] = {block.id: block for block in BLOCKS}


def drawing(block: Block) -> Drawing:
    if block.not_stored_input is not None:
        return "none"
    if block.id in FIXED:
        return "fixed"
    return "native" if block.id in _NATIVE else "card"


def _can_be_listed(block_id: str) -> bool:
    block = _BY_ID.get(block_id)
    return block is not None and drawing(block) in ("native", "card")


def write_error(blocks: list[str]) -> str | None:
    """Why a layout can't be saved; None when it can. The text never repeats the input."""
    if len(set(blocks)) != len(blocks):
        return "A block id appears more than once"
    for block_id in blocks:
        block = _BY_ID.get(block_id)
        if block is None:
            return "Unknown block id"
        if drawing(block) == "none":
            return "A block that is never stored can't be added"
        if drawing(block) == "fixed":
            return "A block that is always on the page isn't part of a layout"
    return None


@dataclass(frozen=True)
class Layout:
    blocks: list[str]
    is_default: bool
    skipped: list[str]  # saved ids that are no longer blocks of the page


def read_layout(stored: object) -> Layout:
    """`stored`: the saved list, or None without a row. A bad row is never an error."""
    if not isinstance(stored, list):
        return Layout(list(DEFAULT_LAYOUT), True, [] if stored is None else ["<not a list>"])
    blocks: list[str] = []
    skipped: list[str] = []
    for item in stored:
        block_id = RENAMED.get(item, item) if isinstance(item, str) else None
        if block_id is None or not _can_be_listed(block_id):
            skipped.append(str(item)[:MAX_ID_LENGTH])
        elif block_id not in blocks:  # an old and a new name of one block
            blocks.append(block_id)
    return Layout(blocks, False, skipped)
