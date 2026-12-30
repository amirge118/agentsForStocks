"""
The sector a stock is shown under (ADR-0001 §3). The user's correction is for display
only: no agent, provider or valuation code reads it.
"""

import unicodedata
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, get_args

from app.domain.explanations.questions import StoredResult
from app.domain.explanations.sentence import provider_text
from app.domain.explanations.stock import is_stored_fund

# The 11 names Yahoo and FMP share, as keys a correction may hold
SectorKey = Literal[
    "technology",
    "healthcare",
    "financial_services",
    "consumer_cyclical",
    "consumer_defensive",
    "communication_services",
    "industrials",
    "energy",
    "utilities",
    "real_estate",
    "basic_materials",
]
# `fund` and `unclassified` are derived, never stored
EffectiveSector = SectorKey | Literal["fund", "unclassified"]

# In the order the site lists them
SECTOR_LABELS: dict[str, str] = {
    "technology": "טכנולוגיה",
    "healthcare": "בריאות",
    "financial_services": "שירותים פיננסיים",
    "consumer_cyclical": "צריכה מחזורית",
    "consumer_defensive": "צריכה בסיסית",
    "communication_services": "תקשורת",
    "industrials": "תעשייה",
    "energy": "אנרגיה",
    "utilities": "חשמל, גז ומים",
    "real_estate": 'נדל"ן',
    "basic_materials": "חומרי גלם",
    "fund": "קרנות",
    "unclassified": "ללא סיווג",
}
# The provider writes a key's name with spaces and capitals ("Real Estate")
_BY_PROVIDER_NAME = {key.replace("_", " "): key for key in get_args(SectorKey)}

NICHE_MAX_CHARS = 40
# Control, format (direction marks, zero width), surrogate, private use, unassigned,
# line and paragraph separators
_REFUSED = frozenset({"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"})

# {agent: (run_date, result_json)} as stored
StoredRows = dict[str, tuple[date, Any]]


@dataclass(frozen=True)
class Correction:
    sector: str | None
    niche: str | None


@dataclass(frozen=True)
class Classification:
    symbol: str
    sector: str  # the effective one: an EffectiveSector
    sector_label: str
    user_sector: str | None
    niche: str | None
    provider_sector: str | None
    provider_industry: str | None
    corrected: bool


def niche_error(niche: str) -> str | None:
    """Why this text can't be a niche; None when it can. Judged before trimming."""
    if any(unicodedata.category(char) in _REFUSED for char in niche):
        return "A niche is one line, without control or direction characters"
    if len(niche.strip()) > NICHE_MAX_CHARS:
        return f"A niche is at most {NICHE_MAX_CHARS} characters"
    return None


def classify(symbol: str, rows: StoredRows, correction: Correction | None) -> Classification:
    """First match wins: a fund, the user's sector, the provider's, unclassified."""
    stored = {agent: StoredResult(day, result) for agent, (day, result) in rows.items()}
    profile = stored.get("broad_analysis")
    result = profile.result if profile else {}
    provider = provider_text("sector", result.get("sector"))
    industry = provider_text("industry", result.get("industry"))

    user_sector = None
    if correction and correction.sector in get_args(SectorKey):
        user_sector = correction.sector

    if is_stored_fund(stored.get("market_scanner")):
        sector = "fund"
    elif user_sector:
        sector = user_sector
    else:
        name = provider.display.lower() if provider else ""
        sector = _BY_PROVIDER_NAME.get(name, "unclassified")

    return Classification(
        symbol=symbol,
        sector=sector,
        sector_label=SECTOR_LABELS[sector],
        user_sector=user_sector,
        niche=correction.niche if correction else None,
        provider_sector=provider.display if provider else None,
        provider_industry=industry.display if industry else None,
        corrected=correction is not None,
    )
