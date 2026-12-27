"""BroadAnalysisAgent — business model and competitive position (FMP profile + 10-K Item 1)."""

import asyncio
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel

from app.agents.base import Agent, AnalysisResult, neutral_fallback
from app.agents.evidence import Count, Day, Label, Prose
from app.agents.formatting import iso_day, knowledge_block, plain_number
from app.agents.registry import register_agent
from app.llm.untrusted import untrusted

# The opening of the Business section is its overview; moat and risk read the rest
# (was 8,000 chars — the same text moat also receives)
_BUSINESS_CHARS = 4_000
_DESCRIPTION_CHARS = 1_500
_SHORT_FIELD_CHARS = 80


def _head_count(value: object) -> int | None:
    """FMP sends the head count as a number or a digit string; anything else is unknown."""
    if isinstance(value, str) and value.strip().isdecimal():
        value = int(value.strip()[:12])
    count = plain_number(value)
    return int(count) if count else None


def _employees(value: object) -> str:
    count = _head_count(value)
    return "Unknown" if count is None else str(count)


class BroadEvidence(BaseModel):
    ceo: Label = None
    employees: Count = None
    ipo_date: Day = None
    description: Prose = None  # the provider's company description, capped as in the prompt


class BroadAnalysisResult(AnalysisResult):
    company_name: str
    sector: str
    industry: str
    market_cap_b: float | None  # None: not reported (e.g. withheld in a historical run)
    evidence: BroadEvidence | None = None  # None: stored before evidence was collected


@dataclass(frozen=True)
class BroadAnalysisData:
    profile: dict
    business_text: str
    info: dict


@register_agent(
    "broad_analysis",
    description="Business quality and competitive landscape (FMP + SEC 10-K)",
    recommendation_weight=10,
    company_only=True,
)
class BroadAnalysisAgent(Agent[BroadAnalysisData, BroadAnalysisResult]):
    result_model = BroadAnalysisResult

    async def fetch(self, symbol: str, run_date: date) -> BroadAnalysisData:
        profile, business_text, info = await asyncio.gather(
            self.ctx.fmp.get_company_profile(symbol),
            self.ctx.edgar.get_business_section(symbol),
            self.ctx.yfinance.get_info(symbol),
        )
        return BroadAnalysisData(profile=profile, business_text=business_text, info=info)

    async def analyze(
        self, symbol: str, data: BroadAnalysisData, memory: list[str]
    ) -> BroadAnalysisResult:
        p, info = data.profile, data.info
        name = p.get("companyName") or symbol
        sector = p.get("sector") or info.get("sector") or "Unknown"
        industry = p.get("industry") or info.get("industry") or "Unknown"
        sector_text = untrusted("profile", sector, _SHORT_FIELD_CHARS) or "Unknown"
        industry_text = untrusted("profile", industry, _SHORT_FIELD_CHARS) or "Unknown"
        cap = plain_number(p.get("marketCap") or info.get("marketCap"))
        market_cap_b = cap / 1e9 if cap is not None and cap > 0 else None
        cap_text = "N/A" if market_cap_b is None else f"${market_cap_b:.1f}B"

        description = untrusted("profile", p.get("description"), _DESCRIPTION_CHARS, multiline=True)
        business = untrusted("filing", data.business_text, _BUSINESS_CHARS, multiline=True)
        ceo = untrusted("profile", p.get("ceo"), _SHORT_FIELD_CHARS) or "Unknown"
        employees = _employees(p.get("fullTimeEmployees"))
        ipo = iso_day(p.get("ipoDate")).replace("?", "Unknown")
        judgement = await self.judge(
            f"""Symbol: {symbol} | Company: {untrusted("profile", name, _SHORT_FIELD_CHARS)}
Sector: {sector_text} | Industry: {industry_text}
Market cap: {cap_text} | CEO: {ceo} | \
Employees: {employees} | IPO: {ipo}

Company description (FMP):
{description}

Business section from the latest 10-K (SEC EDGAR):
{business or 'Not available'}

{knowledge_block(memory)}""",
            fallback=neutral_fallback(),
        )
        return BroadAnalysisResult.from_judgement(
            "Broad analysis",
            judgement,
            company_name=name,
            sector=sector,
            industry=industry,
            market_cap_b=market_cap_b,
            evidence=BroadEvidence(
                ceo=p.get("ceo"),
                employees=_head_count(p.get("fullTimeEmployees")),
                ipo_date=p.get("ipoDate"),
                description=p.get("description"),
            ),
        )
