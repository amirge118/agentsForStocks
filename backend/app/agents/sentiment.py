"""SentimentAgent — insider trades (30%) + Claude-classified news headlines (70%)."""

import asyncio
from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.agents.base import Agent, AnalysisResult, quant_fallback
from app.agents.evidence import Day, Figure, Label, Link, Title, finite
from app.agents.formatting import knowledge_block
from app.agents.registry import register_agent
from app.domain.sentiment import (
    Headline,
    InsiderDecision,
    SentimentScore,
    blend,
    headline_items,
    insider_decisions,
    score_insider_trades,
)
from app.domain.signals import SignalLabel
from app.llm.untrusted import untrusted_items

HEADLINE_CHARS = 300
_TRADES_STORED = 10


class ComponentView(BaseModel):
    signal: SignalLabel
    confidence: float = Field(ge=0.0, le=100.0)
    detail: str


class HeadlineRow(BaseModel):
    title: Title = None
    publisher: Label = None
    date: Day = None
    link: Link = None  # http(s) only


class InsiderTradeRow(BaseModel):
    """One scored decision: a person's buys (or sells) of one day, price tranches summed."""

    date: Day = None
    name: Label = None
    role: Label = None
    side: Literal["buy", "sell"]
    shares: Figure = None
    value: Figure = None  # USD


class SentimentEvidence(BaseModel):
    headlines: list[HeadlineRow] = Field(default_factory=list)
    insider_trades: list[InsiderTradeRow] = Field(default_factory=list)  # newest first


class SentimentResult(AnalysisResult):
    insider: ComponentView
    news: ComponentView
    evidence: SentimentEvidence | None = None  # None: stored before evidence was collected


@dataclass(frozen=True)
class SentimentData:
    insider_trades: list[dict]
    headlines: list[Headline]


@register_agent("sentiment", description="Insider trading + news headline sentiment")
class SentimentAgent(Agent[SentimentData, SentimentResult]):
    result_model = SentimentResult

    async def fetch(self, symbol: str, run_date: date) -> SentimentData:
        trades, news = await asyncio.gather(
            self.ctx.yfinance.get_insider_transactions(symbol),
            self.ctx.yfinance.get_news(symbol),
        )
        if not trades:  # Yahoo blocked or empty: the same trades, from the SEC's Form 4s
            trades = await self.ctx.edgar.get_insider_transactions(symbol)
        return SentimentData(insider_trades=trades, headlines=headline_items(news))

    async def analyze(self, symbol: str, data: SentimentData, memory: list[str]) -> SentimentResult:
        insider = score_insider_trades(data.insider_trades)
        news = await self._classify_news(symbol, [h.title for h in data.headlines])
        combined = blend(insider, news)

        judgement = await self.judge(
            f"""Symbol: {symbol}
Insider trading: {insider.signal} ({insider.confidence:.0f}%) — {insider.detail}
News sentiment:  {news.signal} ({news.confidence:.0f}%) — {news.detail}
Weighted composite (insider 30% / news 70%): {combined.signal} ({combined.confidence:.0f}%)

{knowledge_block(memory)}""",
            fallback=quant_fallback(combined.signal, combined.confidence, "insider/news blend"),
        )
        return SentimentResult.from_judgement(
            "Sentiment",
            judgement,
            insider=ComponentView(**vars(insider)),
            news=ComponentView(**vars(news)),
            evidence=_evidence(data),
        )

    async def _classify_news(self, symbol: str, titles: list[str]) -> SentimentScore:
        if not titles:
            return SentimentScore("neutral", 50.0, "No news available")
        bullet_list = "\n".join(f"- {t}" for t in untrusted_items("news", titles, HEADLINE_CHARS))
        unavailable = NewsSentiment(signal="neutral", confidence=50.0, reasoning="unavailable")
        result = await self.ask(
            f"Company: {symbol}\nHeadlines:\n{bullet_list}",
            schema=NewsSentiment,
            fallback=unavailable,
            prompt_name="news_sentiment",
            max_tokens=256,
        )
        if result is unavailable:
            return SentimentScore("neutral", 50.0, "News classification unavailable")
        return SentimentScore(result.signal, result.confidence, f"{len(titles)} headlines analyzed")


def _evidence(data: SentimentData) -> SentimentEvidence:
    rows = [
        HeadlineRow(title=h.title, publisher=h.publisher, date=h.published, link=h.link)
        for h in data.headlines
    ]
    trades = [_trade_row(d) for d in insider_decisions(data.insider_trades)]
    trades.sort(key=lambda t: t.date or "", reverse=True)
    return SentimentEvidence(
        headlines=[r for r in rows if r.title], insider_trades=trades[:_TRADES_STORED]
    )


def _trade_row(decision: InsiderDecision) -> InsiderTradeRow:
    first = decision.rows[0]
    return InsiderTradeRow(
        date=decision.when,
        name=first.get("Insider"),
        role=first.get("Position"),
        side="buy" if decision.is_buy else "sell",
        shares=_total(decision.rows, "Shares"),
        value=_total(decision.rows, "Value"),
    )


def _total(rows: tuple[dict, ...], key: str) -> float | None:
    """The sum over the tranches; None when any of them doesn't report it."""
    figures = [figure for row in rows if (figure := finite(row.get(key))) is not None]
    return sum(figures) if len(figures) == len(rows) else None


class NewsSentiment(BaseModel):
    signal: SignalLabel
    confidence: float = Field(ge=0.0, le=100.0)
    reasoning: str
