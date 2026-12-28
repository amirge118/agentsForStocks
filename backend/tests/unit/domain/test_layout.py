"""Which blocks are on the regular page (domain/inventory/layout.py)."""

import pytest

from app.domain.inventory import layout
from app.domain.inventory.catalog import BLOCKS
from app.domain.inventory.layout import (
    DEFAULT_LAYOUT,
    FIXED,
    MAX_BLOCKS,
    drawing,
    read_layout,
    write_error,
)
from app.domain.inventory.status import stock_inventory
from tests.unit.domain.explanation_cases import TODAY
from tests.unit.domain.inventory_cases import full_results, stored
from tests.unit.domain.test_inventory import unfit_results

pytestmark = pytest.mark.unit

BY_ID = {block.id: block for block in BLOCKS}
CARD = "earnings.reaction"


def statuses(results, blocks=DEFAULT_LAYOUT, *, symbol="AAPL", company_only=frozenset()):
    rows = stored(results)
    found = stock_inventory(
        symbol, rows, rows, TODAY, company_only=company_only, free_plan=True, layout=blocks
    )
    return {block.id: block.status for block in found.blocks}


def test_the_default_is_every_block_the_page_draws_of_itself() -> None:
    drawn = {
        b.id
        for b in BLOCKS
        if (b.sentences or b.element in ("description", "disclosure", "lesson"))
        and b.id not in FIXED
    }
    assert set(DEFAULT_LAYOUT) == drawn
    assert len(DEFAULT_LAYOUT) == len(drawn) <= MAX_BLOCKS
    assert write_error(list(DEFAULT_LAYOUT)) is None


def test_every_block_that_can_be_listed_fits_one_layout() -> None:
    listable = [b.id for b in BLOCKS if drawing(b) in ("native", "card")]
    assert len(listable) <= MAX_BLOCKS
    assert write_error(listable) is None


def test_no_sentence_belongs_to_two_blocks() -> None:
    owned = [s for b in BLOCKS for s in b.sentences]
    assert len(owned) == len(set(owned))


def test_how_each_block_is_drawn() -> None:
    assert drawing(BY_ID["market_scanner.price"]) == "fixed"
    assert drawing(BY_ID["moat.gross_margin"]) == "native"
    assert drawing(BY_ID[CARD]) == "card"
    assert drawing(BY_ID["risk.risk_factors"]) == "none"


@pytest.mark.parametrize(
    ("blocks", "problem"),
    [
        (["nope.block"], "Unknown block id"),
        (["risk.beta", "risk.beta"], "A block id appears more than once"),
        (["risk.risk_factors"], "A block that is never stored can't be added"),
        (["broad_analysis.name"], "always on the page"),
        (["recommendation.call"], "always on the page"),
    ],
)
def test_what_cannot_be_saved(blocks, problem) -> None:
    assert problem in write_error(blocks)


def test_without_a_row_the_default() -> None:
    found = read_layout(None)
    assert (found.blocks, found.is_default, found.skipped) == (list(DEFAULT_LAYOUT), True, [])


@pytest.mark.parametrize("junk", [{"a": 1}, "text", 7])
def test_a_row_that_is_not_a_list_reads_as_the_default(junk) -> None:
    assert read_layout(junk).is_default


def test_a_saved_id_that_is_gone_is_skipped_and_the_order_kept() -> None:
    found = read_layout(["risk.beta", "old.gone", 7, "risk.risk_factors", "risk.debt"])
    assert found.blocks == ["risk.beta", "risk.debt"]
    assert found.skipped == ["old.gone", "7", "risk.risk_factors"]


def test_a_renamed_id_reads_as_the_new_one_once(monkeypatch) -> None:
    monkeypatch.setattr(layout, "RENAMED", {"risk.volatility": "risk.beta"})
    found = read_layout(["risk.volatility", "risk.debt", "risk.beta"])
    assert (found.blocks, found.skipped) == (["risk.beta", "risk.debt"], [])


def test_the_inventory_follows_the_layout() -> None:
    results = full_results()
    before = statuses(results)
    assert before["moat.gross_margin"] == before["moat.view"] == "shown"
    assert before[CARD] == "stored_not_shown"

    blocks = [b for b in DEFAULT_LAYOUT if b not in ("moat.gross_margin", "moat.view")]
    after = statuses(results, [*blocks, CARD])

    assert after["moat.gross_margin"] == after["moat.view"] == "stored_not_shown"
    assert after[CARD] == "shown"
    assert {k for k in before if before[k] != after[k]} == {"moat.gross_margin", "moat.view", CARD}


def test_the_header_and_the_call_are_shown_with_an_empty_layout() -> None:
    found = statuses(full_results(), [])
    assert {k for k, v in found.items() if v == "shown"} == set(FIXED)


def test_the_unfit_figures_stay_whatever_the_layout_says() -> None:
    found = statuses(unfit_results(), [])
    assert found["valuation.margin_of_safety"] == found["valuation.scenarios"] == "shown"
    assert found["valuation.view"] == "stored_not_shown"


def test_a_card_of_another_question_is_not_on_a_funds_page() -> None:
    results = full_results()
    results["market_scanner"]["evidence"]["quote_type"] = "ETF"
    funds = {"market_scanner", "technicals", "sentiment"}
    company_only = frozenset(b.agent for b in BLOCKS) - funds
    found = statuses(results, ["sentiment.headlines"], symbol="FUND", company_only=company_only)
    assert found["sentiment.headlines"] == "shown"
