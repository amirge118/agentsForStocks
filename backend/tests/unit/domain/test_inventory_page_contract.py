"""
What the inventory calls "shown" must be what the regular page shows. The frontend test
(frontend/src/__tests__/inventory-contract.test.tsx) renders the page from this file and
checks every block against it, so the file has to be what the backend says today:

    UPDATE_SNAPSHOTS=1 pytest tests/unit/domain/test_inventory_page_contract.py
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.agents.catalog import load_agents
from app.domain.explanations.page import Explanations, explain_symbol
from app.domain.inventory.catalog import BLOCKS
from app.domain.inventory.layout import DEFAULT_LAYOUT
from app.domain.inventory.status import stock_inventory
from app.schemas.api import AgentResultOut, ExplanationsOut, InventoryOut
from tests.unit.domain.explanation_cases import RUN, TODAY
from tests.unit.domain.inventory_cases import full_results, stored
from tests.unit.domain.test_inventory import (
    fund_results,
    missing_results,
    stale_results,
    unfit_results,
)

CONTRACT = Path(__file__).parents[4] / "frontend/src/test/inventory-contract.json"
DEFAULT = CONTRACT.with_name("default-layout.json")


def _said(ids: tuple[str, ...], explanations: Explanations) -> bool:
    return any(
        s.id in ids and (s.tone != "no_data" or s.figures)
        for question in explanations.questions
        for s in question.sentences
    )


def _state(symbol: str, results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    rows = stored(results)
    inventory = stock_inventory(
        symbol,
        rows,
        rows,
        TODAY,
        company_only=load_agents().company_only(),
        free_plan=True,
    )
    explanations = explain_symbol(symbol, rows, TODAY)
    return {
        "explanations": ExplanationsOut.model_validate(explanations).model_dump(mode="json"),
        "results": [
            AgentResultOut(
                agent_type=name,
                symbol=symbol,
                run_date=RUN,
                run_id="r",
                updated_at=datetime(2026, 12, 24, 23, 0, tzinfo=UTC),
                result_json=result,
            ).model_dump(mode="json")
            for name, result in sorted(results.items())
        ],
        # Blocks a sentence shows here: their figures on the page aren't read from the results
        "by_sentence": [b.id for b in BLOCKS if _said(b.sentences, explanations)],
        "inventory": InventoryOut.model_validate(inventory).model_dump(mode="json"),
    }


def unreadable_results() -> dict[str, dict[str, Any]]:
    results = unfit_results()
    results["valuation"]["growth_rate"] = None
    return results


@pytest.mark.unit
def test_the_page_contract_is_up_to_date() -> None:
    states = {
        "company": _state("AAPL", full_results()),
        "fund": _state("FUND", fund_results()),
        "unfit": _state("AAPL", unfit_results()),
        "missing": _state("AAPL", missing_results()),
        "stale": _state("AAPL", stale_results()),
        # the page can't read this valuation, so it draws none of its raw figures
        "unreadable": _state("AAPL", unreadable_results()),
    }
    rendered = json.dumps(states, ensure_ascii=False, indent=1) + "\n"
    if os.environ.get("UPDATE_SNAPSHOTS") == "1":
        CONTRACT.write_text(rendered, encoding="utf-8")
    assert (
        CONTRACT.read_text(encoding="utf-8") == rendered
    ), f"{CONTRACT.name} is stale — run: UPDATE_SNAPSHOTS=1 pytest {__file__}"


@pytest.mark.unit
def test_the_frontend_default_layout_is_up_to_date() -> None:
    """The frontend's copy, which proves the default layout draws the page as before."""
    stored = json.loads(DEFAULT.read_text(encoding="utf-8"))
    assert stored == list(DEFAULT_LAYOUT), f"{DEFAULT.name} is stale: copy DEFAULT_LAYOUT"
