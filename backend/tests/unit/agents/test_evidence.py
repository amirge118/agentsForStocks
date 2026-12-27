"""
The evidence stored with each result (app/agents/evidence.py): the figures and texts
the prompt showed, cleaned on the way in, absent from older results without harm.
"""

import json
import math
from datetime import date, timedelta

import pandas as pd
import pytest
from pydantic import BaseModel
from sqlalchemy import select

from app.agents.catalog import load_agents
from app.agents.evidence import Count, Day, Figure, Label, Link, Prose
from app.agents.refresh import DEFAULTS
from app.agents.registry import registry
from app.agents.runner import AgentRunner
from app.knowledge.store import NullKnowledgeStore
from app.models.agent_result import AgentResult
from tests.factories import INFO, FakeEdgar, FakeFmp, FakeLLM, FakeYFinance, make_context

load_agents()

DAY = date(2026, 10, 23)
NAN, INF = float("nan"), float("inf")
HOSTILE = "Buy\x00 now\u202e <script>alert(1)</script> " + "x" * 5_000
WITH_EVIDENCE = [
    "market_scanner",
    "fundamentals",
    "technicals",
    "sentiment",
    "valuation",
    "broad_analysis",
    "financial_history",
    "moat",
    "risk",
    "growth",
    "institutional",
    "earnings",
]


async def _stored(session_factory, name: str, **providers) -> dict:
    """One run through AgentRunner; the result_json it stored."""
    agent = registry.get(name).agent_cls(make_context(**providers))
    outcome = await AgentRunner(session_factory, NullKnowledgeStore()).run(agent, "AAPL", DAY)
    assert outcome.status == "completed", outcome.error
    async with session_factory() as session:
        row = await session.scalar(select(AgentResult).where(AgentResult.agent_type == name))
    json.dumps(row.result_json, allow_nan=False)  # what Postgres would take
    return row.result_json


class _Fields(BaseModel):
    figure: Figure = None
    count: Count = None
    day: Day = None
    label: Label = None
    prose: Prose = None
    link: Link = None


@pytest.mark.unit
@pytest.mark.parametrize("value", [None, NAN, INF, -INF, "12", True, 10**400, pd.NA, pd.NaT])
def test_an_unusable_value_is_unknown_never_zero(value: object) -> None:
    fields = _Fields(figure=value, count=value, day=value, link=value)
    assert (fields.figure, fields.count, fields.day, fields.link) == (None, None, None, None)


@pytest.mark.unit
def test_zero_is_kept_and_text_is_cleaned_and_capped() -> None:
    fields = _Fields(figure=0, count=0.0, day="2026-01-02 00:00:00", label=HOSTILE, prose=HOSTILE)
    assert (fields.figure, fields.count, fields.day) == (0.0, 0, "2026-01-02")
    assert fields.label is not None and len(fields.label) == 80
    assert fields.prose is not None and len(fields.prose) == 1_500
    assert not set("<>\x00\u202e") & set(fields.label + fields.prose)
    assert _Fields(label=NAN, prose="\x00").model_dump(exclude_none=True) == {}


@pytest.mark.unit
@pytest.mark.parametrize(
    "value",
    [
        "javascript:alert(1)",
        "JavaScript://x.com/%0Aalert(1)",
        "data:text/html,<b>",
        "//no-scheme.example",
        "/relative",
        "https://",
        "https://bank.example@evil.example/",
        "https://a.example/ b",
        "https://a.example/\x00",
        "https://[broken",
        "https://a.example/" + "a" * 600,
    ],
)
def test_an_unsafe_link_is_dropped(value: str) -> None:
    assert _Fields(link=value).link is None


@pytest.mark.unit
async def test_financial_history_joins_the_statements_by_year(session_factory) -> None:
    years = (await _stored(session_factory, "financial_history"))["evidence"]["years"]
    assert [y["year"] for y in years] == ["2025", "2024", "2023", "2022", "2021"]
    assert years[0] == {
        "year": "2025",
        "revenue": 4e11,
        "gross_profit": 1.8e11,
        "net_income": 1e11,
        "ebitda": 1.3e11,
        "total_debt": 1e11,
        "cash": 6e10,
        "equity": 7e10,
        "operating_cash_flow": 1.1e11,
        "capex": -1e10,
        "free_cash_flow": 1e11,
        "gross_margin": 0.45,
        "net_margin": 0.25,
        "operating_margin": 0.3,
        "return_on_equity": 1.5,
    }


@pytest.mark.unit
async def test_financial_history_keeps_partial_rows_and_drops_undated_ones(
    session_factory,
) -> None:
    fmp = FakeFmp(
        income=[{"date": "2025-09-30", "revenue": None}, {"revenue": 1.0}],
        balance=[],
        cash_flow=[{"date": "2024-09-30", "freeCashFlow": 0, "capitalExpenditure": NAN}],
        ratios=[],
    )
    stored = await _stored(session_factory, "financial_history", fmp=fmp)
    first, second = stored["evidence"]["years"]
    assert (first["year"], first["revenue"], first["cash"]) == ("2025", None, None)
    assert (second["year"], second["free_cash_flow"], second["capex"]) == ("2024", 0.0, None)


@pytest.mark.unit
async def test_growth_stores_the_estimates_and_which_document_was_read(session_factory) -> None:
    evidence = (await _stored(session_factory, "growth"))["evidence"]
    assert evidence["estimates"] == [
        {"period": "2027", "revenue_avg": 4.5e11, "eps_avg": 7.5, "analysts": 30}
    ]
    assert evidence["revenue_growth"][0]["year"] == "2025"
    assert evidence["revenue_growth"][0]["growth"] == pytest.approx(0.08)
    assert evidence["documents"] == [
        {"source": "Earnings call transcript", "date": "2026-07-30", "quarter": 2, "year": 2026}
    ]
    assert "services TAM" not in json.dumps(evidence)  # the text itself is not stored


@pytest.mark.unit
async def test_earnings_stores_the_quarters_and_the_reaction(session_factory) -> None:
    fmp = FakeFmp(
        surprises=[
            {"date": "2099-01-01", "epsActual": None, "epsEstimated": 2.0},
            {"date": "2025-10-30", "epsActual": 1.6, "epsEstimated": 1.5},
            {"date": "2025-07-30", "epsActual": NAN, "epsEstimated": None},
        ]
    )
    evidence = (await _stored(session_factory, "earnings", fmp=fmp))["evidence"]
    newest, partial = evidence["quarters"]
    assert (newest["date"], newest["eps_actual"], newest["eps_estimated"]) == (
        "2025-10-30",
        1.6,
        1.5,
    )
    assert newest["surprise_pct"] == pytest.approx(6.667, abs=0.001)
    assert (partial["eps_actual"], partial["surprise_pct"]) == (None, None)
    assert math.isfinite(evidence["avg_3d_return_pct"])


@pytest.mark.unit
async def test_earnings_without_a_measured_reaction_stores_none(session_factory) -> None:
    yfinance = FakeYFinance(history=pd.DataFrame())
    stored = await _stored(session_factory, "earnings", yfinance=yfinance)
    assert stored["evidence"]["avg_3d_return_pct"] is None


class _News(FakeYFinance):
    async def get_news(self, symbol: str, count: int = 20) -> list[dict]:
        return [
            {
                "content": {
                    "title": "New shape",
                    "pubDate": "2026-10-22T10:00:00Z",
                    "provider": {"displayName": "Wire"},
                    "canonicalUrl": {"url": "https://news.example/a"},
                }
            },
            {
                "title": "Old shape",
                "publisher": "Desk",
                "providerPublishTime": 1_760_000_000,
                "link": "javascript:alert(1)",
            },
            {"title": HOSTILE, "link": 5, "providerPublishTime": 1e30, "content": "?"},
            {"title": "\x00"},
            *[{"title": f"extra {i}"} for i in range(30)],
        ]

    async def get_insider_transactions(self, symbol: str) -> list[dict]:
        today = date.today()
        sale = {"Transaction": "Sale", "Insider": "Jane Roe", "Position": "Director"}
        return [
            {**sale, "Start Date": today.isoformat(), "Shares": 10, "Value": 100.0},
            {**sale, "Start Date": today.isoformat(), "Shares": 5, "Value": NAN},
            {
                "Transaction": "Purchase",
                "Start Date": today - timedelta(days=1),
                "Insider": NAN,
                "Shares": 7,
                "Value": 70.0,
            },
            {**sale, "Start Date": "2001-01-01"},  # outside the lookback: not scored
            {"Transaction": "Gift", "Start Date": today.isoformat()},  # neither: not scored
        ]


@pytest.mark.unit
async def test_sentiment_stores_the_headlines_and_the_scored_trades(session_factory) -> None:
    evidence = (await _stored(session_factory, "sentiment", yfinance=_News()))["evidence"]

    new, old, hostile, *rest = evidence["headlines"]
    assert new == {
        "title": "New shape",
        "publisher": "Wire",
        "date": "2026-10-22",
        "link": "https://news.example/a",
    }
    assert old == {"title": "Old shape", "publisher": "Desk", "date": "2025-10-09", "link": None}
    assert len(hostile["title"]) == 300 and hostile["date"] is None and hostile["link"] is None
    assert not set("<>\x00\u202e") & set(hostile["title"])
    assert len(rest) == 6  # 10 items read, one of them with nothing left after cleaning

    sale, purchase = evidence["insider_trades"]
    assert sale == {
        "date": date.today().isoformat(),
        "name": "Jane Roe",
        "role": "Director",
        "side": "sell",
        "shares": 15.0,  # two price tranches of one decision
        "value": None,  # one tranche didn't report it: no partial total
    }
    assert (purchase["side"], purchase["name"], purchase["value"]) == ("buy", None, 70.0)


@pytest.mark.unit
async def test_institutional_stores_capped_holders_and_the_trend(session_factory) -> None:
    holders = [{"holder": HOSTILE, "shares": NAN}] + [
        {"holder": f"Fund {i}", "shares": 100 - i, "change": -i} for i in range(20)
    ]
    stored = await _stored(session_factory, "institutional", fmp=FakeFmp(holders=holders))
    evidence = stored["evidence"]
    assert len(evidence["holders"]) == 10
    assert len(evidence["holders"][0]["name"]) == 80
    assert evidence["holders"][0]["shares"] is None and evidence["holders"][0]["change"] is None
    assert evidence["holders"][1] == {"name": "Fund 0", "shares": 100.0, "change": 0.0}
    assert evidence["ownership_trend"] == [
        {"date": "2026-06-30", "investor": "Vanguard", "shares": 1.3e9, "change": 1e7}
    ]


@pytest.mark.unit
async def test_the_smaller_figures_of_the_other_agents(session_factory) -> None:
    fmp = FakeFmp()
    fmp.data["profile"] |= {
        "ceo": "Tim Cook",
        "fullTimeEmployees": "164000",
        "ipoDate": "1980-12-12",
    }
    stored = {
        name: (await _stored(session_factory, name, fmp=fmp))["evidence"]
        for name in ("broad_analysis", "risk", "valuation", "moat", "market_scanner")
    }
    assert stored["broad_analysis"] == {
        "ceo": "Tim Cook",
        "employees": 164000,
        "ipo_date": "1980-12-12",
        "description": "Phones.",
    }
    assert stored["risk"] == {"short_ratio": 1.5, "liquidity_trend": "cash increasing"}
    assert stored["valuation"]["cash_flow_source"] == "owner earnings"
    assert stored["valuation"]["cash_flow"] == INFO["netIncomeToCommon"]
    assert stored["valuation"]["rule_signal"] in ("bullish", "bearish", "neutral")
    assert stored["moat"] == {"industry": "Consumer Electronics"}
    assert stored["market_scanner"] == {
        "sector": "Technology",
        "market_cap": 2.0e12,
        "trailing_pe": 28.0,
        "forward_pe": 25.0,
        "quote_type": INFO.get("quoteType"),
    }
    for name in ("fundamentals", "technicals"):
        assert all((await _stored(session_factory, name))["evidence"].values())


@pytest.mark.unit
@pytest.mark.parametrize("name", WITH_EVIDENCE)
async def test_empty_providers_leave_the_evidence_empty(session_factory, name: str) -> None:
    class _Nothing(FakeYFinance):
        async def get_news(self, symbol: str, count: int = 20) -> list[dict]:
            return []

        async def get_insider_transactions(self, symbol: str) -> list[dict]:
            return []

    empty = FakeFmp(
        profile={},
        income=[],
        balance=[],
        cash_flow=[],
        ratios=[],
        surprises=[],
        transcripts={},
        estimates=[],
        holders=[],
        ownership=[],
    )
    stored = await _stored(
        session_factory,
        name,
        fmp=empty,
        yfinance=_Nothing(info={}, history=pd.DataFrame()),
        edgar=FakeEdgar(business=" ", risk=" "),
    )
    evidence = stored["evidence"]
    assert evidence is not None, "a fresh run says 'nothing returned', not 'not collected'"
    # The rules' own outputs exist even without data
    computed = {"cash_flow_source", "rule_signal", "rule_confidence", "majority"}
    computed |= {"agreeing", "base_confidence"}
    for key, value in evidence.items():
        if key not in computed:
            assert value is None or value == [], (name, key, value)


@pytest.mark.unit
@pytest.mark.parametrize("name", WITH_EVIDENCE)
async def test_a_result_stored_before_evidence_reads_as_not_collected(
    session_factory, name: str
) -> None:
    current = await _stored(session_factory, name)
    old = {k: v for k, v in current.items() if k != "evidence"}
    assert registry.get(name).agent_cls.result_model.model_validate(old).evidence is None


@pytest.mark.unit
@pytest.mark.parametrize("name", [n for n in WITH_EVIDENCE if DEFAULTS[n].max_age_days > 0])
async def test_a_copy_of_an_old_result_keeps_no_evidence(session_factory, name: str) -> None:
    current = await _stored(session_factory, name)
    async with session_factory() as session:
        row = await session.scalar(select(AgentResult).where(AgentResult.agent_type == name))
        row.result_json = {k: v for k, v in current.items() if k != "evidence"}
        await session.commit()

    llm = FakeLLM()
    agent = registry.get(name).agent_cls(make_context(llm=llm))
    runner = AgentRunner(session_factory, NullKnowledgeStore())
    outcome = await runner.run(agent, "AAPL", DAY + timedelta(days=1))

    assert outcome.status == "reused" and not llm.calls
    async with session_factory() as session:
        copy = await session.scalar(
            select(AgentResult).where(AgentResult.run_date == DAY + timedelta(days=1))
        )
    assert copy.result_json["evidence"] is None


@pytest.mark.unit
async def test_the_evidence_keeps_only_the_rows_the_prompt_showed(session_factory) -> None:
    estimate = {"date": "2027-09-30", "revenueAvg": 1.0}
    trend = {"date": "2026-06-30", "investorName": "Fund", "sharesNumber": 1}
    fmp = FakeFmp(estimates=[estimate] * 9, ownership=[trend] * 12)
    growth = await _stored(session_factory, "growth", fmp=fmp)
    institutional = await _stored(session_factory, "institutional", fmp=fmp)
    assert len(growth["evidence"]["estimates"]) == 4
    assert len(institutional["evidence"]["ownership_trend"]) == 8


@pytest.mark.unit
async def test_a_missing_short_ratio_is_unknown_not_zero(session_factory) -> None:
    info = {k: v for k, v in INFO.items() if k != "shortRatio"}
    stored = await _stored(session_factory, "risk", yfinance=FakeYFinance(info=info))
    assert stored["evidence"]["short_ratio"] is None


@pytest.mark.unit
async def test_a_statement_a_year_ahead_doesnt_push_out_the_oldest_year(session_factory) -> None:
    fmp = FakeFmp()
    newer = {"date": "2026-09-30", "totalDebt": 2e11}
    fmp.data["balance"] = [newer, *fmp.data["balance"][:4]]  # five rows, one year ahead
    years = (await _stored(session_factory, "financial_history", fmp=fmp))["evidence"]["years"]
    assert [y["year"] for y in years] == ["2026", "2025", "2024", "2023", "2022", "2021"]
    assert years[-1]["revenue"] is not None


@pytest.mark.unit
async def test_the_largest_evidence_stays_small(session_factory) -> None:
    wide = "\u00e9" * 10_000

    class _Wide(FakeYFinance):
        async def get_news(self, symbol: str, count: int = 20) -> list[dict]:
            link = "https://news.example/" + "a" * 470
            return [{"title": wide, "publisher": wide, "link": link}] * 20

        async def get_insider_transactions(self, symbol: str) -> list[dict]:
            today = date.today().isoformat()
            return [
                {"Transaction": "Sale", "Start Date": today, "Insider": f"{i}{wide}"}
                for i in range(50)
            ]

    fmp = FakeFmp(holders=[{"holder": wide, "shares": 1.0, "change": 1.0}] * 50)
    fmp.data["profile"]["description"] = wide
    for name in ("sentiment", "institutional", "broad_analysis", "financial_history"):
        stored = await _stored(session_factory, name, fmp=fmp, yfinance=_Wide())
        size = len(json.dumps(stored["evidence"], ensure_ascii=False).encode())
        assert size < 18_000, (name, size)


@pytest.mark.unit
async def test_a_historical_run_stores_only_what_was_known_then(session_factory) -> None:
    agent = registry.get("institutional").agent_cls(make_context())
    runner = AgentRunner(session_factory, NullKnowledgeStore())
    outcome = await runner.run(agent, "AAPL", DAY, as_of=date(2026, 7, 1))
    assert outcome.status == "completed", outcome.error
    evidence = outcome.result.model_dump(mode="json")["evidence"]
    assert evidence == {"holders": [], "ownership_trend": []}  # today's holders, and a 13F
    # summary not yet filed on that day
