"""GET / PUT / DELETE /layouts/stock over SQLite, and the inventory that follows it (T-43)."""

import logging
from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest

from app.domain.inventory.layout import DEFAULT_LAYOUT
from app.main import app
from app.models.page_layout import PageLayout
from tests.integration.test_inventory_api import api, blocks, store  # noqa: F401
from tests.unit.domain.inventory_cases import full_results

pytestmark = pytest.mark.integration

URL = "/api/v1/layouts/stock"
BAD_BODY = "Expected {blocks: [...]}: at most 100 block ids of at most 64 characters"


async def saved(session_factory) -> list[str] | None:
    async with session_factory() as session:
        row = await session.get(PageLayout, "stock")
        return row.blocks if row else None


async def test_the_default_before_anything_is_saved(api) -> None:  # noqa: F811
    response = await api.get(URL)
    assert response.json() == {"blocks": list(DEFAULT_LAYOUT), "is_default": True}


async def test_save_read_back_in_order_and_reset(api, session_factory) -> None:  # noqa: F811
    wanted = {"blocks": ["risk.beta", "earnings.reaction", "moat.gross_margin"]}

    put = await api.put(URL, json=wanted)

    assert (put.status_code, put.json()) == (200, {**wanted, "is_default": False})
    assert (await api.get(URL)).json() == {**wanted, "is_default": False}

    assert (await api.delete(URL)).status_code == 204
    assert (await api.get(URL)).json()["is_default"] is True
    assert await saved(session_factory) is None
    assert (await api.delete(URL)).status_code == 204  # twice is fine


async def test_the_last_of_two_writes_wins(api, session_factory) -> None:  # noqa: F811
    await api.put(URL, json={"blocks": ["risk.beta", "risk.debt"]})
    await api.put(URL, json={"blocks": ["risk.debt"]})

    assert await saved(session_factory) == ["risk.debt"]
    await api.put(URL, json={"blocks": []})  # everything removed is a layout too
    assert (await api.get(URL)).json() == {"blocks": [], "is_default": False}


@pytest.mark.parametrize(
    "body",
    [
        {"blocks": ["nope.block"]},
        {"blocks": ["risk.beta", "risk.beta"]},
        {"blocks": ["risk.risk_factors"]},
        {"blocks": ["market_scanner.price"]},
        {"blocks": [f"a.{i}" for i in range(101)]},
        {"blocks": ["x" * 65]},
        {"blocks": "risk.beta"},
        {"blocks": [1]},
        {"blocks": [], "more": 1},
        {},
        [],
    ],
)
async def test_a_bad_write_is_422_and_saves_nothing(
    api, session_factory, body  # noqa: F811
) -> None:
    await api.put(URL, json={"blocks": ["risk.debt"]})

    response = await api.put(URL, json=body)

    assert response.status_code == 422, response.text
    assert isinstance(response.json()["detail"], str)
    assert await saved(session_factory) == ["risk.debt"]


@pytest.mark.parametrize(
    "content", [b"{not json", b"", b"null", b'{"blocks": ["\\ud800"]}', b"\xff\xfe"]
)
async def test_a_malformed_body_is_a_client_error(api, content) -> None:  # noqa: F811
    response = await api.put(URL, content=content, headers={"Content-Type": "application/json"})
    assert response.status_code in (400, 422), response.text


@pytest.mark.parametrize(
    ("blocks", "detail"),
    [
        ([f"a.{i}" for i in range(101)], BAD_BODY),
        ([f"a.{i}" for i in range(100)], "Unknown block id"),
        (["x" * 65], BAD_BODY),
        (["x" * 64], "Unknown block id"),
    ],
)
async def test_the_limits_on_the_list_and_on_an_id(api, blocks, detail) -> None:  # noqa: F811
    response = await api.put(URL, json={"blocks": blocks})
    assert (response.status_code, response.json()) == (422, {"detail": detail})


async def test_a_chunked_body_over_the_limit_is_refused(api, session_factory) -> None:  # noqa: F811
    async def chunks() -> AsyncIterator[bytes]:
        yield b'{"blocks": ["'
        for _ in range(20):
            yield b"x" * 1024
        yield b'"]}'

    response = await api.put(URL, content=chunks(), headers={"Content-Type": "application/json"})

    assert "content-length" not in response.request.headers
    assert response.status_code == 413
    assert await saved(session_factory) is None


async def test_a_client_that_leaves_mid_body_is_no_error(api, caplog) -> None:  # noqa: F811
    messages: list[dict[str, Any]] = [
        {"type": "http.request", "body": b'{"blocks": [', "more_body": True}
    ]
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return messages.pop(0) if messages else {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "PUT",
        "scheme": "http",
        "path": URL,
        "raw_path": URL.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"content-type", b"application/json")],
        "client": ("127.0.0.1", 1),
        "server": ("test", 80),
    }
    with caplog.at_level(logging.INFO):
        await app(scope, receive, send)

    assert sent[0]["status"] == 400
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert f"HTTP PUT {URL} 400" in caplog.text


async def test_a_body_over_the_limit_is_refused(api, session_factory) -> None:  # noqa: F811
    response = await api.put(URL, json={"blocks": ["x" * 20_000]})
    assert response.status_code == 413
    assert await saved(session_factory) is None


@pytest.mark.parametrize("method", ["get", "put", "delete"])
async def test_no_key_no_layout(api, session_factory, method) -> None:  # noqa: F811
    await api.put(URL, json={"blocks": ["risk.debt"]})
    body = {"json": {"blocks": []}} if method == "put" else {}

    response = await api.request(method, URL, headers={"X-API-Key": "wrong"}, **body)

    assert response.status_code == 401
    assert await saved(session_factory) == ["risk.debt"]


async def test_a_saved_block_that_no_longer_exists(
    api, session_factory, caplog  # noqa: F811
) -> None:
    async with session_factory() as session:
        session.add(PageLayout(page="stock", blocks=["gone.block", "risk.debt"]))
        await session.commit()

    with caplog.at_level(logging.WARNING):
        body = (await api.get(URL)).json()

    assert body == {"blocks": ["risk.debt"], "is_default": False}
    assert "unknown block ids skipped" in caplog.text
    assert await saved(session_factory) == ["gone.block", "risk.debt"]  # until the next save


async def test_the_inventory_follows_the_saved_layout(api, session_factory) -> None:  # noqa: F811
    day = date(2026, 12, 24)
    await store(session_factory, [(name, day, result) for name, result in full_results().items()])
    default = await blocks(api)
    assert default["moat.gross_margin"]["status"] == "shown"
    assert default["earnings.reaction"]["status"] == "stored_not_shown"
    assert default["earnings.reaction"]["drawing"] == "card"
    assert default["moat.gross_margin"]["sentences"] == ["business.gross_margin"]

    await api.put(URL, json={"blocks": ["earnings.reaction"]})

    changed = await blocks(api)
    assert changed["moat.gross_margin"]["status"] == "stored_not_shown"
    assert changed["earnings.reaction"]["status"] == "shown"

    await api.delete(URL)
    assert await blocks(api) == default


@pytest.mark.parametrize("code", ["400", "413", "422"])
def test_the_contract_declares_the_errors_as_sent(code) -> None:
    declared = app.openapi()["paths"][URL]["put"]["responses"][code]
    assert declared["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorOut")
