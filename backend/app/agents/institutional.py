"""InstitutionalAgent — smart-money accumulation or distribution from 13F data (FMP + yfinance)."""

import asyncio
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, Field

from app.agents.base import Agent, AnalysisResult, neutral_fallback
from app.agents.contracts import when_missing
from app.agents.evidence import Day, Figure, Label
from app.agents.formatting import iso_day, knowledge_block, num, pct
from app.agents.registry import register_agent
from app.domain.institutional import (
    FlowDirection,
    flow_direction,
    net_share_change,
    top5_concentration,
)
from app.knowledge.store import Learning
from app.llm.untrusted import untrusted

NO_TREND_MAX_CONFIDENCE = 50.0  # one quarter's change at ten holders, largely index funds


_HOLDERS_SHOWN = 10
_TREND_ROWS_SHOWN = 8


class HolderRow(BaseModel):
    name: Label = None
    shares: Figure = None
    change: Figure = None  # shares over the last reported quarter


class OwnershipRow(BaseModel):
    date: Day = None
    investor: Label = None
    shares: Figure = None
    change: Figure = None


class InstitutionalEvidence(BaseModel):
    holders: list[HolderRow] = Field(default_factory=list)  # largest first
    ownership_trend: list[OwnershipRow] = Field(default_factory=list)


class InstitutionalResult(AnalysisResult):
    # None: not reported (no holder rows, no ownership figure) — never 0 for unknown
    institutional_pct: float | None
    net_share_change: float | None
    direction: FlowDirection
    top5_concentration: float | None
    evidence: InstitutionalEvidence | None = None  # None: stored before evidence was collected


@dataclass(frozen=True)
class InstitutionalData:
    holders: list[dict]
    ownership_trend: list[dict]
    info: dict


def _signal_follows_the_flow(data: object, result: InstitutionalResult) -> str | None:
    """The prompt judges the net institutional direction: the signal shouldn't oppose it."""
    opposed = {"distributing": "bullish", "accumulating": "bearish"}
    if opposed.get(result.direction) == result.signal:
        return f"{result.signal} while institutions are {result.direction}"
    return None


@register_agent(
    "institutional",
    description="Institutional ownership trend (13F)",
    recommendation_weight=5,
    company_only=True,
    invariants=(_signal_follows_the_flow,),
    confidence_limits=(when_missing("ownership_trend", NO_TREND_MAX_CONFIDENCE),),
)
class InstitutionalAgent(Agent[InstitutionalData, InstitutionalResult]):
    result_model = InstitutionalResult

    async def fetch(self, symbol: str, run_date: date) -> InstitutionalData:
        holders, trend, info = await asyncio.gather(
            self.ctx.fmp.get_institutional_holders(symbol),
            self.ctx.fmp.get_13f_institutional_ownership(symbol, limit=4),
            self.ctx.yfinance.get_info(symbol),
        )
        return InstitutionalData(holders=holders, ownership_trend=trend, info=info)

    async def analyze(
        self, symbol: str, data: InstitutionalData, memory: list[str]
    ) -> InstitutionalResult:
        held = data.info.get("heldPercentInstitutions")
        inst_pct = float(held) if isinstance(held, int | float) else None
        net_change = net_share_change(data.holders)
        concentration = top5_concentration(data.holders)
        direction = flow_direction(net_change)

        judgement = await self.judge(
            f"""Symbol: {symbol}

Institutional ownership: {pct(inst_pct)} of shares outstanding
Net change across top holders: {num(net_change, "+,.0f")} shares ({direction})
Top-5 holder concentration: {pct(concentration)} of institutional holdings

Top institutional holders:
{_format_holders(data.holders)}

Quarterly 13F ownership trend:
{_format_trend(data.ownership_trend)}

{knowledge_block(memory)}""",
            fallback=neutral_fallback(),
        )
        return InstitutionalResult.from_judgement(
            "Institutional",
            judgement,
            detail=f"{direction}",
            institutional_pct=inst_pct,
            net_share_change=net_change,
            direction=direction,
            top5_concentration=concentration,
            evidence=_evidence(data),
        )

    def learnings(self, symbol: str, result: InstitutionalResult) -> list[Learning]:
        learnings = super().learnings(symbol, result)
        if result.direction in ("accumulating", "distributing"):
            learnings.append(
                Learning(
                    kind="pattern",
                    content=f"Institutions {result.direction} — net change "
                    f"{num(result.net_share_change, '+,.0f')} shares",
                    tags=("institutional", "smart_money"),
                )
            )
        return learnings


def _evidence(data: InstitutionalData) -> InstitutionalEvidence:
    return InstitutionalEvidence(
        holders=[
            HolderRow(name=h.get("holder"), shares=h.get("shares"), change=h.get("change"))
            for h in data.holders[:_HOLDERS_SHOWN]
        ],
        ownership_trend=[
            OwnershipRow(
                date=t.get("date"),
                investor=t.get("investorName"),
                shares=t.get("sharesNumber"),
                change=t.get("changeInSharesNumber"),
            )
            for t in data.ownership_trend[:_TREND_ROWS_SHOWN]
        ],
    )


def _format_holders(holders: list[dict]) -> str:
    if not holders:
        return "No holder data available."
    lines = ["Holder | Shares | Change"]
    for h in holders[:_HOLDERS_SHOWN]:
        lines.append(
            f"{_name(h.get('holder'))} | {num(h.get('shares'), ',.0f')} | "
            f"{num(h.get('change'), '+,.0f')}"
        )
    return "\n".join(lines)


def _name(value: object) -> str:
    """An investor name from a provider: untrusted text, capped."""
    return untrusted("profile", value, 30) or "Unknown"


def _format_trend(trend: list[dict]) -> str:
    if not trend:
        return "No 13F trend data available."
    lines = ["Date | Investor | Shares | Change"]
    for t in trend[:_TREND_ROWS_SHOWN]:
        lines.append(
            f"{iso_day(t.get('date'))} | {_name(t.get('investorName'))} | "
            f"{num(t.get('sharesNumber'), ',.0f')} | {num(t.get('changeInSharesNumber'), '+,.0f')}"
        )
    return "\n".join(lines)
