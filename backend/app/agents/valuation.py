"""ValuationAgent — DCF on the company's own growth and risk, EV/EBITDA and a reverse DCF."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, model_validator

from app.agents.base import Agent, AnalysisResult, Judgement, quant_fallback
from app.agents.contracts import NO_DATA_MAX_CONFIDENCE
from app.agents.evidence import Figure, Label
from app.agents.formatting import billions, knowledge_block, pct, signed_pct
from app.agents.registry import register_agent
from app.domain.claims import ClaimDraft, Consensus, NoClaim, annual_claim, number
from app.domain.valuation import (
    MARGIN_OF_SAFETY_THRESHOLD,
    Currencies,
    ValuationSummary,
    cash_flow_dcf_fits,
    read_currencies,
    summarize,
    with_fmp_fallbacks,
)
from app.schemas.signals import LLMSignal

logger = logging.getLogger(__name__)

IMPLAUSIBLE_MARGIN_OF_SAFETY = 1.0
UNRELIABLE_MODEL_MAX_CONFIDENCE = 50.0
# How far below the growth the DCF assumes a year's revenue growth may fall
_GROWTH_SHORTFALL_ALLOWED = 0.05


class ValuationEvidence(BaseModel):
    cash_flow: Figure = None  # the yearly cash the DCF starts from, in statement_currency
    cash_flow_source: Label = None  # "owner earnings", "free cash flow", ..., "none"
    rule_signal: Label = None  # the margin-of-safety rule's own call
    rule_confidence: Figure = None
    statement_currency: Label = None  # None: unknown, or the sources name more than one
    market_currency: Label = None
    currencies_differ: bool | None = None  # True: no value was calculated


class ValuationResult(AnalysisResult):
    dcf: dict[str, float]
    earnings_power_value: float | None
    ev_ebitda_value: float | None
    avg_intrinsic_value: float
    margin_of_safety: float | None  # None: no market cap or no intrinsic value
    market_cap: float  # 0 = unknown
    growth_rate: float
    growth_source: str
    discount_rate: float
    implied_growth: float | None
    cash_flow_dcf_fits: bool = True
    evidence: ValuationEvidence | None = None  # None: stored before evidence was collected

    @model_validator(mode="after")
    def _no_margin_without_a_market_cap(self) -> "ValuationResult":
        """Results stored before the margin could be null hold 0.0 here."""
        if self.market_cap <= 0:
            self.margin_of_safety = None
        return self


@dataclass(frozen=True)
class ValuationData:
    info: dict
    fmp_cash_flow: list[dict]
    fmp_profile: dict
    fmp_income: list[dict]


def _is_implausible(margin_of_safety: float | None) -> bool:
    return margin_of_safety is not None and margin_of_safety > IMPLAUSIBLE_MARGIN_OF_SAFETY


def _signal_matches_margin_of_safety(data: object, result: "ValuationResult") -> str | None:
    """The prompt's rule: bullish only with a clear margin of safety, bearish when overvalued."""
    if result.avg_intrinsic_value <= 0:
        return None  # nothing to compare against — covered by data gaps
    mos = result.margin_of_safety
    if mos is None:
        return None if result.signal == "neutral" else f"{result.signal} with no margin of safety"
    if result.signal == "bullish" and mos <= MARGIN_OF_SAFETY_THRESHOLD:
        return f"bullish with a margin of safety of {mos:+.0%} (rule: > +20%)"
    if result.signal == "bearish" and mos > 0:
        return f"bearish although intrinsic value is above market cap (margin {mos:+.0%})"
    return None


def _margin_of_safety_is_plausible(data: object, result: "ValuationResult") -> str | None:
    if _is_implausible(result.margin_of_safety):
        return (
            f"margin of safety of {result.margin_of_safety:+.0%}: "
            "a gap this wide is more often a bad input or assumption than a bargain"
        )
    return None


def _no_intrinsic_value(result: "ValuationResult") -> tuple[float, str] | None:
    if result.avg_intrinsic_value <= 0:
        return NO_DATA_MAX_CONFIDENCE, "no intrinsic value to compare with the price"
    return None


def _model_doesnt_hold(result: "ValuationResult") -> tuple[float, str] | None:
    if _is_implausible(result.margin_of_safety):
        return UNRELIABLE_MODEL_MAX_CONFIDENCE, "an implausibly wide margin of safety"
    if not result.cash_flow_dcf_fits:
        return UNRELIABLE_MODEL_MAX_CONFIDENCE, "a cash-flow DCF fits lenders and insurers poorly"
    return None


def _growth_the_dcf_assumes(
    data: ValuationData, result: ValuationResult, consensus: Consensus
) -> ClaimDraft | NoClaim:
    """The next fiscal year's revenue growth against the rate the DCF was built on."""
    unfit = _no_intrinsic_value(result) or _model_doesnt_hold(result)
    if unfit is not None:
        return NoClaim("revenue_growth", unfit[1])
    if result.margin_of_safety is None:
        return NoClaim("revenue_growth", "no market cap: whether the model fits can't be checked")
    if result.dcf.get("base", 0.0) <= 0:
        return NoClaim("revenue_growth", "no cash-flow DCF: it assumed no growth")
    latest, previous = [*data.fmp_income[:2], {}, {}][:2]
    revenue, before = number(latest.get("revenue")), number(previous.get("revenue"))
    if revenue is None or before is None or min(revenue, before) <= 0:
        return NoClaim("revenue_growth", "no revenue for the last two fiscal years")
    return annual_claim(
        "revenue_growth",
        "revenue_growth_yoy",
        "gte",
        result.growth_rate - _GROWTH_SHORTFALL_ALLOWED,
        latest=latest,
        baseline=revenue / before - 1,
    )


@register_agent(
    "valuation",
    description="Multi-method intrinsic value and margin of safety",
    recommendation_weight=20,
    company_only=True,
    invariants=(_signal_matches_margin_of_safety, _margin_of_safety_is_plausible),
    confidence_limits=(_no_intrinsic_value, _model_doesnt_hold),
    claims=(_growth_the_dcf_assumes,),
)
class ValuationAgent(Agent[ValuationData, ValuationResult]):
    result_model = ValuationResult

    async def fetch(self, symbol: str, run_date: date) -> ValuationData:
        info, cash_flow, profile, income = await asyncio.gather(
            self.ctx.yfinance.get_info(symbol),
            self.ctx.fmp.get_cash_flow_statements(symbol, limit=3),
            self.ctx.fmp.get_company_profile(symbol),  # cached: broad_analysis asks too
            self.ctx.fmp.get_income_statements(symbol, limit=5),  # the revenue history
        )
        return ValuationData(
            info=info, fmp_cash_flow=cash_flow, fmp_profile=profile, fmp_income=income
        )

    async def analyze(self, symbol: str, data: ValuationData, memory: list[str]) -> ValuationResult:
        # The rows whose figures are used: every year of revenue, and the latest cash flow
        currencies = read_currencies(
            data.info, [*data.fmp_income, *data.fmp_cash_flow[:1]], data.fmp_profile
        )
        _warn_of_unknown_currency(currencies)
        v = summarize(
            with_fmp_fallbacks(data.info, data.fmp_cash_flow, data.fmp_profile),
            revenues=[row.get("revenue") for row in data.fmp_income],
            currencies=currencies,
        )
        if currencies.differ:
            judgement: Judgement = LLMSignal(
                signal="neutral", confidence=0.0, reasoning=_different_currencies(currencies)
            )
        elif v.margin_of_safety is None and v.avg_intrinsic_value > 0:
            # No market cap: nothing to hold the estimate against, so nothing to judge
            judgement = LLMSignal(
                signal="neutral",
                confidence=0.0,
                reasoning="No market cap to compare the intrinsic value with, so no signal.",
            )
        elif _is_implausible(v.margin_of_safety):
            # The DCF doesn't fit this company (tiny or negative cash flow, a lender): no
            # signal, and no model call to dress one up — the recommendation reads this text
            judgement = LLMSignal(
                signal="neutral",
                confidence=UNRELIABLE_MODEL_MAX_CONFIDENCE,
                reasoning=(
                    f"An implausibly wide margin of safety ({v.margin_of_safety:+.0%}): the "
                    "valuation model doesn't fit this company, so it gives no signal."
                ),
            )
        else:
            judgement = await self.judge(
                _prompt(symbol, v, memory),
                fallback=quant_fallback(v.signal, v.confidence, "margin-of-safety rule"),
            )
        return ValuationResult.from_judgement(
            "Valuation",
            judgement,
            detail=f"MoS={signed_pct(v.margin_of_safety)}",
            dcf=v.dcf,
            earnings_power_value=v.earnings_power_value,
            ev_ebitda_value=v.ev_ebitda_value,
            avg_intrinsic_value=v.avg_intrinsic_value,
            margin_of_safety=v.margin_of_safety,
            market_cap=v.market_cap,
            growth_rate=v.growth.rate,
            growth_source=v.growth.source,
            discount_rate=v.discount_rate,
            implied_growth=v.implied_growth,
            cash_flow_dcf_fits=cash_flow_dcf_fits(data.info),
            evidence=ValuationEvidence(
                cash_flow=v.cash_flow or None,
                cash_flow_source=v.cash_flow_source,
                rule_signal=v.signal,
                rule_confidence=v.confidence,
                statement_currency=currencies.statement,
                market_currency=currencies.market,
                currencies_differ=currencies.differ or None,
            ),
        )


def _warn_of_unknown_currency(currencies: Currencies) -> None:
    """Unknown isn't different: the valuation runs, and the log says what couldn't be checked."""
    unknown = [
        side
        for side, known in (("statement", currencies.statements), ("market", currencies.market))
        if not known
    ]
    if unknown:
        logger.warning("Valuation: %s currency unknown, not checked", " and ".join(unknown))


def _different_currencies(currencies: Currencies) -> str:
    market = currencies.market or "an unknown currency"
    if currencies.statement:
        found = f"The statements are in {currencies.statement}"
    else:
        found = f"The statements name different currencies ({', '.join(currencies.statements)})"
    return f"{found} and the market cap is in {market}, so no value is calculated and no signal."


def _prompt(symbol: str, v: ValuationSummary, memory: list[str]) -> str:
    return f"""Symbol: {symbol}
Current market cap: {billions(v.market_cap or None)}

Inputs (the company's own):
  Yearly cash flow: {billions(v.cash_flow or None)} ({v.cash_flow_source})
  Growth, years 1-5: {pct(v.growth.rate)} ({v.growth.source}); fades to 2.5% by year 10
  Discount rate: {pct(v.discount_rate)} (CAPM from beta)

Intrinsic value estimates:
  DCF bear: {billions(v.dcf['bear'] or None)}  (half the growth, +1pt discount rate)
  DCF base: {billions(v.dcf['base'] or None)}
  DCF bull: {billions(v.dcf['bull'] or None)}  (1.4x the growth)
  EV/EBITDA (sector multiple): {billions(v.ev_ebitda_value)}
  Average of DCF base and EV/EBITDA: {billions(v.avg_intrinsic_value or None)}
  No-growth value (earnings power): {billions(v.earnings_power_value)}

Margin of safety: {signed_pct(v.margin_of_safety)} (positive = undervalued)
Growth the market cap implies (reverse DCF, years 1-5): {pct(v.implied_growth)} \
vs the company's own {pct(v.growth.rate)}
Rule-based signal: {v.signal} ({v.confidence:.0f}%)

{knowledge_block(memory)}"""
