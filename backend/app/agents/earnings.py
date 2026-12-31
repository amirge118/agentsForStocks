"""EarningsAgent — beat rate, surprise size and post-earnings price reaction (FMP + yfinance)."""

import asyncio
from dataclasses import dataclass
from datetime import date

import pandas as pd
from pydantic import BaseModel, Field

from app.agents.base import Agent, AnalysisResult, neutral_fallback
from app.agents.evidence import Day, Figure
from app.agents.formatting import knowledge_block
from app.agents.registry import register_agent
from app.core.clock import market_today
from app.domain.claims import ClaimDraft, Consensus, NoClaim, versus_consensus
from app.domain.earnings import (
    QUARTERS_ANALYZED,
    next_earnings_date,
    post_earnings_reaction,
    reported,
    scheduled_report,
    surprise_pct,
    surprise_stats,
)
from app.knowledge.store import Learning

_CONSISTENT_BEATER = 0.75
_FREQUENT_MISSER = 0.40


class ReportedQuarter(BaseModel):
    date: Day = None
    eps_actual: Figure = None
    eps_estimated: Figure = None
    surprise_pct: Figure = None  # percent; None without an estimate


class EarningsEvidence(BaseModel):
    quarters: list[ReportedQuarter] = Field(default_factory=list)  # most recent first
    avg_3d_return_pct: Figure = None


class EarningsResult(AnalysisResult):
    quarters_analyzed: int
    beat_rate: float
    avg_surprise_pct: float
    avg_1d_return: float
    next_earnings: str
    # The day a reused result's next_earnings was read; None: on the day of the result.
    # Left out when None, so only a refreshed copy differs from the older shape
    next_earnings_read_on: str | None = Field(default=None, exclude_if=lambda day: day is None)
    evidence: EarningsEvidence | None = None  # None: stored before evidence was collected


@dataclass(frozen=True)
class EarningsData:
    surprises: list[dict]
    earnings_dates: pd.DataFrame
    history: pd.DataFrame


# Enough reported quarters for a beat rate to mean something
_MIN_QUARTERS = 4


def _signal_follows_the_record(data: object, result: EarningsResult) -> str | None:
    """The prompt's rule: consistent beats + a positive reaction are not bearish, and back."""
    if result.quarters_analyzed < _MIN_QUARTERS:
        return None
    rate, reaction = result.beat_rate, result.avg_1d_return
    if result.signal == "bearish" and rate >= _CONSISTENT_BEATER and reaction > 0:
        return f"bearish with a {rate:.0%} beat rate and a {reaction:+.1f}% reaction"
    if result.signal == "bullish" and rate <= _FREQUENT_MISSER and reaction < 0:
        return f"bullish with a {rate:.0%} beat rate and a {reaction:+.1f}% reaction"
    return None


def _eps_against_consensus(
    data: object, result: EarningsResult, consensus: Consensus
) -> ClaimDraft | NoClaim:
    return versus_consensus("eps_vs_consensus", "eps", result.signal, consensus)


@register_agent(
    "earnings",
    description="Earnings surprise history and market reaction",
    recommendation_weight=5,
    company_only=True,
    invariants=(_signal_follows_the_record,),
    claims=(_eps_against_consensus,),
    claims_use_consensus=True,
)
class EarningsAgent(Agent[EarningsData, EarningsResult]):
    result_model = EarningsResult

    async def fetch(self, symbol: str, run_date: date) -> EarningsData:
        surprises, earnings_dates, history = await asyncio.gather(
            self.ctx.fmp.get_earnings_surprises(symbol),
            self.ctx.yfinance.get_earnings_dates(symbol),
            self.ctx.yfinance.get_history(symbol, period="2y", interval="1d"),
        )
        return EarningsData(surprises, earnings_dates, history)

    async def analyze(self, symbol: str, data: EarningsData, memory: list[str]) -> EarningsResult:
        stats = surprise_stats(data.surprises)
        reaction = post_earnings_reaction(data.surprises, data.history)
        upcoming = next_earnings_date(data.earnings_dates)
        if upcoming == "Unknown":  # Yahoo's calendar blocked or empty: FMP's next row
            upcoming = scheduled_report(data.surprises, market_today())

        judgement = await self.judge(
            f"""Symbol: {symbol}

Earnings surprise history (last {QUARTERS_ANALYZED} quarters, most recent first):
{_format_surprises(data.surprises)}

Beat rate: {stats.beat_rate * 100:.0f}% ({stats.beats}/{stats.total} quarters)
Average surprise: {stats.avg_surprise_pct:+.1f}%
Average post-earnings return: 1 day {reaction.avg_1d_return_pct:+.1f}%, \
3 days {reaction.avg_3d_return_pct:+.1f}%
Next earnings date: {upcoming}

{knowledge_block(memory)}""",
            fallback=neutral_fallback(),
        )
        return EarningsResult.from_judgement(
            "Earnings",
            judgement,
            detail=f"beat_rate={stats.beat_rate:.0%}",
            quarters_analyzed=stats.total,
            beat_rate=stats.beat_rate,
            avg_surprise_pct=stats.avg_surprise_pct,
            avg_1d_return=reaction.avg_1d_return_pct,
            next_earnings=upcoming,
            evidence=EarningsEvidence(
                quarters=_quarters(data.surprises),
                avg_3d_return_pct=reaction.avg_3d_return_pct if reaction.reports else None,
            ),
        )

    async def refresh_reused(
        self, symbol: str, result: EarningsResult, run_date: date
    ) -> EarningsResult:
        """A report announced or moved since: from the rows the new-report check just read."""
        upcoming = scheduled_report(await self.ctx.fmp.get_earnings_surprises(symbol), run_date)
        if upcoming == "Unknown":  # no news is not news: the date and its read day stay
            return result
        return result.model_copy(
            update={"next_earnings": upcoming, "next_earnings_read_on": run_date.isoformat()}
        )

    def learnings(self, symbol: str, result: EarningsResult) -> list[Learning]:
        learnings = super().learnings(symbol, result)
        if not result.quarters_analyzed:
            return learnings  # no data is not a "misser"
        if result.beat_rate >= _CONSISTENT_BEATER:
            learnings.append(
                Learning(
                    kind="pattern",
                    content=f"Consistent earnings beater: {result.beat_rate:.0%} beat rate",
                    tags=("earnings", "execution", "beat"),
                )
            )
        elif result.beat_rate <= _FREQUENT_MISSER:
            learnings.append(
                Learning(
                    kind="pattern",
                    content=f"Frequent earnings misser: {result.beat_rate:.0%} beat rate",
                    tags=("earnings", "execution", "miss"),
                )
            )
        return learnings


def _quarters(surprises: list[dict]) -> list[ReportedQuarter]:
    return [
        ReportedQuarter(
            date=s.get("date"),
            eps_actual=s.get("epsActual"),
            eps_estimated=s.get("epsEstimated"),
            surprise_pct=surprise_pct(s.get("epsActual"), s.get("epsEstimated")),
        )
        for s in reported(surprises)[:QUARTERS_ANALYZED]
    ]


def _format_surprises(surprises: list[dict]) -> str:
    if not surprises:
        return "No earnings surprise data available."
    lines = ["Date | Actual EPS | Est. EPS | Surprise"]
    for s in reported(surprises)[:QUARTERS_ANALYZED]:
        actual, est = s.get("epsActual"), s.get("epsEstimated")
        pct = surprise_pct(actual, est)
        day = str(s.get("date") or "?")[:10]
        if pct is None:
            lines.append(f"{day} | N/A | N/A | N/A")
        else:
            lines.append(f"{day} | ${actual:.3f} | ${est:.3f} | {pct:+.1f}%")
    return "\n".join(lines)
