"""Invented stored results (AAPL-like) with every field of every agent filled."""

import copy
from typing import Any

from app.domain.explanations.questions import StoredResult
from tests.unit.domain.explanation_cases import RUN, recommendation

_ANALYSTS: dict[str, tuple[str, float]] = {
    "financial_history": ("bullish", 80),
    "valuation": ("neutral", 50),
    "moat": ("bullish", 90),
    "risk": ("bearish", 61),
    "broad_analysis": ("bullish", 70),
    "growth": ("bullish", 60),
    "institutional": ("neutral", 50),
    "earnings": ("bullish", 80),
}

_YEAR = {
    "year": "2026",
    "revenue": 4.1e11,
    "gross_profit": 1.9e11,
    "net_income": 1.1e11,
    "ebitda": 1.4e11,
    "total_debt": 9.9e10,
    "cash": 3.3e10,
    "equity": 6.6e10,
    "operating_cash_flow": 1.2e11,
    "capex": -1.1e10,
    "free_cash_flow": 1.09e11,
    "gross_margin": 0.46,
    "net_margin": 0.26,
    "operating_margin": 0.31,
    "return_on_equity": 1.55,
}

_FIELDS: dict[str, dict[str, Any]] = {
    "broad_analysis": {
        "company_name": "Apple Inc.",
        "sector": "Technology",
        "industry": "Consumer Electronics",
        "market_cap_b": 3421.0,
        "evidence": {
            "ceo": "Jane Placeholder",
            "employees": 1234,
            "ipo_date": "1980-12-12",
            "description": "Designs phones and computers.",
        },
    },
    "financial_history": {
        "revenue_cagr": 0.078,
        "fcf_cagr": -0.012,
        "net_income_cagr": 0.091,
        "evidence": {"years": [_YEAR]},
    },
    "moat": {
        "avg_gross_margin": 0.445,
        "gross_margin_variance": 0.000144,
        "intangibles_pct": 0.07,
        "moat_keywords": ["brand", "switching cost"],
        "evidence": {"industry": "Consumer Electronics"},
    },
    "fundamentals": {
        "factors": [
            {"name": "profitability", "signal": "bullish", "score": 1.0, "detail": "ROE=150.0%"},
            {"name": "growth", "signal": "neutral", "score": 0.5, "detail": "Rev=6.0%"},
            {"name": "financial_health", "signal": "neutral", "score": 0.5, "detail": "CR=0.9"},
            {
                "name": "valuation",
                "signal": "bearish",
                "score": 0.0,
                "detail": "P/E=33 P/B=48.2 P/S=8.9",
            },
        ],
        "evidence": {"majority": "neutral", "agreeing": 2, "base_confidence": 50.0},
    },
    "growth": {
        "transcript_available": True,
        "analyst_coverage": 4,
        "earnings_release_used": False,
        "evidence": {
            "estimates": [
                {"period": "2027", "revenue_avg": 4.5e11, "eps_avg": 7.5, "analysts": 30}
            ],
            "revenue_growth": [{"year": "2026", "growth": 0.064}],
            "documents": [
                {
                    "source": "Earnings call transcript",
                    "date": "2026-10-30",
                    "quarter": 4,
                    "year": 2026,
                }
            ],
        },
    },
    "earnings": {
        "quarters_analyzed": 4,
        "beat_rate": 0.75,
        "avg_surprise_pct": 4.2,
        "avg_1d_return": 1.3,
        "next_earnings": "2027-01-29",
        "evidence": {
            "quarters": [
                {
                    "date": "2026-10-30",
                    "eps_actual": 1.6,
                    "eps_estimated": 1.5,
                    "surprise_pct": 6.7,
                }
            ],
            "avg_3d_return_pct": 2.1,
        },
    },
    "valuation": {
        "dcf": {"bear": 2.1e12, "base": 2.7e12, "bull": 3.3e12},
        "earnings_power_value": 1.7e12,
        "ev_ebitda_value": 2.9e12,
        "avg_intrinsic_value": 2.8e12,
        "margin_of_safety": -0.18,
        "market_cap": 3.4e12,
        "growth_rate": 0.078,
        "growth_source": "revenue history",
        "discount_rate": 0.092,
        "implied_growth": 0.12,
        "cash_flow_dcf_fits": True,
        "evidence": {
            "cash_flow": 1.05e11,
            "cash_flow_source": "owner earnings",
            "rule_signal": "neutral",
            "rule_confidence": 50.0,
        },
    },
    "risk": {
        "debt_to_equity": 1.5,
        "current_ratio": 0.98,
        "beta": 1.21,
        "risk_keywords": ["litigation"],
        "evidence": {"short_ratio": 1.4, "liquidity_trend": "cash declining"},
    },
    "technicals": {
        "strategies": {"trend": 0.5, "momentum": 0.2},
        "composite": 0.31,
        "evidence": {"rule_signal": "bullish"},
    },
    "sentiment": {
        "insider": {"signal": "bearish", "confidence": 70.0, "detail": "buys=1 sells=4"},
        "news": {"signal": "bullish", "confidence": 60.0, "detail": "8 headlines analyzed"},
        "evidence": {
            "headlines": [
                {
                    "title": "A new phone is announced",
                    "publisher": "Example Wire",
                    "date": "2026-12-23",
                    "link": "https://example.com/a",
                }
            ],
            "insider_trades": [
                {
                    "date": "2026-12-01",
                    "name": "John Placeholder",
                    "role": "Officer",
                    "side": "sell",
                    "shares": 100.0,
                    "value": 20000.0,
                }
            ],
        },
    },
    "market_scanner": {
        "observations": ["volume above average"],
        "risk_level": "low",
        "metrics": {
            "price": 212.4,
            "change_pct": 0.8,
            "sma_20": 205.1,
            "sma_50": 201.7,
            "price_vs_sma20_pct": 3.6,
            "volume_ratio": 1.1,
        },
        "evidence": {
            "sector": "Technology",
            "market_cap": 3.4e12,
            "trailing_pe": 33.0,
            "forward_pe": 29.0,
            "quote_type": "EQUITY",
        },
    },
    "institutional": {
        "institutional_pct": 0.61,
        "net_share_change": 8.0e6,
        "direction": "accumulating",
        "top5_concentration": 0.72,
        "evidence": {
            "holders": [{"name": "Example Capital", "shares": 1.3e9, "change": 1.0e7}],
            "ownership_trend": [
                {
                    "date": "2026-09-30",
                    "investor": "Example Capital",
                    "shares": 1.3e9,
                    "change": 1.0e7,
                }
            ],
        },
    },
    "outcome_review": {
        "lessons": [
            {
                "decision_date": "2026-11-20",
                "signal": "bullish",
                "confidence": 65.0,
                "horizon_days": 20,
                "benchmark": "SPY",
                "raw_return": 0.04,
                "alpha": 0.015,
                "hit": True,
                "text": "Alpha +1.5% backs the call; margins held.",
            }
        ]
    },
}


def _base(agent: str) -> dict[str, Any]:
    signal, confidence = _ANALYSTS.get(agent, ("neutral", 40))
    return {
        "signal": signal,
        "confidence": float(confidence),
        "reasoning": f"What the {agent} analyst wrote.",
        "summary": f"{agent}: {signal}",
        "data_gaps": [],
        "contract_violations": [],
        "compliance": None,
        "needs_review": [],
        "reused_from": None,
    }


def full_results() -> dict[str, dict[str, Any]]:
    """{agent: result_json} as the current code writes it; a fresh copy each call."""
    fields = copy.deepcopy(_FIELDS)
    fields["recommendation"] = {
        **recommendation(_ANALYSTS),
        "agents_missing": ["example"],
        "compliance": {"status": "pass", "findings": [], "original_reasoning": None},
        "disclaimer": "Not investment advice.",
    }
    for row in fields["recommendation"]["agent_breakdown"]:
        row.update(
            contribution=1.0,
            reasoning="The analyst's words.",
            compliance_status="flag",
            compliance_findings=[{"rule": "r", "severity": "flag", "phrase": "p"}],
            needs_review=False,
        )
    return {name: {**_base(name), **result} for name, result in fields.items()}


def stored(results: dict[str, dict[str, Any]]) -> dict[str, StoredResult]:
    return {name: StoredResult(RUN, result) for name, result in results.items()}
