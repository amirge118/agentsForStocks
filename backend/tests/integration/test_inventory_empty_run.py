"""
Every provider comes back empty, and the real agents run through AgentRunner: whatever
they store is a default or a placeholder, so no block may count as present (T-40).
"""

from datetime import date

import pandas as pd
import pytest

from app.agents.catalog import load_agents
from app.agents.runner import AgentRunner, SessionResultsReader
from app.domain.explanations.questions import StoredResult
from app.domain.inventory.status import Inventory, stock_inventory
from app.knowledge.store import NullKnowledgeStore
from app.repositories.agent_results import AgentResultRepository
from tests.factories import FakeEdgar, FakeFmp, FakeLLM, FakeYFinance, make_context

DAY = date(2026, 12, 24)
REGISTRY = load_agents()


class NoYahoo(FakeYFinance):
    async def get_earnings_dates(self, symbol: str) -> pd.DataFrame:
        return pd.DataFrame()

    async def get_insider_transactions(self, symbol: str) -> list[dict]:
        return []

    async def get_news(self, symbol: str, count: int = 20) -> list[dict]:
        return []


class NoEdgar(FakeEdgar):
    async def get_business_section(self, symbol: str) -> str:
        return ""

    async def get_risk_factors(self, symbol: str) -> str:
        return ""


def no_fmp() -> FakeFmp:
    empty: dict = {name: [] for name in FakeFmp().data}
    return FakeFmp(**{**empty, "profile": {}, "transcripts": {}})


async def empty_run(session_factory, llm: FakeLLM) -> Inventory:
    ctx = make_context(
        llm=llm,
        results=SessionResultsReader(session_factory),
        yfinance=NoYahoo(info={}, history=pd.DataFrame()),
        fmp=no_fmp(),
        edgar=NoEdgar(),
    )
    runner = AgentRunner(session_factory, NullKnowledgeStore())
    for level in REGISTRY.execution_levels():
        for name in level:
            agent = REGISTRY.get(name).agent_cls(ctx)
            outcome = await runner.run(agent, "AAPL", DAY)
            assert outcome.status == "completed", (name, outcome.error)
    async with session_factory() as session:
        rows = await AgentResultRepository(session).latest_per_agent("AAPL")
    stored = {name: StoredResult(r.run_date, r.result_json) for name, r in rows.items()}
    assert set(stored) == set(REGISTRY.names())
    return stock_inventory(
        "AAPL", stored, stored, DAY, company_only=REGISTRY.company_only(), free_plan=True
    )


@pytest.mark.integration
@pytest.mark.parametrize(
    "confidence", [None, 0.0, 40.0], ids=["model down", "model unsure", "model sure of nothing"]
)
async def test_an_empty_run_leaves_no_block_present(
    session_factory, confidence: float | None
) -> None:
    llm = FakeLLM(
        reply={"signal": "bullish", "confidence": confidence or 0.0, "reasoning": "No data."},
        fail=confidence is None,
    )

    inventory = await empty_run(session_factory, llm)

    present = {b.id: b.status for b in inventory.blocks if b.status != "missing"}
    assert present == {}
