"""GET /symbols/{symbol}/inventory over SQLite (T-40)."""

from collections.abc import AsyncIterator
from datetime import date, timedelta
from typing import Any

import httpx
import pytest

from app.container import build_container
from app.core.config import Settings
from app.domain.inventory.catalog import BLOCKS
from app.main import app
from app.repositories.agent_results import AgentResultRepository
from tests.unit.domain.inventory_cases import full_results

KEY = "k" * 32
DAY = date(2026, 12, 24)
pytestmark = pytest.mark.integration


@pytest.fixture
async def api(session_factory) -> AsyncIterator[httpx.AsyncClient]:
    settings = Settings(openviking_enabled=False, api_keys=KEY)
    container = build_container(settings, session_factory)
    app.state.container = container
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"X-API-Key": KEY},
    ) as client:
        yield client
    await container.aclose()


async def store(session_factory, rows: list[tuple[str, date, Any]], symbol: str = "AAPL") -> None:
    async with session_factory() as session:
        repo = AgentResultRepository(session)
        for agent, day, result in rows:
            await repo.upsert(
                agent_type=agent, symbol=symbol, run_date=day, run_id="r", result=result
            )
        await session.commit()


async def blocks(api: httpx.AsyncClient) -> dict[str, dict[str, Any]]:
    response = await api.get("/api/v1/symbols/aapl/inventory")
    assert response.status_code == 200, response.text
    return {block["id"]: block for block in response.json()["blocks"]}


async def test_every_block_with_its_status_and_date(api, session_factory) -> None:
    results = full_results()
    results["moat"]["reused_from"] = "2026-10-30"
    await store(session_factory, [(name, DAY, result) for name, result in results.items()])

    body = (await api.get("/api/v1/symbols/aapl/inventory")).json()

    assert (body["symbol"], body["run_date"]) == ("AAPL", "2026-12-24")
    assert [b["id"] for b in body["blocks"]] == [b.id for b in BLOCKS]
    found = await blocks(api)
    assert found["moat.gross_margin"] == {
        "id": "moat.gross_margin",
        "title": "רווח גולמי ממוצע",
        "question": "business",
        "agent": "moat",
        "figures": ["avg_gross_margin"],
        "status": "shown",
        "reason": None,
        "reason_text": None,
        "data_date": "2026-10-30",
        "drawing": "native",
        "sentences": ["business.gross_margin"],
    }
    assert found["earnings.reaction"]["status"] == "stored_not_shown"
    assert found["risk.risk_factors"]["status"] == "fetched_not_stored"
    assert found["outcome_review.lessons"]["status"] == "shown"


async def test_the_newest_lesson_is_shown_after_a_quiet_day(api, session_factory) -> None:
    results = full_results()
    quiet = {**results["outcome_review"], "lessons": []}
    await store(
        session_factory,
        [
            ("outcome_review", DAY - timedelta(days=1), results["outcome_review"]),
            ("outcome_review", DAY, quiet),
        ],
    )

    block = (await blocks(api))["outcome_review.lessons"]

    assert (block["status"], block["data_date"]) == ("shown", "2026-12-23")


@pytest.mark.parametrize("junk", [["a", "list"], "text", 7, None, {"signal": ["x"]}])
async def test_malformed_stored_json_is_a_status_not_an_error(api, session_factory, junk) -> None:
    await store(session_factory, [(name, DAY, junk) for name in full_results()])

    found = await blocks(api)

    assert {b["status"] for b in found.values()} <= {"missing", "fetched_not_stored"}
    assert found["moat.gross_margin"]["reason"] == "unknown"


async def test_junk_inside_the_fields_is_not_an_error(api, session_factory) -> None:
    results = full_results()
    for result in results.values():
        for key in result:
            result[key] = {"a": [10**30, None, "x", {}]}
    await store(session_factory, [(name, DAY, result) for name, result in results.items()])

    await blocks(api)


async def test_a_symbol_never_analysed(api) -> None:
    response = await api.get("/api/v1/symbols/NVDA/inventory")
    assert response.status_code == 404


async def test_a_bad_symbol(api) -> None:
    assert (await api.get("/api/v1/symbols/x;y/inventory")).status_code == 422


async def test_no_key_no_inventory(api) -> None:
    response = await api.get("/api/v1/symbols/AAPL/inventory", headers={"X-API-Key": "wrong"})
    assert response.status_code == 401


@pytest.mark.parametrize("junk", [["a", "list"], "text", 7, None])
async def test_explanations_read_a_row_that_is_not_an_object_as_empty(
    api, session_factory, junk
) -> None:
    await store(session_factory, [(name, DAY, junk) for name in full_results()])

    response = await api.get("/api/v1/symbols/AAPL/explanations")

    assert response.status_code == 200, response.text
    await store(session_factory, [(name, DAY, {}) for name in full_results()])
    assert response.json() == (await api.get("/api/v1/symbols/AAPL/explanations")).json()
