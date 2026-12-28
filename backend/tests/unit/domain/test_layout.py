"""Which blocks are on the regular page (domain/inventory/layout.py)."""

import pytest

from app.domain.explanations.page import explain_symbol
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
from tests.unit.domain.test_inventory import missing_results, stale_results, unfit_results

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


def weak_fit_results():
    results = full_results()
    results["valuation"]["cash_flow_dcf_fits"] = False
    return results


def sentence_order(results) -> list[list[str]]:
    """Per question, the default's sentence blocks in the order /explanations says them."""
    found = []
    for question in explain_symbol("AAPL", stored(results), TODAY).questions:
        mine = {
            sentence: b.id
            for b in BLOCKS
            if b.question == question.id and b.id in DEFAULT_LAYOUT
            for sentence in b.sentences
        }
        found.append(list(dict.fromkeys(mine[s.id] for s in question.sentences if s.id in mine)))
    return found


@pytest.mark.parametrize(
    "results", [full_results, weak_fit_results, unfit_results, missing_results, stale_results]
)
def test_the_default_keeps_the_order_of_the_page(results) -> None:
    for said in sentence_order(results()):
        assert [b for b in DEFAULT_LAYOUT if b in said] == said


def test_the_order_test_sees_every_sentence_block() -> None:
    seen = {block for said in sentence_order(full_results()) for block in said}
    assert seen == {
        b.id
        for b in BLOCKS
        if b.id in DEFAULT_LAYOUT and any(s.startswith(f"{b.question}.") for s in b.sentences)
    }


def test_every_block_that_can_be_listed_fits_one_layout() -> None:
    listable = [b.id for b in BLOCKS if drawing(b) in ("native", "card")]
    assert len(listable) <= MAX_BLOCKS
    assert write_error(listable) is None


def test_no_sentence_belongs_to_two_blocks() -> None:
    owned = [s for b in BLOCKS for s in b.sentences]
    assert len(owned) == len(set(owned))


def test_how_each_block_is_drawn() -> None:
    assert drawing(BY_ID["market_scanner.price"]) == "fixed"
    assert drawing(BY_ID["valuation.model_fit"]) == "fixed"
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
        (["valuation.model_fit"], "always on the page"),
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
    # the model fits, so there is no warning to show
    assert {k for k, v in found.items() if v == "shown"} == FIXED - {"valuation.model_fit"}


def test_the_weak_fit_warning_stays_with_an_empty_layout() -> None:
    assert statuses(weak_fit_results(), [])["valuation.model_fit"] == "shown"


def test_the_reasoning_under_a_models_call_stays_without_its_block() -> None:
    results = full_results()
    assert statuses(results, [])["recommendation.view"] == "stored_not_shown"
    results["recommendation"].update(
        action="SELL", weighted_score=40.0, agents_available=8, risk_override_applied=False
    )
    assert explain_symbol("AAPL", stored(results), TODAY).call.id == "call.model"

    assert statuses(results, [])["recommendation.view"] == "shown"


def test_a_card_needs_a_row_in_the_pages_window() -> None:
    rows = stored(full_results())
    window = {name: row for name, row in rows.items() if name != "earnings"}
    found = stock_inventory(
        "AAPL", rows, window, TODAY, company_only=frozenset(), free_plan=True, layout=[CARD]
    )
    assert {b.id: b.status for b in found.blocks}[CARD] == "stored_not_shown"


def test_the_unfit_figures_stay_whatever_the_layout_says() -> None:
    found = statuses(unfit_results(), [])
    assert found["valuation.margin_of_safety"] == found["valuation.scenarios"] == "shown"
    assert found["valuation.view"] == "stored_not_shown"


def test_a_listed_card_is_shown_on_a_funds_page() -> None:
    results = full_results()
    results["market_scanner"]["evidence"]["quote_type"] = "ETF"
    funds = {"market_scanner", "technicals", "sentiment"}
    company_only = frozenset(b.agent for b in BLOCKS) - funds
    found = statuses(results, ["sentiment.headlines"], symbol="FUND", company_only=company_only)
    assert found["sentiment.headlines"] == "shown"
