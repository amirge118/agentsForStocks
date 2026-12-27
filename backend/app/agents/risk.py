"""RiskAgent — 10-K risk factors, leverage, liquidity and market risk (EDGAR + FMP + yfinance)."""

import asyncio
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel

from app.agents.base import Agent, AnalysisResult, neutral_fallback
from app.agents.evidence import Figure, Label
from app.agents.formatting import knowledge_block, num
from app.agents.registry import register_agent
from app.domain.claims import (
    ClaimDraft,
    ClaimType,
    Consensus,
    Direction,
    NoClaim,
    annual_claim,
    number,
)
from app.domain.financials import HIGH_RISK_KEYWORDS, liquidity_trend
from app.domain.stats import find_keywords, relevant_excerpt
from app.knowledge.store import Learning
from app.llm.untrusted import untrusted

# The opening plus the sentences with high-risk phrases (was: the first 8,000 chars)
_RISK_TEXT_CHARS = 4_500


class RiskEvidence(BaseModel):
    short_ratio: Figure = None  # days to cover
    liquidity_trend: Label = None  # "cash declining, debt rising", "stable"; None: one sheet


class RiskResult(AnalysisResult):
    # None: not reported. A missing D/E is not "no debt", a missing current ratio not distress
    debt_to_equity: float | None
    current_ratio: float | None
    beta: float | None
    risk_keywords: list[str]
    evidence: RiskEvidence | None = None  # None: stored before evidence was collected


@dataclass(frozen=True)
class RiskData:
    risk_text: str
    balance: list[dict]
    ratios: list[dict]
    info: dict


# The prompt's "bullish = strong balance sheet": heavy debt and too little cash for
# the bills due within a year is not one
_HEAVY_DEBT_TO_EQUITY = 3.0
_STRESSED_CURRENT_RATIO = 1.0


def _bullish_needs_a_sound_balance_sheet(data: object, result: RiskResult) -> str | None:
    de, cr = result.debt_to_equity, result.current_ratio
    if result.signal != "bullish" or de is None or cr is None:
        return None
    if de > _HEAVY_DEBT_TO_EQUITY and cr < _STRESSED_CURRENT_RATIO:
        return f"bullish (low risk) with D/E {de:.1f} and current ratio {cr:.2f}"
    return None


def _stays_healthy(
    data: RiskData,
    result: RiskResult,
    claim_type: ClaimType,
    field: str,
    direction: Direction,
    limit: float,
) -> ClaimDraft | NoClaim:
    """
    A ratio on the healthy side of `limit` stays there. Only the annual `ratios` row counts:
    Yahoo's `info` may be a quarter's figure, which no annual report can be held against.
    """
    if result.signal == "bearish":
        return NoClaim(claim_type, "a bearish signal doesn't assume a sound balance sheet")
    latest = data.ratios[0] if data.ratios else {}
    value = number(latest.get(field))
    if value is None:
        return NoClaim(claim_type, "not reported in the annual ratios row")
    # A negative D/E means negative equity, which is not little debt
    healthy = 0 <= value <= limit if direction == "lte" else value >= limit
    if not healthy:
        return NoClaim(claim_type, f"{value:.2f} is already on the unhealthy side of {limit:g}")
    return annual_claim(claim_type, claim_type, direction, limit, latest=latest, baseline=value)


def _debt_stays_bearable(
    data: RiskData, result: RiskResult, consensus: Consensus
) -> ClaimDraft | NoClaim:
    return _stays_healthy(
        data, result, "debt_to_equity", "debtToEquityRatio", "lte", _HEAVY_DEBT_TO_EQUITY
    )


def _bills_stay_covered(
    data: RiskData, result: RiskResult, consensus: Consensus
) -> ClaimDraft | NoClaim:
    return _stays_healthy(
        data, result, "current_ratio", "currentRatio", "gte", _STRESSED_CURRENT_RATIO
    )


@register_agent(
    "risk",
    description="Downside risk: risk factors, leverage, liquidity, beta",
    recommendation_weight=15,
    company_only=True,
    invariants=(_bullish_needs_a_sound_balance_sheet,),
    claims=(_debt_stays_bearable, _bills_stay_covered),
)
class RiskAgent(Agent[RiskData, RiskResult]):
    result_model = RiskResult

    async def fetch(self, symbol: str, run_date: date) -> RiskData:
        risk_text, balance, ratios, info = await asyncio.gather(
            self.ctx.edgar.get_risk_factors(symbol),
            self.ctx.fmp.get_balance_sheets(symbol, limit=3),
            self.ctx.fmp.get_financial_ratios(symbol, limit=1),
            self.ctx.yfinance.get_info(symbol),
        )
        return RiskData(risk_text, balance, ratios, info)

    async def analyze(self, symbol: str, data: RiskData, memory: list[str]) -> RiskResult:
        latest = data.ratios[0] if data.ratios else {}
        debt_to_equity = debt_to_equity_ratio(latest, data.info)
        current_ratio = _first_number(latest.get("currentRatio"), data.info.get("currentRatio"))
        beta = _first_number(data.info.get("beta"))
        short_ratio = _first_number(data.info.get("shortRatio"))
        liquidity = liquidity_trend(data.balance)
        keywords = find_keywords(data.risk_text, HIGH_RISK_KEYWORDS)
        excerpt = relevant_excerpt(data.risk_text, HIGH_RISK_KEYWORDS, _RISK_TEXT_CHARS)
        excerpt = untrusted("filing", excerpt, _RISK_TEXT_CHARS, multiline=True)

        judgement = await self.judge(
            f"""Symbol: {symbol}

Financial risk metrics:
  Debt/equity:   {num(debt_to_equity)}
  Current ratio: {num(current_ratio)} (> 1.5 healthy, < 1.0 stress)
  Beta:          {num(beta)}
  Short ratio:   {num(short_ratio, ".1f")} days
  Liquidity:     {liquidity}

High-risk phrases in Risk Factors: {', '.join(keywords) or 'none'}

10-K Risk Factors (Item 1A):
{excerpt or 'Not available'}

{knowledge_block(memory)}

Bearish = high risk, bullish = low risk.""",
            fallback=neutral_fallback(),
        )
        return RiskResult.from_judgement(
            "Risk",
            judgement,
            detail=f"D/E={num(debt_to_equity, '.1f')}",
            debt_to_equity=debt_to_equity,
            current_ratio=current_ratio,
            beta=beta,
            risk_keywords=keywords,
            evidence=RiskEvidence(
                short_ratio=short_ratio,
                liquidity_trend=None if liquidity == "insufficient data" else liquidity,
            ),
        )

    def learnings(self, symbol: str, result: RiskResult) -> list[Learning]:
        learnings = super().learnings(symbol, result)
        if result.risk_keywords:
            learnings.append(
                Learning(
                    kind="pattern",
                    content=f"Risk factors flagged: {', '.join(result.risk_keywords[:5])}",
                    tags=("risk", "downside"),
                )
            )
        return learnings


def _first_number(*values: object) -> float | None:
    """The first value that is a number (0 included); None when none is."""
    for value in values:
        if isinstance(value, int | float) and not isinstance(value, bool):
            return float(value)
    return None


def debt_to_equity_ratio(ratios: dict, info: dict) -> float | None:
    """D/E as a ratio: FMP gives 1.5, yfinance gives the same in percent (150)."""
    fmp = _first_number(ratios.get("debtToEquityRatio"))
    if fmp is not None:
        return fmp
    yf = _first_number(info.get("debtToEquity"))
    return yf / 100 if yf is not None else None
