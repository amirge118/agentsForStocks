"""GET /classifications and PUT / DELETE /symbols/{symbol}/classification over SQLite (T-63)."""

import logging
from collections.abc import AsyncIterator
from datetime import date
from typing import Any

import pytest
from sqlalchemy.exc import OperationalError

from app.main import app
from app.models.symbol_classification import SymbolClassification
from app.repositories.symbol_classifications import SymbolClassificationRepository
from app.repositories.watchlist import WatchlistRepository
from tests.integration.test_inventory_api import api, store  # noqa: F401

pytestmark = pytest.mark.integration

LIST = "/api/v1/classifications"
DAY = date(2026, 12, 28)
NICHE = "Zqx niche"


def url(symbol: str = "AAPL") -> str:
    return f"/api/v1/symbols/{symbol}/classification"


@pytest.fixture
async def watched(api, session_factory) -> None:  # noqa: F811
    async with session_factory() as session:
        for symbol in ("AAPL", "JPM", "SPY"):
            await WatchlistRepository(session).add(symbol)
        await session.commit()
    for symbol, sector, industry, quote in (
        ("AAPL", "Technology", "Consumer Electronics", "EQUITY"),
        ("JPM", "Financial Services", "Banks - Diversified", "EQUITY"),
    ):
        await analysed(session_factory, symbol, sector, industry, quote)
    await store(
        session_factory,
        [("market_scanner", DAY, {"evidence": {"quote_type": "ETF"}})],
        symbol="SPY",
    )


async def analysed(session_factory, symbol, sector, industry, quote="EQUITY") -> None:
    await store(
        session_factory,
        [
            ("broad_analysis", DAY, {"sector": sector, "industry": industry}),
            ("market_scanner", DAY, {"evidence": {"quote_type": quote}}),
        ],
        symbol=symbol,
    )


async def saved(session_factory, symbol: str = "AAPL") -> tuple[str | None, str | None] | None:
    async with session_factory() as session:
        row = await session.get(SymbolClassification, symbol)
        return (row.sector, row.niche) if row else None


async def stocks(api) -> dict[str, dict[str, Any]]:  # noqa: F811
    response = await api.get(LIST)
    assert response.status_code == 200, response.text
    return {stock["symbol"]: stock for stock in response.json()["stocks"]}


async def test_every_watched_stock_in_the_lists_order(api, watched) -> None:  # noqa: F811
    body = (await api.get(LIST)).json()

    assert [s["symbol"] for s in body["stocks"]] == ["AAPL", "JPM", "SPY"]
    assert body["stocks"][0] == {
        "symbol": "AAPL",
        "sector": "technology",
        "sector_label": "טכנולוגיה",
        "user_sector": None,
        "niche": None,
        "provider_sector": "Technology",
        "provider_industry": "Consumer Electronics",
        "corrected": False,
    }
    assert [s["sector"] for s in body["stocks"][1:]] == ["financial_services", "fund"]
    assert len(body["sectors"]) == 13
    assert body["sectors"][0] == {"key": "technology", "label": "טכנולוגיה"}
    assert [s["key"] for s in body["sectors"][-2:]] == ["fund", "unclassified"]


async def test_save_replace_and_remove(api, watched, session_factory) -> None:  # noqa: F811
    put = await api.put(url("aapl"), json={"sector": "energy", "niche": f"  {NICHE} "})

    assert put.status_code == 200, put.text
    assert put.json() == {
        "symbol": "AAPL",
        "sector": "energy",
        "sector_label": "אנרגיה",
        "user_sector": "energy",
        "niche": NICHE,
        "provider_sector": "Technology",
        "provider_industry": "Consumer Electronics",
        "corrected": True,
    }
    assert (await stocks(api))["AAPL"] == put.json()

    # PUT is the whole correction: what is left out is removed
    assert (await api.put(url(), json={"niche": NICHE})).json()["sector"] == "technology"
    assert await saved(session_factory) == (None, NICHE)
    await api.put(url(), json={"sector": "energy", "niche": "   "})
    assert await saved(session_factory) == ("energy", None)

    assert (await api.delete(url())).status_code == 204
    assert await saved(session_factory) is None
    assert (await stocks(api))["AAPL"]["corrected"] is False
    assert (await api.delete(url())).status_code == 204  # nothing to remove is fine


async def test_a_fund_takes_a_niche_only(api, watched, session_factory) -> None:  # noqa: F811
    refused = await api.put(url("SPY"), json={"sector": "energy", "niche": NICHE})
    assert (refused.status_code, refused.json()) == (422, {"detail": "A fund takes a niche only"})
    assert await saved(session_factory, "SPY") is None

    kept = (await api.put(url("SPY"), json={"niche": NICHE})).json()
    assert (kept["sector"], kept["niche"], kept["corrected"]) == ("fund", NICHE, True)


BAD_BODY = "Expected {sector, niche}: sector is one of the 11 keys or null, niche a string or null"
ONE_LINE = "A niche is one line, without control or direction characters"


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        ({"sector": "fund"}, BAD_BODY),
        ({"sector": "unclassified"}, BAD_BODY),
        ({"sector": "Technology"}, BAD_BODY),
        ({"sector": ""}, BAD_BODY),
        ({"sector": 3}, BAD_BODY),
        ({"niche": 3}, BAD_BODY),
        ({"sector": "energy", "more": 1}, BAD_BODY),
        ([], BAD_BODY),
        ({}, "Give a sector, a niche or both"),
        ({"sector": None, "niche": None}, "Give a sector, a niche or both"),
        ({"niche": "  "}, "Give a sector, a niche or both"),
        ({"niche": "x" * 41}, "A niche is at most 40 characters"),
        ({"sector": "energy", "niche": "a\nb"}, ONE_LINE),
        ({"sector": "energy", "niche": "ab\n"}, ONE_LINE),
        ({"niche": "a\u0007b"}, ONE_LINE),
        ({"niche": "a\u202eb"}, ONE_LINE),
    ],
)
async def test_a_refusal_changes_nothing(
    api, watched, session_factory, body, detail  # noqa: F811
) -> None:
    await api.put(url(), json={"sector": "utilities", "niche": "before"})

    response = await api.put(url(), json=body)

    assert (response.status_code, response.json()) == (422, {"detail": detail})
    assert await saved(session_factory) == ("utilities", "before")


async def test_forty_characters_after_trimming(api, watched) -> None:  # noqa: F811
    response = await api.put(url(), json={"niche": f" {'x' * 40} "})
    assert (response.status_code, response.json()["niche"]) == (200, "x" * 40)


@pytest.mark.parametrize(
    "content", [b"{not json", b"", b"null", b'{"niche": "\\ud800"}', b"\xff\xfe"]
)
async def test_a_malformed_body_is_a_client_error(api, watched, content) -> None:  # noqa: F811
    response = await api.put(url(), content=content, headers={"Content-Type": "application/json"})
    assert response.status_code in (400, 422), response.text


async def test_a_body_over_the_limit_is_refused(
    api, watched, session_factory  # noqa: F811
) -> None:
    async def chunks() -> AsyncIterator[bytes]:
        yield b'{"niche": "'
        for _ in range(8):
            yield b"x" * 1024
        yield b'"}'

    response = await api.put(url(), content=chunks(), headers={"Content-Type": "application/json"})

    assert response.status_code == 413
    assert await saved(session_factory) is None


@pytest.mark.parametrize("method", ["put", "delete"])
async def test_a_stock_that_isnt_watched(
    api, watched, session_factory, method  # noqa: F811
) -> None:
    body = {"json": {"sector": "energy"}} if method == "put" else {}

    response = await api.request(method, url("NVDA"), **body)

    assert response.status_code == 404
    assert await saved(session_factory, "NVDA") is None


async def test_a_bad_symbol(api, watched) -> None:  # noqa: F811
    assert (await api.put(url("x;y"), json={"sector": "energy"})).status_code == 422
    assert (await api.delete(url("x;y"))).status_code == 422


@pytest.mark.parametrize(("method", "path"), [("get", LIST), ("put", url()), ("delete", url())])
async def test_no_key_no_classification(
    api, watched, session_factory, method, path  # noqa: F811
) -> None:
    await api.put(url(), json={"sector": "utilities"})
    body = {"json": {"sector": "energy"}} if method == "put" else {}

    response = await api.request(method, path, headers={"X-API-Key": "wrong"}, **body)

    assert response.status_code == 401
    assert await saved(session_factory) == ("utilities", None)


async def test_a_correction_survives_leaving_the_list(
    api, watched, session_factory  # noqa: F811
) -> None:
    await api.put(url(), json={"sector": "energy", "niche": NICHE})

    assert (await api.delete("/api/v1/watchlist/AAPL")).status_code == 204
    assert "AAPL" not in await stocks(api)
    assert await saved(session_factory) == ("energy", NICHE)
    assert (await api.delete(url())).status_code == 404  # nobody edits what isn't shown
    assert await saved(session_factory) == ("energy", NICHE)

    async with session_factory() as session:
        await WatchlistRepository(session).add("AAPL")
        await session.commit()
    back = (await stocks(api))["AAPL"]
    assert (back["sector"], back["niche"], back["corrected"]) == ("energy", NICHE, True)


async def test_a_new_provider_label_shows_beside_the_correction(
    api, watched, session_factory  # noqa: F811
) -> None:
    await api.put(url(), json={"sector": "energy"})

    await analysed(session_factory, "AAPL", "Industrials", "Machinery")

    found = (await stocks(api))["AAPL"]
    assert (found["sector"], found["provider_sector"]) == ("energy", "Industrials")


async def test_nothing_the_user_wrote_is_logged(api, watched, caplog) -> None:  # noqa: F811
    with caplog.at_level(logging.DEBUG):
        await api.put(url("JPM"), json={"sector": "real_estate", "niche": NICHE})
        await api.put(url("JPM"), json={"niche": "Zqx" * 30})
        await api.delete(url("JPM"))

    ours = [r for r in caplog.records if r.name.startswith("app.")]
    assert ours, "the requests are still logged"
    written = " ".join(f"{r.getMessage()} {vars(r)}" for r in ours)
    for private in ("JPM", "Zqx", "real_estate"):
        assert private not in written
    assert "/api/v1/symbols/{symbol}/classification" in written


@pytest.mark.parametrize("method", ["put", "delete"])
async def test_a_failed_write_says_nothing_about_what_was_written(
    api, watched, monkeypatch, caplog, method  # noqa: F811
) -> None:
    async def fail(*args: Any, **kwargs: Any) -> None:
        raise OperationalError("INSERT", ("JPM", NICHE), Exception("JPM down"))

    monkeypatch.setattr(SymbolClassificationRepository, "save", fail)
    monkeypatch.setattr(SymbolClassificationRepository, "delete", fail)
    body = {"json": {"niche": NICHE}} if method == "put" else {}

    with caplog.at_level(logging.DEBUG):
        response = await api.request(method, url("JPM"), **body)

    assert (response.status_code, response.json()) == (
        503,
        {"detail": "The classification couldn't be saved"},
    )
    ours = [r for r in caplog.records if r.name.startswith("app.")]
    assert any(r.getMessage() == "Classification write failed" for r in ours)
    assert not [r for r in ours if r.exc_info]
    written = " ".join(f"{r.getMessage()} {vars(r)}" for r in ours)
    assert "JPM" not in written and NICHE not in written


def test_the_contract_declares_the_errors_as_sent() -> None:
    declared = app.openapi()["paths"]["/api/v1/symbols/{symbol}/classification"]
    for method, codes in (("put", ("404", "413", "422", "503")), ("delete", ("404", "503"))):
        for code in codes:
            schema = declared[method]["responses"][code]["content"]["application/json"]["schema"]
            assert schema["$ref"].endswith("/ErrorOut"), (method, code)
