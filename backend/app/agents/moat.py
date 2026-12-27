"""MoatAgent — economic moat from 10-K text, margin durability and intangibles (EDGAR + FMP)."""

import asyncio
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel

from app.agents.base import Agent, AnalysisResult, neutral_fallback
from app.agents.evidence import Label
from app.agents.formatting import knowledge_block
from app.agents.registry import register_agent
from app.domain.claims import ClaimDraft, Consensus, NoClaim, annual_claim, number
from app.domain.financials import MOAT_KEYWORDS, MarginProfile, margin_profile
from app.domain.stats import find_keywords, relevant_excerpt
from app.knowledge.store import Learning
from app.llm.untrusted import untrusted

# The opening plus the sentences that mention a moat keyword (was: the first 6,000 chars)
_BUSINESS_CHARS = 3_500
# How far below its multi-year average the gross margin may fall
_MARGIN_SLIP_ALLOWED = 0.02


class MoatEvidence(BaseModel):
    industry: Label = None


class MoatResult(AnalysisResult):
    avg_gross_margin: float
    gross_margin_variance: float
    intangibles_pct: float
    moat_keywords: list[str]
    evidence: MoatEvidence | None = None  # None: stored before evidence was collected


@dataclass(frozen=True)
class MoatData:
    business_text: str
    ratios: list[dict]
    balance: list[dict]
    profile: dict


def _margin_holds(data: MoatData, result: MoatResult, consensus: Consensus) -> ClaimDraft | NoClaim:
    """A moat shows as pricing power: the gross margin stays near its multi-year average."""
    if result.signal != "bullish":
        return NoClaim("gross_margin", "only a bullish signal assumes the margin lasts")
    if result.avg_gross_margin <= 0:
        # Lenders report no gross profit and the provider gives 0: a floor below it always holds
        return NoClaim("gross_margin", "no gross margin reported (the average isn't positive)")
    latest = data.ratios[0] if data.ratios else {}
    margin = number(latest.get("grossProfitMargin"))
    if margin is None or margin <= 0:  # 0 is the provider's "not reported" here too
        return NoClaim("gross_margin", "no gross margin for the latest fiscal year")
    return annual_claim(
        "gross_margin",
        "gross_margin",
        "gte",
        result.avg_gross_margin - _MARGIN_SLIP_ALLOWED,
        latest=latest,
        baseline=margin,
    )


@register_agent(
    "moat",
    description="Competitive advantage: brand, IP, switching costs, margin durability",
    recommendation_weight=15,
    company_only=True,
    claims=(_margin_holds,),
)
class MoatAgent(Agent[MoatData, MoatResult]):
    result_model = MoatResult

    async def fetch(self, symbol: str, run_date: date) -> MoatData:
        business_text, ratios, balance, profile = await asyncio.gather(
            self.ctx.edgar.get_business_section(symbol),
            self.ctx.fmp.get_financial_ratios(symbol, limit=5),
            self.ctx.fmp.get_balance_sheets(symbol, limit=3),
            self.ctx.fmp.get_company_profile(symbol),
        )
        return MoatData(business_text, ratios, balance, profile)

    async def analyze(self, symbol: str, data: MoatData, memory: list[str]) -> MoatResult:
        keywords = find_keywords(data.business_text, MOAT_KEYWORDS)
        margins = margin_profile(data.ratios, data.balance)
        judgement = await self.judge(
            _prompt(symbol, data, keywords, margins, memory), fallback=neutral_fallback()
        )
        return MoatResult.from_judgement(
            "Moat",
            judgement,
            avg_gross_margin=margins.avg_gross_margin,
            gross_margin_variance=margins.gross_margin_variance,
            intangibles_pct=margins.intangibles_pct,
            moat_keywords=keywords,
            evidence=MoatEvidence(industry=data.profile.get("industry")),
        )

    def learnings(self, symbol: str, result: MoatResult) -> list[Learning]:
        learnings = super().learnings(symbol, result)
        if result.moat_keywords and result.signal == "bullish":
            learnings.append(
                Learning(
                    kind="pattern",
                    content=f"Moat indicators detected: {', '.join(result.moat_keywords[:5])}",
                    tags=("moat", "competitive_advantage"),
                )
            )
        return learnings


def _prompt(
    symbol: str, d: MoatData, keywords: list[str], m: MarginProfile, memory: list[str]
) -> str:
    excerpt = relevant_excerpt(d.business_text, MOAT_KEYWORDS, _BUSINESS_CHARS)
    excerpt = untrusted("filing", excerpt, _BUSINESS_CHARS, multiline=True)
    industry = untrusted("profile", d.profile.get("industry"), 80) or "Unknown"
    return f"""Symbol: {symbol} | Industry: {industry}

Moat keywords found in the 10-K: {', '.join(keywords) or 'none detected'}
Gross margin (5-year average): {m.avg_gross_margin * 100:.1f}%
Gross margin variance (lower = more pricing power): {m.gross_margin_variance * 100:.2f}%
Intangibles / total assets: {m.intangibles_pct * 100:.1f}%

10-K Business section (excerpt):
{excerpt or 'Not available'}

{knowledge_block(memory)}"""
