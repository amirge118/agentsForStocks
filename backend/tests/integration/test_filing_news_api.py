"""GET /symbols/{symbol}/filing-news through the real container, with a fake ragy."""

from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest

from app.container import build_container
from app.core.config import Settings
from app.main import app
from app.providers.cache import TTLCache
from app.providers.filing_news import FilingNewsClient
from app.providers.http import HttpClient
from app.providers.rate_limit import RateLimiter
from app.providers.retry import RetryPolicy

READY = {
    "status": "ready",
    "checked_at": "2026-12-27T16:10:00Z",
    "digest": {
        "since": "2026-02-23",
        "unconfirmed": 4,
        "lines": [
            {
                "date": "2026-11-09",
                "form": "10-Q",
                "text": "The FTC sued the company.",
                "quotes": ["the FTC filed a complaint"],
                "url": "https://www.sec.gov/a.htm",
            }
        ],
    },
}


@pytest.fixture
async def get(session_factory) -> AsyncIterator[Callable[..., Any]]:
    closers: list[Callable[[], Any]] = []

    async def _get(symbol: str, ragy: httpx.Response | None) -> httpx.Response:
        container = build_container(
            Settings(openviking_enabled=False, ragy_url=""), session_factory
        )
        closers.append(container.aclose)
        assert container.filing_news is None
        if ragy is not None:
            http = HttpClient(
                RateLimiter({}, default_rps=1000),
                TTLCache(60),
                RetryPolicy(max_attempts=1),
                httpx.MockTransport(lambda _: ragy),
            )
            closers.append(http.aclose)
            container.filing_news = FilingNewsClient(http, "http://ragy.test", "k")
        app.state.container = container
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.get(f"/api/v1/symbols/{symbol}/filing-news")

    yield _get
    for close in closers:
        await close()


@pytest.mark.integration
async def test_the_list_and_its_quotes_reach_the_page(get) -> None:
    body = (await get("HIMS", httpx.Response(200, json=READY))).json()
    assert body["status"] == "ready" and body["since"] == "2026-02-23"
    assert body["unconfirmed"] == 4 and body["checked_at"].startswith("2026-12-27")
    assert body["lines"] == READY["digest"]["lines"]  # type: ignore[index]


@pytest.mark.integration
async def test_switched_off_and_not_covered_are_told_apart(get) -> None:
    refused = httpx.Response(404, json={"error": {"code": "not_covered"}})
    assert (await get("HIMS", None)).json()["status"] == "off"
    assert (await get("MSFT", refused)).json()["status"] == "not_covered"


@pytest.mark.integration
async def test_a_failure_is_a_502_without_details(get) -> None:
    response = await get("HIMS", httpx.Response(503, text="postgres is down"))
    assert response.status_code == 502
    assert response.json() == {"detail": "The filing news service is not available now"}
    assert (await get("no such symbol!", None)).status_code == 422


@pytest.mark.unit
async def test_the_service_is_wired_only_with_a_url(session_factory) -> None:
    container = build_container(Settings(ragy_url="http://127.0.0.1:8765"), session_factory)
    try:
        assert isinstance(container.filing_news, FilingNewsClient)
        assert not hasattr(container.agent_context, "filing_news")
    finally:
        await container.aclose()
