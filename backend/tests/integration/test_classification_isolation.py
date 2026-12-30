"""
A correction is for display only (ADR-0001 §3): no agent, provider or valuation code
reads it, so a run gives the same results with it and without it (T-63).
"""

import ast
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event

from app.agents.catalog import load_agents
from app.agents.runner import AgentRunner, SessionResultsReader
from app.domain.valuation import cash_flow_dcf_fits
from app.knowledge.store import NullKnowledgeStore
from app.pipeline.orchestrator import PipelineOrchestrator
from app.repositories.agent_results import AgentResultRepository
from app.repositories.symbol_classifications import SymbolClassificationRepository
from tests.factories import INFO, FakeFmp, FakeLLM, FakeYFinance, make_context

pytestmark = pytest.mark.integration

RUN_DATE = date(2026, 10, 23)
APP = Path(__file__).resolve().parents[2] / "app"
_TABLE_MODULES = {"app.models.symbol_classification", "app.repositories.symbol_classifications"}
_TABLE_NAMES = {"SymbolClassification", "SymbolClassificationRepository", "symbol_classification",
                "symbol_classifications"}  # fmt: skip


def _file(module: str) -> Path | None:
    base = APP.parent.joinpath(*module.split("."))
    for path in (base.with_suffix(".py"), base / "__init__.py"):
        if path.is_file():
            return path
    return None


def _module(path: Path) -> str:
    return ".".join(path.relative_to(APP.parent).with_suffix("").parts).removesuffix(".__init__")


def _reads_the_table(roots: list[Path]) -> list[str]:
    """Modules reachable from `roots` by imports that reach for the corrections table."""
    queue, seen, found = [_module(p) for p in roots], set(), []
    while queue:
        module = queue.pop()
        # app.models imports every model, the corrections' too: names are checked instead
        if module in seen or module == "app.models" or (path := _file(module)) is None:
            continue
        seen.add(module)
        for node in ast.walk(ast.parse(path.read_text())):
            imported: list[str] = []
            if isinstance(node, ast.Import):
                imported = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
                if _TABLE_NAMES & {a.name for a in node.names}:
                    found.append(module)
            elif isinstance(node, ast.Constant) and "symbol_classifications" in str(node.value):
                found.append(module)
            if _TABLE_MODULES & set(imported):
                found.append(module)
            queue += [name for name in imported if name.startswith("app.")]
    return sorted(set(found))


def test_no_agent_provider_or_valuation_code_reaches_the_table() -> None:
    roots = [APP / "domain" / "valuation.py"]
    for package in ("agents", "providers", "pipeline", "llm", "knowledge", "domain"):
        roots += (APP / package).rglob("*.py")

    assert _reads_the_table(roots) == []
    # The check sees a reader when there is one
    endpoint = APP / "api" / "v1" / "endpoints" / "classifications.py"
    assert "app.api.v1.endpoints.classifications" in _reads_the_table([endpoint])


async def _run(factory, info: dict[str, Any]) -> dict[str, Any]:
    registry = load_agents()
    profile = {**FakeFmp().data["profile"], "sector": info["sector"]}
    ctx = make_context(
        yfinance=FakeYFinance(info=info),
        fmp=FakeFmp(profile=profile),
        llm=FakeLLM(),
        results=SessionResultsReader(factory),
    )
    orchestrator = PipelineOrchestrator(
        AgentRunner(factory, NullKnowledgeStore()),
        registry,
        build_agent=lambda name: registry.get(name).agent_cls(ctx),
        today=lambda: RUN_DATE,
    )
    report = await orchestrator.run(["AAPL"], run_date=RUN_DATE, force=True)
    assert report.counts == {"completed": 14}
    async with factory() as session:
        return await AgentResultRepository(session).get_for_date("AAPL", RUN_DATE)


async def test_a_run_with_a_correction_in_place(concurrent_session_factory) -> None:
    factory = concurrent_session_factory
    before = await _run(factory, INFO)

    # Lenders get no cash-flow DCF and another multiple: a read of this would show
    async with factory() as session:
        await SymbolClassificationRepository(session).save("AAPL", "financial_services", "Lending")
        await session.commit()
    assert cash_flow_dcf_fits(INFO)
    statements: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        statements.append(statement)

    engine = factory.kw["bind"].sync_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        after = await _run(factory, INFO)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    assert statements and not [s for s in statements if "symbol_classifications" in s]
    assert after["valuation"] == before["valuation"]
    assert set(after) == set(before)
    for agent in after:
        assert after[agent] == before[agent], agent

    # The provider changes its mind: the new label is stored, the correction holds
    await _run(factory, {**INFO, "sector": "Industrials"})
    async with factory() as session:
        stored = await AgentResultRepository(session).get_for_date("AAPL", RUN_DATE)
        row = (await SymbolClassificationRepository(session).all(["AAPL"]))["AAPL"]
    assert stored["broad_analysis"]["sector"] == "Industrials"
    assert (row.sector, row.niche) == ("financial_services", "Lending")
