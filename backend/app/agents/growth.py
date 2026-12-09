"""
GrowthAgent — growth potential from earnings-call transcripts and analyst estimates (FMP).

Transcripts are not in FMP's free plan: without one, management's own account of
the latest quarter — the earnings release filed with the SEC (8-K, Exhibit 99.1) —
takes its place, so the agent isn't left with estimates alone.
"""

import asyncio
from dataclasses import dataclass
from datetime import date

from app.agents.base import Agent, AnalysisResult, neutral_fallback
from app.agents.contracts import when_missing
from app.agents.formatting import iso_day, knowledge_block, num, plain_number
from app.agents.registry import register_agent
from app.domain.financials import yearly_revenue_growth
from app.llm.untrusted import untrusted

_TRANSCRIPTS_IN_PROMPT = 2
_TRANSCRIPT_CHARS = 5_000
NO_ESTIMATES_MAX_CONFIDENCE = 60.0  # the past and one quarter's account, no forward view


class GrowthResult(AnalysisResult):
    transcript_available: bool
    analyst_coverage: int
    # The SEC earnings release stood in for a transcript (not in FMP's free plan)
    earnings_release_used: bool = False


@dataclass(frozen=True)
class GrowthData:
    transcripts: list[dict]  # most recent first; an SEC earnings release when there are none
    estimates: list[dict]
    income: list[dict]


@register_agent(
    "growth",
    description="Growth outlook from earnings calls and forward estimates (FMP)",
    recommendation_weight=10,
    company_only=True,
    confidence_limits=(when_missing("estimates", NO_ESTIMATES_MAX_CONFIDENCE),),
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
        )


def _format_growth(income: list[dict]) -> str:
    rows = yearly_revenue_growth(income)
    return "\n".join(f"  {year}: {growth:+.1%}" for year, growth in rows) or "Insufficient data."


def _format_estimates(estimates: list[dict]) -> str:
    if not estimates:
        return "No analyst estimates available."
    lines = ["Year | Est. revenue | Est. EPS | # analysts"]
    for e in estimates[:4]:
        rev, eps = e.get("revenueAvg"), e.get("epsAvg")
        analysts = e.get("numAnalystsRevenue") or e.get("numAnalystsEps")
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
