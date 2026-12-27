"""
What a company filed with the SEC since its annual report — a list written by the local
ragy service (its own repository, `ragy serve`) and only read here. Off unless RAGY_URL is set.

For the stock page only. In ragy's test X-30 the same list turned three of four neutral
`risk` signals bearish, so it is wired to the API and never to `AgentContext`.

The lines are model text about third-party filings: shown as plain text, and a link
survives only when it leads to the SEC.
"""

import json
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.core.symbols import validate_symbol
from app.providers.errors import ProviderError
from app.providers.http import HttpClient

SEC_ARCHIVE = "https://www.sec.gov/"

NewsStatus = Literal["ready", "out_of_date", "not_prepared", "not_covered"]


class NewsLine(BaseModel):
    date: date
    form: str = Field(max_length=20)
    text: str = Field(min_length=1, max_length=1000)
    quotes: list[Annotated[str, Field(max_length=2000)]] = Field(max_length=10)
    url: str | None = None

    @field_validator("url")
    @classmethod
    def _only_the_sec(cls, url: str | None) -> str | None:
        return url if url and url.startswith(SEC_ARCHIVE) else None


class NewsDigest(BaseModel):
    since: date  # filing date of the annual report
    unconfirmed: int = Field(ge=0)  # statements that failed ragy's quote check
    lines: list[NewsLine] = Field(max_length=100)


class FilingNews(BaseModel):
    status: NewsStatus
    checked_at: datetime | None = None  # when ragy last looked for new filings
    digest: NewsDigest | None = None


class FilingNewsClient:
    def __init__(self, http: HttpClient, base_url: str, api_key: str) -> None:
        self._http = http
        self._url = f"{base_url.rstrip('/')}/v1/digest"
        self._headers = {"X-API-Key": api_key}

    async def get(self, symbol: str) -> FilingNews:
        """Raises ProviderError when ragy is down or its reply can't be used."""
        params = {"ticker": validate_symbol(symbol)}
        try:
            reply = await self._http.get_json(self._url, params=params, headers=self._headers)
            news = FilingNews.model_validate(reply)
        except ProviderError as exc:
            if exc.status == 404 and '"not_covered"' in exc.body:
                return FilingNews(status="not_covered")
            raise
        except (ValidationError, json.JSONDecodeError) as exc:
            # The type only: a validation error quotes the reply
            raise ProviderError(f"Unusable reply from ragy ({type(exc).__name__})") from None
        if news.digest is None and news.status in ("ready", "out_of_date"):
            raise ProviderError("Unusable reply from ragy (no digest)")
        return news
