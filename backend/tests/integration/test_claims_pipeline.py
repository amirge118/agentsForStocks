"""
Recording claims adds no provider call to a pipeline run: every agent runs through the
orchestrator with the real FMP and Yahoo clients over fake transports, with and without
the consensus reader, and the requests are counted.
"""

from collections.abc import AsyncIterator
from datetime import date

import httpx
import pandas as pd
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.agents.catalog import load_agents
from app.agents.refresh import latest_report
from app.agents.runner import AgentRunner, SessionResultsReader
from app.knowledge.store import NullKnowledgeStore
from app.models import Base
from app.models.claim import Claim
from app.pipeline.orchestrator import PipelineOrchestrator
from app.providers.cache import TTLCache
from app.providers.fmp import DailyCallBudget, FmpClient
from app.providers.http import HttpClient
from app.providers.rate_limit import RateLimiter
from app.providers.yfinance import YFinanceClient
from tests.factories import FakeFmp, make_context

RUN_DATE = date(2026, 10, 23)
_UPCOMING = {
    "date": "2026-10-30",
    "epsActual": None,
    "epsEstimated": 1.7,
    "revenueActual": None,
    "revenueEstimated": 1.2e11,
}
_REPORTED = {"date": "2026-07-30", "epsActual": 1.6, "epsEstimated": 1.5, "revenueActual": 1.1e11}


def _fmp_reply(path: str) -> object:
    data = FakeFmp().data
    return {
        "profile": [data["profile"]],
        "income-statement": data["income"],
        "balance-sheet-statement": data["balance"],
        "cash-flow-statement": data["cash_flow"],
        "ratios": data["ratios"],
        "key-metrics": data["key_metrics"],
        "earnings": [_UPCOMING, _REPORTED],
        "analyst-estimates": data["estimates"],
    }.get(path, [])


@pytest.fixture
async def make_database(tmp_path) -> AsyncIterator:
    engines = []

    async def make(name: str) -> async_sessionmaker[AsyncSession]:
        engine = create_async_engine(
            f"sqlite+aiosqlite:///{tmp_path / name}",
            connect_args={"timeout": 30},
            poolclass=NullPool,
        )
        engines.append(engine)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        return async_sessionmaker(engine, expire_on_commit=False)

    yield make
    for engine in engines:
        await engine.dispose()


async def _run_pipeline(
    factory: async_sessionmaker[AsyncSession], *, claims: bool, fmp_refuses_earnings: bool = False
) -> tuple[list[str], list[str], list[str]]:
    """(FMP requests, Yahoo earnings-date requests, claim types recorded)."""
    requested: list[str] = []
    yahoo_requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/stable/")
        requested.append(path)
        if path == "earnings" and fmp_refuses_earnings:
            return httpx.Response(402, text="Premium Query Parameter: 'symbol'")
        return httpx.Response(200, json=_fmp_reply(path))

    class _Ticker:
        # The other Yahoo fallbacks (holders, estimates, statements) have nothing
        institutional_holders = revenue_estimate = earnings_estimate = None
        income_stmt = balance_sheet = cashflow = None

        def __init__(self, symbol: str) -> None:
            self.symbol = symbol

        @property
        def earnings_dates(self) -> pd.DataFrame:
            yahoo_requested.append(self.symbol)
            return pd.DataFrame(
                {"EPS Estimate": [1.7, 1.5], "Reported EPS": [float("nan"), 1.6]},
                index=pd.DatetimeIndex(["2099-01-30", "2026-07-30"], tz="America/New_York"),
            )

    http = HttpClient(
        rate_limiter=RateLimiter({}, default_rps=1000),
        cache=TTLCache(ttl_seconds=600),
        transport=httpx.MockTransport(handler),
    )
    fmp = FmpClient(http, "test-key", DailyCallBudget(250))
    yahoo = YFinanceClient(
        rate_limiter=RateLimiter({}, default_rps=1000),
        cache=TTLCache(ttl_seconds=600),
        ticker_factory=_Ticker,
    )
    fmp.use_statements(yahoo.get_statements)

    async def reported(symbol: str) -> date | None:
        return latest_report(await fmp.get_earnings_surprises(symbol))

    registry = load_agents()
    ctx = make_context(fmp=fmp, results=SessionResultsReader(factory))
    orchestrator = PipelineOrchestrator(
        AgentRunner(
            factory,
            NullKnowledgeStore(),
            reported=reported,
            earnings_rows=fmp.get_earnings_surprises if claims else None,
        ),
        registry,
        build_agent=lambda name: registry.get(name).agent_cls(ctx),
        today=lambda: RUN_DATE,
    )
    report = await orchestrator.run(["AAPL"], run_date=RUN_DATE)
    await http.aclose()

    assert report.counts == {"completed": len(registry.names())}
    async with factory() as session:
        types = (await session.execute(select(Claim.claim_type))).scalars().all()
    return sorted(requested), yahoo_requested, sorted(types)


@pytest.mark.integration
async def test_recording_claims_adds_no_fmp_call_to_a_pipeline_run(make_database) -> None:
    without, _, no_consensus = await _run_pipeline(await make_database("a.db"), claims=False)
    with_claims, _, recorded = await _run_pipeline(await make_database("b.db"), claims=True)

    assert {"eps_vs_consensus", "revenue_vs_consensus"} <= set(recorded)
    # The annual claims read the earnings rows too: the same cached ones
    assert {"revenue_growth", "debt_to_equity", "gross_margin"} <= set(recorded)
    assert not {"eps_vs_consensus", "revenue_vs_consensus"} & set(no_consensus)
    assert with_claims == without
    assert with_claims.count("earnings") == 1


@pytest.mark.integration
async def test_nor_a_yahoo_call_for_a_symbol_outside_the_fmp_plan(make_database) -> None:
    fmp_without, yahoo_without, _ = await _run_pipeline(
        await make_database("a.db"), claims=False, fmp_refuses_earnings=True
    )
    fmp_with, yahoo_with, recorded = await _run_pipeline(
        await make_database("b.db"), claims=True, fmp_refuses_earnings=True
    )

    assert "eps_vs_consensus" in recorded and "revenue_vs_consensus" not in recorded
    assert (fmp_with, yahoo_with) == (fmp_without, yahoo_without)
    assert len(yahoo_with) == 1
