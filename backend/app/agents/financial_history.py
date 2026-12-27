"""FinancialHistoryAgent — five-year statement trends and CAGRs (FMP)."""

import asyncio
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, Field

from app.agents.base import Agent, AnalysisResult, neutral_fallback
from app.agents.evidence import Figure
from app.agents.formatting import billions, knowledge_block, pct, table
from app.agents.registry import register_agent
from app.domain.financials import growth_rates
from app.knowledge.store import Learning

_NOTABLE_REVENUE_CAGR = 0.15


class FiscalYear(BaseModel):
    """One fiscal year across the four statements. Margins and ROE are fractions."""

    year: str
    revenue: Figure = None
    gross_profit: Figure = None
    net_income: Figure = None
    ebitda: Figure = None
    total_debt: Figure = None
    cash: Figure = None
    equity: Figure = None
    operating_cash_flow: Figure = None
    capex: Figure = None
    free_cash_flow: Figure = None
    gross_margin: Figure = None
    net_margin: Figure = None
    operating_margin: Figure = None
    return_on_equity: Figure = None


class FinancialHistoryEvidence(BaseModel):
    years: list[FiscalYear] = Field(default_factory=list)  # most recent first


class FinancialHistoryResult(AnalysisResult):
    # None: not computable from the reported years (one year, or a loss at an end)
    revenue_cagr: float | None
    fcf_cagr: float | None
    net_income_cagr: float | None
    evidence: FinancialHistoryEvidence | None = None  # None: stored before evidence was collected


@dataclass(frozen=True)
class FinancialHistoryData:
    income: list[dict]
    balance: list[dict]
    cash_flow: list[dict]
    ratios: list[dict]


@register_agent(
    "financial_history",
    description="Five-year revenue, profit, cash-flow and balance-sheet trends (FMP)",
    recommendation_weight=20,
    company_only=True,
)
class FinancialHistoryAgent(Agent[FinancialHistoryData, FinancialHistoryResult]):
    result_model = FinancialHistoryResult

    async def fetch(self, symbol: str, run_date: date) -> FinancialHistoryData:
        income, balance, cash_flow, ratios = await asyncio.gather(
            self.ctx.fmp.get_income_statements(symbol, limit=5),
            self.ctx.fmp.get_balance_sheets(symbol, limit=5),
            self.ctx.fmp.get_cash_flow_statements(symbol, limit=5),
            self.ctx.fmp.get_financial_ratios(symbol, limit=5),
        )
        return FinancialHistoryData(income, balance, cash_flow, ratios)

    async def analyze(
        self, symbol: str, data: FinancialHistoryData, memory: list[str]
    ) -> FinancialHistoryResult:
        rates = growth_rates(data.income, data.cash_flow)
        if not data.income:
            reason = "No financial history data available"
            return FinancialHistoryResult(
                signal="neutral",
                confidence=0.0,
                reasoning=reason,
                revenue_cagr=None,
                fcf_cagr=None,
                net_income_cagr=None,
                summary=f"Financial history: neutral (0%) — {reason}",
                evidence=FinancialHistoryEvidence(years=_fiscal_years(data)),
            )

        judgement = await self.judge(
            _prompt(symbol, data, rates, memory), fallback=neutral_fallback()
        )
        return FinancialHistoryResult.from_judgement(
            "Financial history",
            judgement,
            detail=f"RevCAGR={_rate(rates.revenue_cagr)}",
            revenue_cagr=rates.revenue_cagr,
            fcf_cagr=rates.fcf_cagr,
            net_income_cagr=rates.net_income_cagr,
            evidence=FinancialHistoryEvidence(years=_fiscal_years(data)),
        )

    def learnings(self, symbol: str, result: FinancialHistoryResult) -> list[Learning]:
        learnings = super().learnings(symbol, result)
        if result.revenue_cagr is not None and abs(result.revenue_cagr) > _NOTABLE_REVENUE_CAGR:
            trend = "growing" if result.revenue_cagr > 0 else "declining"
            learnings.append(
                Learning(
                    kind="pattern",
                    content=f"Revenue {trend} at {result.revenue_cagr:+.1%} CAGR over 5 years",
                    tags=("financials", "revenue", "trend"),
                )
            )
        return learnings


# FiscalYear field → the provider's key, per statement
_INCOME_FIELDS = {
    "revenue": "revenue",
    "gross_profit": "grossProfit",
    "net_income": "netIncome",
    "ebitda": "ebitda",
}
_BALANCE_FIELDS = {
    "total_debt": "totalDebt",
    "cash": "cashAndCashEquivalents",
    "equity": "totalStockholdersEquity",
}
_CASH_FLOW_FIELDS = {
    "operating_cash_flow": "operatingCashFlow",
    "capex": "capitalExpenditure",
    "free_cash_flow": "freeCashFlow",
}
_RATIO_FIELDS = {
    "gross_margin": "grossProfitMargin",
    "net_margin": "netProfitMargin",
    "operating_margin": "operatingProfitMargin",
    "return_on_equity": "returnOnEquity",
}


def _fiscal_years(d: FinancialHistoryData) -> list[FiscalYear]:
    """
    The four tables joined by year: every year any of them showed. No cap of its own —
    one table a year ahead would push the oldest year out; each table is already at
    most five rows. A row without a date can't be placed and is left out.
    """
    years: dict[str, dict] = {}
    for rows, names in (
        (d.income, _INCOME_FIELDS),
        (d.balance, _BALANCE_FIELDS),
        (d.cash_flow, _CASH_FLOW_FIELDS),
        (d.ratios, _RATIO_FIELDS),
    ):
        seen: set[str] = set()
        for row in rows:  # most recent first: the first row of a year wins
            year = str(row.get("date") or "")[:4]
            if len(year) == 4 and year.isdecimal() and year not in seen:
                seen.add(year)
                years.setdefault(year, {}).update({f: row.get(k) for f, k in names.items()})
    return [FiscalYear(year=year, **years[year]) for year in sorted(years, reverse=True)]


def _prompt(symbol: str, d: FinancialHistoryData, rates, memory: list[str]) -> str:
    income = table(
        "Year | Revenue | Gross profit | Net income | EBITDA",
        d.income,
        [
            ("revenue", billions),
            ("grossProfit", billions),
            ("netIncome", billions),
            ("ebitda", billions),
        ],
    )
    balance = table(
        "Year | Total debt | Cash | Equity",
        d.balance,
        [
            ("totalDebt", billions),
            ("cashAndCashEquivalents", billions),
            ("totalStockholdersEquity", billions),
        ],
    )
    cash_flow = table(
        "Year | Operating CF | CapEx | Free CF",
        d.cash_flow,
        [
            ("operatingCashFlow", billions),
            ("capitalExpenditure", billions),
            ("freeCashFlow", billions),
        ],
    )
    ratios = table(
        "Year | Gross margin | Net margin | Op margin | ROE",
        d.ratios,
        [
            ("grossProfitMargin", pct),
            ("netProfitMargin", pct),
            ("operatingProfitMargin", pct),
            ("returnOnEquity", pct),
        ],
    )
    return f"""Symbol: {symbol}

Income statement (most recent first):
{income}

Balance sheet:
{balance}

Cash flow:
{cash_flow}

Margins and returns:
{ratios}

Five-year CAGRs (N/A: not computable from the reported years):
  Revenue: {_rate(rates.revenue_cagr)} | FCF: {_rate(rates.fcf_cagr)}
  Net income: {_rate(rates.net_income_cagr)}

{knowledge_block(memory)}"""


def _rate(value: float | None) -> str:
    """A yearly growth rate with its sign, or N/A when it couldn't be computed."""
    return "N/A" if value is None else f"{value:+.1%}"
