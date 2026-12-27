"""
GrowthAgent — growth potential from earnings-call transcripts and analyst estimates (FMP).

Transcripts are not in FMP's free plan: without one, management's own account of
the latest quarter — the earnings release filed with the SEC (8-K, Exhibit 99.1) —
takes its place, so the agent isn't left with estimates alone.
"""

import asyncio
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, Field

from app.agents.base import Agent, AnalysisResult, neutral_fallback
from app.agents.contracts import when_missing
from app.agents.evidence import Count, Day, Figure, Label
from app.agents.formatting import iso_day, knowledge_block, num, plain_number
from app.agents.registry import register_agent
from app.domain.claims import ClaimDraft, Consensus, NoClaim, versus_consensus
from app.domain.financials import yearly_revenue_growth
from app.llm.untrusted import sanitize, untrusted

_TRANSCRIPTS_IN_PROMPT = 2
_TRANSCRIPT_CHARS = 5_000
_ESTIMATES_IN_PROMPT = 4
NO_ESTIMATES_MAX_CONFIDENCE = 60.0  # the past and one quarter's account, no forward view


class EstimateRow(BaseModel):
    period: Label = None  # "current fiscal year" (Yahoo) or a fiscal year, "2027" (FMP)
    revenue_avg: Figure = None
    eps_avg: Figure = None
    analysts: Count = None


class RevenueGrowthRow(BaseModel):
    year: Label = None
    growth: Figure = None  # fraction, against the year before


class SourceDocument(BaseModel):
    """Which document the model read. Its text is not stored."""

    source: Label = None
    date: Day = None
    quarter: Count = None
    year: Count = None


class GrowthEvidence(BaseModel):
    estimates: list[EstimateRow] = Field(default_factory=list)
    revenue_growth: list[RevenueGrowthRow] = Field(default_factory=list)  # most recent first
    documents: list[SourceDocument] = Field(default_factory=list)


class GrowthResult(AnalysisResult):
    transcript_available: bool
    analyst_coverage: int
    # The SEC earnings release stood in for a transcript (not in FMP's free plan)
    earnings_release_used: bool = False
    evidence: GrowthEvidence | None = None  # None: stored before evidence was collected


@dataclass(frozen=True)
class GrowthData:
    transcripts: list[dict]  # most recent first; an SEC earnings release when there are none
    estimates: list[dict]
    income: list[dict]


def _revenue_against_consensus(
    data: object, result: GrowthResult, consensus: Consensus
) -> ClaimDraft | NoClaim:
    return versus_consensus("revenue_vs_consensus", "revenue", result.signal, consensus)


@register_agent(
    "growth",
    description="Growth outlook from earnings calls and forward estimates (FMP)",
    recommendation_weight=10,
    company_only=True,
    confidence_limits=(when_missing("estimates", NO_ESTIMATES_MAX_CONFIDENCE),),
    claims=(_revenue_against_consensus,),
    claims_use_consensus=True,
)
class GrowthAgent(Agent[GrowthData, GrowthResult]):
    result_model = GrowthResult

    async def fetch(self, symbol: str, run_date: date) -> GrowthData:
        fmp = self.ctx.fmp
        year = run_date.year
        q1, q2, estimates, income = await asyncio.gather(
            fmp.get_earnings_call_transcript(symbol, year, 1),
            fmp.get_earnings_call_transcript(symbol, year, 2),
            fmp.get_analyst_estimates(symbol, limit=5),
            fmp.get_income_statements(symbol, limit=3),
        )
        transcripts = [t for t in (q2, q1) if t]
        if not transcripts:  # early in the year: fall back to last year's H2 calls
            q3, q4 = await asyncio.gather(
                fmp.get_earnings_call_transcript(symbol, year - 1, 3),
                fmp.get_earnings_call_transcript(symbol, year - 1, 4),
            )
            transcripts = [t for t in (q4, q3) if t]
        if not transcripts:
            release = await self.ctx.edgar.get_earnings_release(symbol)
            transcripts = [release] if release else []
        return GrowthData(transcripts=transcripts, estimates=estimates, income=income)

    async def analyze(self, symbol: str, data: GrowthData, memory: list[str]) -> GrowthResult:
        judgement = await self.judge(
            f"""Symbol: {symbol}

Recent revenue growth (historical baseline):
{_format_growth(data.income)}

Analyst forward estimates:
{_format_estimates(data.estimates)}

Recent earnings call transcript(s):
{_format_transcripts(data.transcripts)}

{knowledge_block(memory)}""",
            fallback=neutral_fallback(),
        )
        return GrowthResult.from_judgement(
            "Growth",
            judgement,
            transcript_available=any("source" not in t for t in data.transcripts),
            analyst_coverage=len(data.estimates),
            earnings_release_used=any("source" in t for t in data.transcripts),
            evidence=_evidence(data),
        )


def _estimate_period(row: dict) -> str | None:
    # Yahoo's rows name a period ("next fiscal year"), FMP's a fiscal year-end date
    year = iso_day(row.get("date"))[:4]
    return row.get("period") or (None if year == "?" else year)


def _analysts(row: dict) -> object:
    return row.get("numAnalystsRevenue") or row.get("numAnalystsEps")


def _evidence(data: GrowthData) -> GrowthEvidence:
    return GrowthEvidence(
        estimates=[
            EstimateRow(
                period=_estimate_period(e),
                revenue_avg=e.get("revenueAvg"),
                eps_avg=e.get("epsAvg"),
                analysts=_analysts(e),
            )
            for e in data.estimates[:_ESTIMATES_IN_PROMPT]
        ],
        revenue_growth=[
            RevenueGrowthRow(year=year, growth=growth)
            for year, growth in yearly_revenue_growth(data.income)
        ],
        documents=[
            SourceDocument(
                source=t.get("source") or "Earnings call transcript",
                date=t.get("date"),
                quarter=plain_number(t.get("quarter")),
                year=plain_number(t.get("year")),
            )
            for t in data.transcripts[:_TRANSCRIPTS_IN_PROMPT]
            if sanitize(t.get("content"), _TRANSCRIPT_CHARS)  # an empty one wasn't read
        ],
    )


def _format_growth(income: list[dict]) -> str:
    rows = yearly_revenue_growth(income)
    return "\n".join(f"  {year}: {growth:+.1%}" for year, growth in rows) or "Insufficient data."


def _format_estimates(estimates: list[dict]) -> str:
    if not estimates:
        return "No analyst estimates available."
    lines = ["Year | Est. revenue | Est. EPS | # analysts"]
    for e in estimates[:_ESTIMATES_IN_PROMPT]:
        rev, eps = e.get("revenueAvg"), e.get("epsAvg")
        analysts = _analysts(e)
        # Yahoo's rows name a period ("next fiscal year"), FMP's a fiscal year-end date
        year = e.get("period") or iso_day(e.get("date"))[:4]
        lines.append(
            f"{year} | {f'${rev / 1e9:.2f}B' if rev is not None else 'N/A'} | "
            f"{f'${eps:.2f}' if eps is not None else 'N/A'} | {num(analysts, '.0f')}"
        )
    return "\n".join(lines)


def _format_transcripts(transcripts: list[dict]) -> str:
    parts = []
    for t in transcripts[:_TRANSCRIPTS_IN_PROMPT]:
        content = untrusted("transcript", t.get("content"), _TRANSCRIPT_CHARS, multiline=True)
        if content:
            day = iso_day(t.get("date"))
            quarter = plain_number(t.get("quarter"))
            year = plain_number(t.get("year"))
            label = (
                f"Earnings release, {t['source']} ({day})"
                if t.get("source")
                else f"Q{'?' if quarter is None else int(quarter)} "
                f"{'?' if year is None else int(year)} ({day})"
            )
            parts.append(f"--- {label} ---\n{content}")
    return "\n\n".join(parts) or "No earnings call transcripts available."
