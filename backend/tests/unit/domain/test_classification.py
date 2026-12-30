"""The sector a stock is shown under, and what a correction may hold (T-63)."""

from datetime import date

import pytest

from app.domain.classification import (
    NICHE_MAX_CHARS,
    SECTOR_LABELS,
    Correction,
    classify,
    niche_error,
)

DAY = date(2026, 12, 28)

PROVIDER_NAMES = [
    ("Technology", "technology", "טכנולוגיה"),
    ("Healthcare", "healthcare", "בריאות"),
    ("Financial Services", "financial_services", "שירותים פיננסיים"),
    ("Consumer Cyclical", "consumer_cyclical", "צריכה מחזורית"),
    ("Consumer Defensive", "consumer_defensive", "צריכה בסיסית"),
    ("Communication Services", "communication_services", "תקשורת"),
    ("Industrials", "industrials", "תעשייה"),
    ("Energy", "energy", "אנרגיה"),
    ("Utilities", "utilities", "חשמל, גז ומים"),
    ("Real Estate", "real_estate", 'נדל"ן'),
    ("Basic Materials", "basic_materials", "חומרי גלם"),
]


def rows(sector: object = "Technology", industry: object = "Consumer Electronics", quote="EQUITY"):
    return {
        "broad_analysis": (DAY, {"sector": sector, "industry": industry}),
        "market_scanner": (DAY, {"evidence": {"quote_type": quote}}),
    }


@pytest.mark.unit
@pytest.mark.parametrize(("name", "key", "label"), PROVIDER_NAMES)
def test_the_eleven_names_without_regard_to_case(name, key, label) -> None:
    for written in (name, name.upper(), name.lower()):
        found = classify("AAPL", rows(written), None)
        assert (found.sector, found.sector_label) == (key, label)
        assert found.provider_sector == written


@pytest.mark.unit
def test_the_keys_and_their_order() -> None:
    assert list(SECTOR_LABELS) == [key for _, key, _ in PROVIDER_NAMES] + ["fund", "unclassified"]
    assert (SECTOR_LABELS["fund"], SECTOR_LABELS["unclassified"]) == ("קרנות", "ללא סיווג")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("written", "shown"),
    [
        ("Unknown", None),  # what broad_analysis stores when the provider says nothing
        ("", None),
        (None, None),
        (7, None),
        ("Conglomerates", "Conglomerates"),
        ("Information Technology", "Information Technology"),
        ("<b>Tech</b>\u202e", "[b]Tech[/b]"),
    ],
)
def test_other_names_are_unclassified_and_stay_visible(written, shown) -> None:
    found = classify("AAPL", rows(written, industry=written), None)

    assert found.sector == "unclassified"
    assert (found.provider_sector, found.provider_industry) == (shown, shown)
    assert not found.corrected


@pytest.mark.unit
def test_the_users_sector_beats_the_providers_which_stays_beside_it() -> None:
    found = classify("AAPL", rows(), Correction("communication_services", "Phones"))

    assert (found.sector, found.sector_label) == ("communication_services", "תקשורת")
    assert (found.user_sector, found.niche, found.corrected) == (
        "communication_services",
        "Phones",
        True,
    )
    assert (found.provider_sector, found.provider_industry) == (
        "Technology",
        "Consumer Electronics",
    )


@pytest.mark.unit
def test_a_niche_alone_leaves_the_providers_sector() -> None:
    found = classify("AAPL", rows(), Correction(None, "Phones"))
    assert (found.sector, found.user_sector, found.corrected) == ("technology", None, True)


@pytest.mark.unit
@pytest.mark.parametrize("quote", ["ETF", "MUTUALFUND", "etf"])
def test_a_fund_comes_first(quote) -> None:
    found = classify("SPY", rows(quote=quote), Correction("energy", "Index"))
    assert (found.sector, found.sector_label, found.niche) == ("fund", "קרנות", "Index")


@pytest.mark.unit
@pytest.mark.parametrize(
    "stored",
    [
        {},
        {"broad_analysis": (DAY, ["x"]), "market_scanner": (DAY, "x")},
        {"market_scanner": (DAY, {"evidence": ["x"]})},
    ],
)
def test_nothing_or_junk_stored_is_unclassified(stored) -> None:
    found = classify("AAPL", stored, None)
    assert (found.sector, found.provider_sector) == ("unclassified", None)
    assert classify("AAPL", stored, Correction("energy", None)).sector == "energy"


@pytest.mark.unit
def test_a_stored_sector_that_is_no_key_is_ignored() -> None:
    found = classify("AAPL", rows(), Correction("fund", None))
    assert (found.sector, found.user_sector) == ("technology", None)


@pytest.mark.unit
@pytest.mark.parametrize(
    "niche",
    ["x" * 40, "ענן ותוכנה", "<b>x</b>", "A & B, C/D", "שבב 🔬"],
)
def test_a_niche_that_is_fine(niche) -> None:
    assert niche_error(niche) is None


@pytest.mark.unit
@pytest.mark.parametrize(
    "char",
    ["\n", "\r", "\t", "\x00", "\x7f", "\x85", "\u2028", "\u2029", "\u200e", "\u200f", "\u202e"]
    + ["\u2066", "\u061c", "\u200b", "\ufeff", "\ud800", "\ue000"],
)
def test_control_direction_and_break_characters_are_refused(char) -> None:
    for niche in (f"a{char}b", f"ab{char}", f"{char}ab"):  # also where trimming would drop it
        assert niche_error(niche) == "A niche is one line, without control or direction characters"


@pytest.mark.unit
def test_a_niche_over_the_limit() -> None:
    assert NICHE_MAX_CHARS == 40
    assert niche_error("x" * 41) == "A niche is at most 40 characters"
