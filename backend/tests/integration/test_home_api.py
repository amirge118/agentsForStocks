"""GET /api/v1/home over stored rows (T-55): AAPL, JPM, SPY and invented symbols."""

from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import httpx
import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.api.v1.endpoints import home as home_endpoint
from app.container import build_container
from app.core.config import Settings
from app.main import app
from app.repositories.agent_results import AgentResultRepository
from app.repositories.watchlist import WatchlistRepository
from tests.unit.domain.explanation_cases import RUN, TODAY, apple, bank, fund

OLDER = date(2026, 12, 21)


class _NoProviders:
    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"a stored-rows read reached for {name}")


async def _store(
    factory: async_sessionmaker[AsyncSession],
    symbol: str,
    results: dict[str, Any],
    run_date: date = RUN,
) -> None:
    async with factory() as session:
        repo = AgentResultRepository(session)
        for agent, stored in results.items():
            await repo.upsert(
                agent_type=agent,
                symbol=symbol,
                run_date=run_date,
                run_id="r",
                result=getattr(stored, "result", stored),
            )
        await session.commit()


async def _watch(factory: async_sessionmaker[AsyncSession], *symbols: str) -> None:
    async with factory() as session:
        for symbol in symbols:
            await WatchlistRepository(session).add(symbol)
        await session.commit()


@pytest.fixture
async def client(
    session_factory: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx.AsyncClient]:
    monkeypatch.setattr(home_endpoint, "market_today", lambda: TODAY)
    container = build_container(Settings(openviking_enabled=False), session_factory)
    real_context = container.agent_context
    container.agent_context = _NoProviders()
    app.state.container = container
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as http:
        yield http
    container.agent_context = real_context
    await container.aclose()


@pytest.fixture
async def seeded(session_factory: async_sessionmaker[AsyncSession]) -> None:
    await _watch(session_factory, "SPY", "AAPL", "ZED", "JPM", "QQZ")
    # An older call that the latest one replaces
    await _store(session_factory, "AAPL", {"recommendation": {"action": "SELL"}}, OLDER)
    await _store(session_factory, "AAPL", apple())
    await _store(session_factory, "JPM", bank())
    await _store(session_factory, "SPY", fund())
    await _store(session_factory, "QQZ", {"recommendation": ["not", "an", "object"]})
    # Analysed once, no longer watched: not served
    await _store(session_factory, "GONE", apple())


async def _stocks(client: httpx.AsyncClient) -> dict[str, dict[str, Any]]:
    resp = await client.get("/api/v1/home")
    assert resp.status_code == 200
    return {stock["symbol"]: stock for stock in resp.json()["stocks"]}


@pytest.mark.integration
async def test_a_row_for_every_watched_stock(client: httpx.AsyncClient, seeded: None) -> None:
    body = (await client.get("/api/v1/home")).json()
    assert set(body) == {"as_of", "disclaimer", "stocks"}
    assert body["as_of"] == TODAY.isoformat()
    assert "לא ייעוץ השקעות" in body["disclaimer"]
    assert [s["symbol"] for s in body["stocks"]] == ["SPY", "AAPL", "ZED", "JPM", "QQZ"]
    stocks = {s["symbol"]: s for s in body["stocks"]}
    assert [stocks[s]["state"] for s in ("SPY", "AAPL", "ZED", "JPM")] == [
        "fund",
        "company",
        "no_analysis",
        "company",
    ]

    apple_row = stocks["AAPL"]
    assert apple_row == {
        "symbol": "AAPL",
        "name": "Apple Inc.",
        "state": "company",
        "readable": True,
        "action": "HOLD",
        "score": pytest.approx(34.5),
        "confidence": None,
        "code": "risk_cap",
        "data_date": RUN.isoformat(),
        "sessions_since": 0,
        "line": apple_row["line"],
        "next_report": {
            "date": "2027-01-28",
            "days_left": 32,
            "read_on": RUN.isoformat(),
            "missing": None,
        },
        "day_change": None,
    }
    assert apple_row["line"]["id"] == "call.risk_cap"
    assert stocks["JPM"]["code"] == "model"
    assert stocks["JPM"]["line"]["id"] == "home.model"
    assert stocks["JPM"]["next_report"]["missing"] == "unknown"
    assert stocks["SPY"]["next_report"] is None
    assert stocks["SPY"]["action"] is None
    assert stocks["ZED"]["line"]["text"] == "המניה עוד לא נותחה."


@pytest.mark.integration
async def test_a_malformed_row_costs_only_its_stock(
    client: httpx.AsyncClient, seeded: None
) -> None:
    stocks = await _stocks(client)
    broken = stocks.pop("QQZ")
    assert broken.pop("symbol") == "QQZ"
    assert broken.pop("readable") is False
    assert set(broken.values()) == {None}
    assert all(stock["readable"] and stock["line"] for stock in stocks.values())


@pytest.mark.integration
async def test_the_figures_match_the_stock_page(client: httpx.AsyncClient, seeded: None) -> None:
    stocks = await _stocks(client)
    for symbol in ("AAPL", "SPY"):
        page = (await client.get(f"/api/v1/symbols/{symbol}/explanations")).json()
        assert stocks[symbol]["line"]["text"] == page["call"]["text"]
        assert stocks[symbol]["line"]["figures"] == page["call"]["figures"]


@pytest.mark.integration
async def test_an_empty_list(client: httpx.AsyncClient) -> None:
    resp = await client.get("/api/v1/home")
    assert (resp.status_code, resp.json()["stocks"]) == (200, [])


@pytest.mark.integration
@pytest.mark.parametrize("stocks", [5, 50])
async def test_the_queries_dont_grow_with_the_list(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    db_engine: AsyncEngine,
    stocks: int,
) -> None:
    symbols = [f"ZQ{i}" for i in range(stocks)]
    await _watch(session_factory, *symbols)
    for symbol in symbols:
        await _store(session_factory, symbol, apple())

    statements: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *rest: Any) -> None:
        statements.append(statement)

    event.listen(db_engine.sync_engine, "before_cursor_execute", record)
    try:
        assert len(await _stocks(client)) == stocks
    finally:
        event.remove(db_engine.sync_engine, "before_cursor_execute", record)

    assert len(statements) == 2
    # Only the list and its stored results: nothing about holdings is even read
    assert "FROM watchlist" in statements[0]
    assert "FROM agent_results" in statements[1]
    assert not any("portfolio" in s or "daily_closes" in s for s in statements)


@pytest.mark.integration
async def test_it_needs_the_api_key(session_factory: async_sessionmaker[AsyncSession]) -> None:
    container = build_container(
        Settings(openviking_enabled=False, api_keys="k" * 32), session_factory
    )
    app.state.container = container
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as http:
        assert (await http.get("/api/v1/home")).status_code == 401
        ok = await http.get("/api/v1/home", headers={"X-API-Key": "k" * 32})
        assert ok.status_code == 200
    await container.aclose()


@pytest.mark.integration
async def test_provider_text_leaves_cleaned(
    client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    await _watch(session_factory, "ZED")
    # A lone surrogate would break the encoding of the whole response
    name = "<script>x</script>\u202e \ud800Ltd"
    await _store(session_factory, "ZED", {"broad_analysis": {"company_name": name}})
    stock = (await _stocks(client))["ZED"]
    assert stock["name"] == "[script]x[/script] Ltd"
