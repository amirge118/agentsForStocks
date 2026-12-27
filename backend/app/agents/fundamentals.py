"""FundamentalsAgent — profitability, growth, financial health and valuation majority vote."""

from datetime import date

from pydantic import BaseModel

from app.agents.base import Agent, AnalysisResult, quant_fallback
from app.agents.evidence import Count, Figure, Label
from app.agents.formatting import knowledge_block
from app.agents.registry import register_agent
from app.domain.fundamentals import FundamentalsVote, vote


class FactorView(BaseModel):
    name: str
    signal: str
    score: float
    detail: str


class FundamentalsEvidence(BaseModel):
    majority: Label = None  # the four-factor vote
    agreeing: Count = None  # factors (of 4) behind the majority
    base_confidence: Figure = None


class FundamentalsResult(AnalysisResult):
    factors: list[FactorView]
    evidence: FundamentalsEvidence | None = None  # None: stored before evidence was collected


def _signal_follows_the_vote(data: dict, result: "FundamentalsResult") -> str | None:
    """The prompt says to base the signal strictly on the four-factor vote."""
    majority = vote(data).majority
    if result.signal != majority:
        return f"signal {result.signal} differs from the four-factor majority ({majority})"
    return None


@register_agent(
    "fundamentals",
    description="Four-factor fundamental scoring (yfinance)",
    invariants=(_signal_follows_the_vote,),
    company_only=True,
)
class FundamentalsAgent(Agent[dict, FundamentalsResult]):
    result_model = FundamentalsResult

    async def fetch(self, symbol: str, run_date: date) -> dict:
        return await self.ctx.yfinance.get_info(symbol)

    async def analyze(self, symbol: str, data: dict, memory: list[str]) -> FundamentalsResult:
        result = vote(data)
        judgement = await self.judge(
            _prompt(symbol, result, memory),
            fallback=quant_fallback(
                result.majority, result.confidence, "four-factor majority vote"
            ),
        )
        return FundamentalsResult.from_judgement(
            "Fundamentals",
            judgement,
            factors=[
                FactorView(name=f.name, signal=f.signal, score=f.score, detail=f.detail)
                for f in result.factors
            ],
            evidence=FundamentalsEvidence(
                majority=result.majority,
                agreeing=result.agreeing,
                base_confidence=result.confidence,
            ),
        )


def _prompt(symbol: str, result: FundamentalsVote, memory: list[str]) -> str:
    lines = "\n".join(
        f"  {f.name:<17} {f.signal:<8} score={f.score:.1f}  {f.detail}" for f in result.factors
    )
    return f"""Symbol: {symbol}
Factor scores:
{lines}

Majority vote: {result.majority} ({result.agreeing}/4 agree)
Base confidence: {result.confidence:.0f}%

{knowledge_block(memory)}"""
