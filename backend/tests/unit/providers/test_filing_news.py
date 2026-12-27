from pathlib import Path

import httpx
import pytest

from app.providers.errors import ProviderError
from app.providers.filing_news import FilingNewsClient

APP = Path(__file__).parents[3] / "app"
KEY = "k" * 32
LINE = {
    "date": "2026-11-09",
    "form": "10-Q",
    "section": "II-1A",
    "text": "The FTC sued the company in July 2026.",
    "quotes": ["the FTC filed a complaint"],
    "url": "https://www.sec.gov/Archives/edgar/data/1/2/a.htm",
}


def _reply(status: str = "ready", **line: object) -> dict:
    digest = {
        "since": "2026-02-23",
        "made_at": "2026-12-27T16:20:00Z",
        "unconfirmed": 4,
        "lines": [LINE | line],
    }
    return {
        "ticker": "HIMS",
        "status": status,
        "checked_at": "2026-12-27T16:10:00Z",
        "digest": None if status == "not_prepared" else digest,
    }


def _client(make_http, answer, seen: list[httpx.Request] | None = None) -> FilingNewsClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return answer if isinstance(answer, httpx.Response) else httpx.Response(200, json=answer)

    return FilingNewsClient(make_http(handler), "http://ragy.test/", KEY)


@pytest.mark.unit
async def test_the_list_is_read_with_the_key_and_the_ticker(make_http) -> None:
    seen: list[httpx.Request] = []
    news = await _client(make_http, _reply(), seen).get("hims")

    assert news.status == "ready" and news.digest is not None
    assert news.digest.unconfirmed == 4 and news.digest.lines[0].url == LINE["url"]
    assert [(r.url.path, r.url.params["ticker"], r.headers["X-API-Key"]) for r in seen] == [
        ("/v1/digest", "HIMS", KEY)
    ]


@pytest.mark.unit
@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "http://www.sec.gov/a.htm",
        "https://www.sec.gov.evil.test/a.htm",
        "https://evil.test/?https://www.sec.gov/",
        None,
    ],
)
async def test_a_link_that_does_not_lead_to_the_sec_is_dropped(make_http, url) -> None:
    news = await _client(make_http, _reply(url=url)).get("HIMS")
    assert news.digest is not None and news.digest.lines[0].url is None


@pytest.mark.unit
@pytest.mark.parametrize("status", ["out_of_date", "not_prepared"])
async def test_other_states_pass_through(make_http, status) -> None:
    news = await _client(make_http, _reply(status)).get("HIMS")
    assert news.status == status and (news.digest is None) == (status == "not_prepared")


@pytest.mark.unit
async def test_a_company_ragy_does_not_hold_is_not_a_failure(make_http) -> None:
    body = {"error": {"code": "not_covered", "message": "No filings.", "request_id": "1"}}
    news = await _client(make_http, httpx.Response(404, json=body)).get("MSFT")
    assert news.status == "not_covered" and news.digest is None


@pytest.mark.unit
@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(404, json={"detail": "Not Found"}),  # an older ragy without the endpoint
        httpx.Response(401, json={"error": {"code": "unauthorized"}}),
        httpx.Response(503),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json={"status": "fine"}),
        httpx.Response(200, json=_reply() | {"digest": None}),
        httpx.Response(200, json=_reply(text="SECRET" * 1000)),
    ],
)
async def test_an_unusable_reply_is_an_error_and_never_no_news(make_http, answer) -> None:
    with pytest.raises(ProviderError) as error:
        await _client(make_http, answer).get("HIMS")
    assert "SECRET" not in str(error.value)


@pytest.mark.unit
def test_no_agent_or_prompt_can_reach_the_list() -> None:
    """It leans to bad news and moved `risk` to bearish (ragy X-30): for the page only."""
    readers = [
        path.name
        for folder in ("agents", "llm", "pipeline", "knowledge")
        for path in (APP / folder).rglob("*.py")
        if "filing_news" in path.read_text(encoding="utf-8")
    ]
    assert readers == []
