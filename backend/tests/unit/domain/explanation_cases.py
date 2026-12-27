"""Invented stored results (AAPL-like and JPM-like) for the explanation tests."""

from datetime import date
from typing import Any

from app.domain.explanations.questions import StoredResult

RUN = date(2026, 12, 24)
TODAY = date(2026, 12, 27)


def _stored(results: dict[str, dict[str, Any]]) -> dict[str, StoredResult]:
    return {name: StoredResult(RUN, result) for name, result in results.items()}


def apple() -> dict[str, StoredResult]:
    return _stored(
        {
            "recommendation": {
                "action": "HOLD",
                "weighted_score": 34.5,
                "agents_available": 8,
                "risk_override_applied": True,
                "compliance": {"status": "pass"},
            },
            "broad_analysis": {
                "company_name": "Apple Inc.",
                "industry": "Consumer Electronics",
                "sector": "Technology",
                "market_cap_b": 3421.0,
            },
            "moat": {"avg_gross_margin": 0.445, "gross_margin_variance": 0.000144},
            "financial_history": {"revenue_cagr": 0.078, "fcf_cagr": -0.012},
            "fundamentals": {
                "factors": [
                    {"name": "profitability", "signal": "bullish", "detail": "ROE=150.0%"},
                    {"name": "growth", "signal": "neutral", "detail": "Rev=6.0%"},
                    {"name": "financial_health", "signal": "neutral", "detail": "CR=0.9"},
                    {"name": "valuation", "signal": "bearish", "detail": "P/E=33 P/B=48.2 P/S=8.9"},
                ]
            },
            "growth": {"evidence": {"revenue_growth": [{"year": "2026", "growth": 0.064}]}},
            "earnings": {
                "quarters_analyzed": 8,
                "beat_rate": 0.875,
                "next_earnings": "2027-01-28",
            },
            "valuation": {
                "avg_intrinsic_value": 2.4e12,
                "margin_of_safety": -0.298,
                "market_cap": 3.421e12,
                "implied_growth": 0.141,
                "growth_rate": 0.07,
                "growth_source": "revenue, 4-year history",
                "cash_flow_dcf_fits": True,
            },
            "risk": {"debt_to_equity": 1.52, "current_ratio": 0.89, "beta": 1.11},
            "technicals": {"composite": 0.27, "strategies": {"trend": 0.5}},
            "sentiment": {
                "insider": {"signal": "bearish", "detail": "buys=0 sells=4"},
                "news": {"signal": "bullish", "detail": "10 headlines analyzed"},
            },
            "market_scanner": {
                "metrics": {"price_vs_sma20_pct": 2.14},
                "evidence": {"quote_type": "EQUITY"},
            },
            "institutional": {"direction": "distributing"},
        }
    )


def bank() -> dict[str, StoredResult]:
    """A lender: no gross margin, no current ratio, a model that fits weakly."""
    return _stored(
        {
            "recommendation": {
                "action": "SELL",
                "weighted_score": 9.75,
                "agents_available": 8,
                "risk_override_applied": False,
                "compliance": {"status": "pass"},
            },
            "broad_analysis": {
                "company_name": "JPMorgan Chase & Co.",
                "industry": "Banks - Diversified",
                "sector": "Financial Services",
                "market_cap_b": 812.4,
            },
            "moat": {
                "avg_gross_margin": 0.0,
                "gross_margin_variance": 0.0,
                "data_gaps": [],
            },
            "financial_history": {"revenue_cagr": 0.182, "fcf_cagr": None},
            "fundamentals": {
                "factors": [
                    {"name": "profitability", "signal": "bullish", "detail": "ROE=16.0%"},
                    {"name": "growth", "signal": "bullish", "detail": "Rev=12.0%"},
                    {"name": "financial_health", "signal": "neutral", "detail": "CR=N/A (no data)"},
                    {"name": "valuation", "signal": "bullish", "detail": "P/E=13 P/B=1.6 P/S=N/A"},
                ]
            },
            "growth": {"evidence": {"revenue_growth": [{"year": "2026", "growth": -0.031}]}},
            "earnings": {"quarters_analyzed": 3, "beat_rate": 1.0, "next_earnings": "Unknown"},
            "valuation": {
                "avg_intrinsic_value": 1.1e12,
                "margin_of_safety": 0.354,
                "market_cap": 8.124e11,
                "implied_growth": 0.02,
                "growth_rate": 0.11,
                "growth_source": "revenue, 4-year history",
                "cash_flow_dcf_fits": False,
            },
            "risk": {
                "debt_to_equity": 3.4,
                "current_ratio": None,
                "beta": 0.76,
                "data_gaps": [],
            },
            "technicals": {"composite": -0.05, "strategies": {"trend": -0.1}},
            "sentiment": {
                "insider": {"signal": "neutral", "detail": "No recent insider trades (90d)"},
                "news": {"signal": "neutral", "detail": "News classification unavailable"},
            },
            "market_scanner": {
                "metrics": {"price_vs_sma20_pct": -1.3},
                "evidence": {"quote_type": "EQUITY"},
            },
            "institutional": {"direction": "unknown", "data_gaps": ["holders"]},
        }
    )


def fund() -> dict[str, StoredResult]:
    base = apple()
    scan = {"metrics": {"price_vs_sma20_pct": 0.8}, "evidence": {"quote_type": "ETF"}}
    return {
        "technicals": base["technicals"],
        "sentiment": StoredResult(
            RUN,
            {
                "insider": {"signal": "neutral", "detail": "No insider trade data"},
                "news": {"signal": "neutral", "detail": "10 headlines analyzed"},
            },
        ),
        "market_scanner": StoredResult(RUN, scan),
    }
