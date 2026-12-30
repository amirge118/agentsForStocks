"""The data inventory (T-40): every result field is accounted for, one status per block."""

import re
from dataclasses import fields, is_dataclass
from datetime import date
from typing import Any, get_args, get_type_hints

import pytest
from pydantic import BaseModel

from app.agents.catalog import load_agents
from app.agents.market_scanner import MarketScannerAgent
from app.domain.explanations.page import explain_symbol
from app.domain.explanations.questions import QUESTION_IDS
from app.domain.inventory.catalog import AGENT_INPUTS, BLOCKS, EXCLUDED
from app.domain.inventory.status import REASON_TEXTS, BlockStatus, Reason, stock_inventory
from tests.factories import FakeLLM, make_context
from tests.unit.domain.explanation_cases import RUN, TODAY, apple, bank
from tests.unit.domain.inventory_cases import full_results, stored

pytestmark = pytest.mark.unit

REGISTRY = load_agents()
COMPANY_ONLY = REGISTRY.company_only()


def inventory(results: dict[str, dict[str, Any]], **kwargs: Any) -> dict[str, BlockStatus]:
    rows = stored(results)
    found = stock_inventory(
        "AAPL",
        rows,
        kwargs.pop("page", rows),
        TODAY,
        company_only=COMPANY_ONLY,
        free_plan=kwargs.pop("free_plan", True),
    )
    return {block.id: block for block in found.blocks}


def status(block: BlockStatus) -> tuple[str, str | None]:
    return block.status, block.reason


# The coverage test


def _nested(annotation: object) -> type[BaseModel] | None:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation
    return next((found for a in get_args(annotation) if (found := _nested(a))), None)


def leaves(model: type[BaseModel], prefix: str = "") -> list[str]:
    paths = []
    for name, field in model.model_fields.items():
        nested = _nested(field.annotation)
        paths += leaves(nested, f"{prefix}{name}.") if nested else [prefix + name]
    return paths


def _within(path: str, root: str) -> bool:
    return path == root or path.startswith(f"{root}.")


def unaccounted(agent: str, model: type[BaseModel]) -> list[str]:
    named = [f.path for b in BLOCKS if b.agent == agent for f in b.fields]
    excluded = [path for who, path in EXCLUDED if who in ("*", agent)]
    return [
        leaf
        for leaf in leaves(model)
        if not any(_within(path, leaf) for path in named)  # "metrics.price" covers "metrics"
        and not any(_within(leaf, path) for path in excluded)
    ]


@pytest.mark.parametrize("agent", REGISTRY.names())
def test_every_result_field_is_in_a_block_or_excluded_with_a_reason(agent: str) -> None:
    model = REGISTRY.get(agent).agent_cls.result_model
    assert unaccounted(agent, model) == [], (
        f"{agent}: name each field in a block (app/domain/inventory/catalog.py) "
        "or list it in EXCLUDED with a reason"
    )


def test_a_new_field_at_any_depth_is_reported() -> None:
    moat = REGISTRY.get("moat").agent_cls.result_model
    evidence = _nested(moat.model_fields["evidence"].annotation)
    assert evidence is not None

    class NewEvidence(evidence):  # type: ignore[valid-type, misc]
        patents: int = 0

    class NewResult(moat):  # type: ignore[valid-type, misc]
        pricing_power: float = 0.0
        evidence: NewEvidence | None = None

    assert set(unaccounted("moat", NewResult)) == {"pricing_power", "evidence.patents"}


@pytest.mark.parametrize("agent", REGISTRY.names())
def test_blocks_and_exclusions_name_only_real_fields(agent: str) -> None:
    real = leaves(REGISTRY.get(agent).agent_cls.result_model)
    named = [f.path for b in BLOCKS if b.agent == agent for f in b.fields]
    named += [path for who, path in EXCLUDED if who in ("*", agent)]
    assert [p for p in named if not any(_within(p, r) or _within(r, p) for r in real)] == []


async def test_every_scan_metric_is_named() -> None:
    """`metrics` is a free dict in the schema: its keys are only known from a run."""
    agent = MarketScannerAgent(make_context(llm=FakeLLM()))
    result = await agent.analyze("AAPL", await agent.fetch("AAPL", RUN), [])
    named = {f.path for b in BLOCKS if b.agent == "market_scanner" for f in b.fields}
    assert {f"metrics.{key}" for key in result.metrics} <= named


def test_the_full_fixtures_have_the_stored_shape() -> None:
    results = full_results()
    assert set(results) == set(REGISTRY.names())
    for name, result in results.items():
        model = REGISTRY.get(name).agent_cls.result_model
        assert model.model_validate(result).model_dump(mode="json").keys() == result.keys()


def test_exclusions_say_why() -> None:
    assert all(reason.strip() for reason in EXCLUDED.values())


def test_ids_titles_questions_and_agents() -> None:
    ids = [b.id for b in BLOCKS]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"[a-z]+(_[a-z]+)*\.[a-z0-9]+(_[a-z0-9]+)*", i) for i in ids)
    assert {b.agent for b in BLOCKS} == set(REGISTRY.names())
    assert {b.question for b in BLOCKS} == set(QUESTION_IDS)
    for words in [b.title for b in BLOCKS] + list(REASON_TEXTS.values()):
        assert "א" <= words[0] <= "ת", words
        assert not set(words) & {"\u200e", "\u200f", "\u202a", "\u202b", "\u202c"}
    assert set(REASON_TEXTS) == set(get_args(Reason))


@pytest.mark.parametrize("results", [apple, bank])
def test_every_sentence_the_page_says_belongs_to_a_block(results) -> None:
    """A new sentence with a finding needs a block, or the inventory calls it hidden."""
    claimed = {s for b in BLOCKS for s in b.sentences}
    explanations = explain_symbol("AAPL", results(), TODAY)
    said = {
        s.id
        for q in explanations.questions
        for s in q.sentences
        if s.tone != "no_data" or s.figures
    }
    # "What would change our mind" is otherwise worked out from the call, not a stored figure
    assert {i for i in said - claimed if not i.startswith("change_mind.")} == set()


def test_full_results_leave_nothing_missing() -> None:
    blocks = inventory(full_results())
    assert [i for i, b in blocks.items() if b.status == "missing"] == []
    not_stored = {i for i, b in blocks.items() if b.status == "fetched_not_stored"}
    assert not_stored == {
        "broad_analysis.business_section",
        "growth.report_text",
        "risk.risk_factors",
    }
    for block_id, expected in {
        "broad_analysis.name": "shown",
        "broad_analysis.profile": "shown",
        "broad_analysis.description": "shown",
        "broad_analysis.company_facts": "stored_not_shown",
        "moat.gross_margin": "shown",
        "moat.keywords": "stored_not_shown",
        "financial_history.net_income_growth": "stored_not_shown",
        "earnings.beats": "shown",
        "earnings.reaction": "stored_not_shown",  # avg_1d_return
        "earnings.next_report": "shown",
        "valuation.margin_of_safety": "shown",
        "valuation.implied_growth": "shown",
        "valuation.methods": "stored_not_shown",  # ev_ebitda_value, earnings_power_value
        "valuation.scenarios": "stored_not_shown",
        "valuation.assumptions": "stored_not_shown",  # discount_rate, growth_source
        "valuation.model_fit": "stored_not_shown",
        "risk.keywords": "stored_not_shown",
        "market_scanner.price": "shown",
        "institutional.direction": "shown",
        "recommendation.call": "shown",
        "recommendation.breakdown": "stored_not_shown",
        "outcome_review.lessons": "shown",
        "technicals.view": "shown",
    }.items():
        assert blocks[block_id].status == expected, block_id
    assert all(b.reason is None and b.data_date == RUN for b in blocks.values())


def test_the_fields_the_card_names_are_all_in_blocks() -> None:
    named = {f.path for b in BLOCKS for f in b.fields}
    assert named >= {
        "company_name",
        "risk_keywords",
        "avg_1d_return",
        "earnings_power_value",
        "ev_ebitda_value",
        "discount_rate",
        "growth_source",
        "cash_flow_dcf_fits",
        "direction",
    }


def test_a_reused_result_keeps_the_date_of_the_original_run() -> None:
    results = full_results()
    results["moat"]["reused_from"] = "2026-10-30"
    assert inventory(results)["moat.gross_margin"].data_date == date(2026, 10, 30)
    results["moat"]["reused_from"] = "soon"
    assert inventory(results)["moat.gross_margin"].data_date == RUN


# Missing, and why


def test_the_next_report_block_is_dated_by_the_day_the_date_was_read() -> None:
    results = full_results()
    results["earnings"]["reused_from"] = "2026-10-30"
    assert inventory(results)["earnings.next_report"].data_date == date(2026, 10, 30)
    results["earnings"]["next_earnings_read_on"] = "2026-12-20"
    blocks = inventory(results)
    assert blocks["earnings.next_report"].data_date == date(2026, 12, 20)
    assert blocks["earnings.beats"].data_date == date(2026, 10, 30)  # only the report's date


def test_an_agent_that_never_ran() -> None:
    results = full_results()
    del results["moat"]
    block = inventory(results)["moat.gross_margin"]
    assert status(block) == ("missing", "not_run")
    assert block.data_date is None and block.reason_text == REASON_TEXTS["not_run"]


@pytest.mark.parametrize("evidence", ["absent", None])
def test_a_result_from_before_a_field_was_added(evidence: str | None) -> None:
    results = full_results()
    if evidence == "absent":
        del results["risk"]["evidence"]
        del results["valuation"]["implied_growth"]
    else:
        results["risk"]["evidence"] = None
        del results["valuation"]["implied_growth"]
    blocks = inventory(results)
    assert status(blocks["risk.short_ratio"]) == ("missing", "not_run_since_added")
    assert status(blocks["valuation.implied_growth"]) == ("missing", "not_run_since_added")
    assert blocks["risk.debt"].status == "shown"


def test_the_provider_returned_nothing() -> None:
    results = full_results()
    results["sentiment"]["evidence"]["headlines"] = []
    results["sentiment"]["data_gaps"] = ["headlines"]
    results["sentiment"]["news"]["detail"] = "No news available"
    results["risk"]["beta"] = None  # the provider's own figure, stored as null
    results["earnings"]["next_earnings"] = "Unknown"
    results["broad_analysis"]["data_gaps"] = ["business_text"]
    blocks = inventory(results)
    for block_id in (
        "sentiment.headlines",
        "sentiment.news",
        "risk.beta",
        "earnings.next_report",
        "broad_analysis.business_section",
    ):
        assert status(blocks[block_id]) == ("missing", "provider_returned_nothing"), block_id


def test_the_plan_does_not_include_it() -> None:
    results = full_results()
    results["institutional"]["evidence"]["ownership_trend"] = []
    results["institutional"]["data_gaps"] = ["ownership_trend"]
    free = inventory(results)["institutional.ownership_trend"]
    paid = inventory(results, free_plan=False)["institutional.ownership_trend"]
    assert status(free) == ("missing", "not_in_plan")
    assert status(paid) == ("missing", "provider_returned_nothing")


@pytest.mark.parametrize(
    "agent, changes, block_id",
    [
        # computed, and no input is recorded as empty
        ("financial_history", {"fcf_cagr": None}, "financial_history.fcf_growth"),
        # 0 stands for unknown, and why isn't stored
        ("risk", {"current_ratio": 0.0}, "risk.current_ratio"),
        ("moat", {"avg_gross_margin": 0.0}, "moat.gross_margin"),
        # wrong types and absurd sizes
        ("valuation", {"margin_of_safety": "cheap"}, "valuation.margin_of_safety"),
        ("risk", {"beta": 10**400}, "risk.beta"),
        ("sentiment", {"evidence": "text"}, "sentiment.headlines"),
        ("broad_analysis", {"company_name": "AAPL"}, "broad_analysis.name"),
    ],
)
def test_missing_reason_unknown(agent: str, changes: dict, block_id: str) -> None:
    results = full_results()
    results[agent].update(changes)
    block = inventory(results)[block_id]
    assert status(block) == ("missing", "unknown")
    assert block.data_date is None


def test_a_malformed_container_is_not_blamed_on_the_provider() -> None:
    results = full_results()
    results["sentiment"]["evidence"] = "text"
    results["sentiment"]["data_gaps"] = ["headlines"]
    assert status(inventory(results)["sentiment.headlines"]) == ("missing", "unknown")


def test_a_row_that_is_not_a_result_claims_nothing() -> None:
    blocks = inventory({"moat": {"anything": 1}})
    assert status(blocks["moat.gross_margin"]) == ("missing", "unknown")
    assert status(blocks["moat.view"]) == ("missing", "unknown")
    assert status(blocks["broad_analysis.business_section"]) == ("missing", "not_run")
    listed = inventory({"moat": ["not", "an", "object"]})  # type: ignore[dict-item]
    assert status(listed["moat.gross_margin"]) == ("missing", "unknown")


_JUNK: list[Any] = [None, "junk", "", -1, 0, 10**400, float("nan"), True, [], [None], {}, [[1]]]


@pytest.mark.parametrize("junk", _JUNK, ids=lambda j: repr(j)[:12])
def test_junk_in_any_field_never_raises(junk: Any) -> None:
    for name, result in full_results().items():
        for key in result:
            results = full_results()
            results[name][key] = junk
            inventory(results)
    everything = {name: dict.fromkeys(result, junk) for name, result in full_results().items()}
    blocks = inventory(everything)
    if junk in (-1, 0):  # real figures where a number belongs
        return
    numeric = {
        b.id
        for b in BLOCKS
        if (keys := [f for f in b.fields if not f.context])
        and all(f.kind == "number" for f in keys)
    }
    assert [i for i in numeric if blocks[i].status != "missing"] == []


# Funds


def fund_results() -> dict[str, dict[str, Any]]:
    full = full_results()
    results = {name: full[name] for name in ("market_scanner", "technicals", "sentiment")}
    results["market_scanner"]["evidence"]["quote_type"] = "ETF"
    return results


def test_a_fund() -> None:
    blocks = inventory(fund_results())
    for block in blocks.values():
        if block.agent in COMPANY_ONLY:
            assert status(block) == ("missing", "not_relevant"), block.id
    assert blocks["market_scanner.price"].status == "shown"
    assert blocks["technicals.trend"].status == "shown"
    assert blocks["sentiment.news"].status == "shown"
    assert blocks["sentiment.view"].status == "shown"
    assert blocks["sentiment.headlines"].status == "stored_not_shown"


# What the page shows


def test_a_margin_of_zero_without_a_market_cap_is_missing() -> None:
    """Old rows hold 0.0 where there was nothing to compare (agents/valuation.py)."""
    results = full_results()
    results["valuation"].update(margin_of_safety=0.0, market_cap=0)
    assert status(inventory(results)["valuation.margin_of_safety"]) == ("missing", "unknown")


def unfit_results() -> dict[str, dict[str, Any]]:
    results = full_results()
    results["valuation"]["margin_of_safety"] = 3.0
    return results


def missing_results() -> dict[str, dict[str, Any]]:
    """Some providers silent, one agent never ran, one valuation with nothing to value."""
    results = _no_value()
    del results["moat"]
    results["sentiment"]["evidence"] = {"headlines": [], "insider_trades": []}
    results["sentiment"]["insider"]["detail"] = "No insider trade data"
    results["sentiment"]["news"]["detail"] = "No news available"
    results["sentiment"]["data_gaps"] = ["insider_trades", "headlines"]
    results["risk"].update(beta=None, data_gaps=["risk_text"], risk_keywords=[])
    results["earnings"]["next_earnings"] = "Unknown"
    return results


def stale_results() -> dict[str, dict[str, Any]]:
    """Results copied from an earlier run, and one stored before evidence was collected."""
    results = full_results()
    for name in ("moat", "financial_history", "broad_analysis"):
        results[name]["reused_from"] = "2026-10-30"
    for name in ("risk", "valuation", "market_scanner"):
        del results[name]["evidence"]
    return results


def test_stale_results_are_dated_and_say_what_came_later() -> None:
    blocks = inventory(stale_results())
    assert blocks["moat.gross_margin"].data_date == date(2026, 10, 30)
    assert status(blocks["risk.short_ratio"]) == ("missing", "not_run_since_added")


def test_the_closed_raw_figures_of_an_unfit_model_count_as_shown() -> None:
    blocks = inventory(unfit_results())
    for name in ("margin_of_safety", "implied_growth", "intrinsic_value", "scenarios"):
        assert blocks[f"valuation.{name}"].status == "shown", name
    for name in ("methods", "assumptions", "model_fit", "rule"):
        assert blocks[f"valuation.{name}"].status == "stored_not_shown", name


@pytest.mark.parametrize(
    "changes, hidden",
    [
        ({"market_cap": 0}, "margin_of_safety"),  # drawn as "אין נתון"
        ({"growth_rate": None}, "implied_growth"),
        # the page's schema refuses the whole result, so it draws none of the raw figures
        ({"growth_rate": None}, "margin_of_safety"),
        ({"growth_rate": None}, "scenarios"),
        ({"discount_rate": None}, "intrinsic_value"),
        ({"cash_flow_dcf_fits": "yes"}, "scenarios"),
        ({"data_gaps": "none"}, "scenarios"),
        ({"dcf": {"bear": -1.0, "base": -2.0, "bull": -3.0}}, "scenarios"),
        ({"dcf": "none"}, "intrinsic_value"),  # the page can't read the result at all
        ({"avg_intrinsic_value": -5.0}, "margin_of_safety"),
    ],
)
def test_what_the_raw_figures_leave_out(changes: dict, hidden: str) -> None:
    results = unfit_results()
    results["valuation"].update(changes)
    assert inventory(results)[f"valuation.{hidden}"].status != "shown"


def test_a_weak_fit_is_shown() -> None:
    results = full_results()
    results["valuation"]["cash_flow_dcf_fits"] = False
    assert inventory(results)["valuation.model_fit"].status == "shown"


def test_none_found_is_stored_not_missing() -> None:
    results = full_results()
    results["risk"]["risk_keywords"] = []
    assert inventory(results)["risk.keywords"].status == "stored_not_shown"
    results["risk"]["data_gaps"] = ["risk_text"]
    assert status(inventory(results)["risk.keywords"]) == ("missing", "provider_returned_nothing")


def test_a_row_outside_the_page_window_is_not_shown() -> None:
    results = full_results()
    page = stored({name: r for name, r in results.items() if name != "market_scanner"})
    blocks = inventory(results, page=page)
    assert blocks["market_scanner.price"].status == "stored_not_shown"
    assert blocks["market_scanner.view"].status == "stored_not_shown"
    assert blocks["market_scanner.vs_sma20"].status == "shown"  # said by /explanations


# A default is not information


def _no_value() -> dict[str, dict[str, Any]]:
    """The valuation found nothing to value: what it stores besides that is its defaults."""
    results = full_results()
    results["valuation"].update(
        dcf={"bear": 0.0, "base": 0.0, "bull": 0.0},
        avg_intrinsic_value=0.0,
        margin_of_safety=None,
        ev_ebitda_value=None,
        earnings_power_value=None,
        implied_growth=None,
        growth_rate=0.04,
        growth_source="no revenue history: default",
        data_gaps=["fmp_cash_flow", "fmp_income"],
    )
    results["valuation"]["evidence"] = {
        "cash_flow": None,
        "cash_flow_source": "none",
        "rule_signal": "neutral",
        "rule_confidence": 0.0,
    }
    return results


@pytest.mark.parametrize("name", ["rule", "model_fit", "assumptions"])
def test_a_valuation_with_nothing_to_value_holds_only_defaults(name: str) -> None:
    block = inventory(_no_value())[f"valuation.{name}"]
    assert status(block) == ("missing", "provider_returned_nothing")


def test_a_model_that_does_not_fit_is_a_finding_even_without_a_value() -> None:
    results = _no_value()
    results["valuation"]["cash_flow_dcf_fits"] = False
    assert inventory(results)["valuation.model_fit"].status == "stored_not_shown"


def test_a_vote_between_factors_without_data_is_not_information() -> None:
    results = full_results()
    for factor in results["fundamentals"]["factors"]:
        factor.update(signal="neutral", score=5.0, detail="ROE=N/A (no data)")
    assert inventory(results)["fundamentals.vote"].status == "missing"


@pytest.mark.parametrize("name", ["margin_of_safety", "intrinsic_value", "scenarios", "methods"])
def test_an_empty_input_of_the_valuation_is_the_reason(name: str) -> None:
    block = inventory(_no_value())[f"valuation.{name}"]
    assert status(block) == ("missing", "provider_returned_nothing")


def test_a_market_cap_alone_is_not_an_intrinsic_value() -> None:
    results = full_results()
    results["valuation"]["avg_intrinsic_value"] = 0.0
    assert inventory(results)["valuation.intrinsic_value"].status == "missing"


def test_an_assumed_growth_rate_the_page_says_is_present() -> None:
    results = full_results()
    results["valuation"].update(implied_growth=None, growth_source="no revenue history: default")
    assert inventory(results)["valuation.implied_growth"].status == "shown"


@pytest.mark.parametrize(
    "gaps, expected",
    [
        ([], ("stored_not_shown", None)),  # a real 0: the balance sheet has no intangibles
        (["balance"], ("missing", "provider_returned_nothing")),
        (None, ("missing", "unknown")),  # not recorded: can't tell
    ],
)
def test_no_intangibles_against_no_balance_sheet(gaps: list[str] | None, expected: tuple) -> None:
    results = full_results()
    results["moat"]["intangibles_pct"] = 0.0
    if gaps is None:
        del results["moat"]["data_gaps"]
    else:
        results["moat"]["data_gaps"] = gaps
    assert status(inventory(results)["moat.intangibles"]) == expected


async def test_a_scan_the_model_did_not_judge_has_no_observations() -> None:
    agent = MarketScannerAgent(make_context(llm=FakeLLM(fail=True)))
    data = await agent.fetch("AAPL", RUN)
    data.info.pop("averageVolume", None)  # no volume spike for the fallback to report
    result = await agent.analyze("AAPL", data, [])
    assert result.risk_level == "medium" and result.observations == []
    blocks = inventory({"market_scanner": result.model_dump(mode="json")})
    assert blocks["market_scanner.observations"].status == "missing"
    assert blocks["market_scanner.price"].status != "missing"


def test_rows_nested_in_rows_are_malformed_not_a_crash() -> None:
    deep: Any = [1]
    for _ in range(5000):
        deep = [deep]
    results = full_results()
    results["financial_history"]["evidence"]["years"] = deep
    block = inventory(results)["financial_history.income_statement"]
    assert status(block) == ("missing", "unknown")


def test_the_reasons_read_as_the_user_speaks() -> None:
    assert REASON_TEXTS["not_run_since_added"] == "הסוכן עוד לא רץ מאז שהתחלנו לשמור את הנתון"
    assert REASON_TEXTS["not_relevant"] == "לא רלוונטי לסוג ההשקעה הזה"


@pytest.mark.parametrize("agent", sorted(AGENT_INPUTS))
def test_the_declared_inputs_are_the_agents_own(agent: str) -> None:
    hints = get_type_hints(REGISTRY.get(agent).agent_cls.fetch)
    data = hints["return"]
    expected = [f.name for f in fields(data)] if is_dataclass(data) else ["data"]
    assert AGENT_INPUTS[agent] == frozenset(expected)


def test_every_analyst_declares_its_inputs() -> None:
    assert set(AGENT_INPUTS) == set(REGISTRY.names()) - {"recommendation", "outcome_review"}


def test_why_nothing_arrived() -> None:
    results = full_results()
    results["institutional"]["data_gaps"] = sorted(AGENT_INPUTS["institutional"])
    results["risk"]["data_gaps"] = sorted(AGENT_INPUTS["risk"])
    del results["risk"]["evidence"]
    blocks = inventory(results)
    assert status(blocks["institutional.ownership_trend"]) == ("missing", "not_in_plan")
    assert status(blocks["institutional.view"]) == ("missing", "provider_returned_nothing")
    assert status(blocks["risk.short_ratio"]) == ("missing", "not_run_since_added")


@pytest.mark.parametrize("confidence, present", [(0.0, False), (40.0, True)])
def test_an_analyst_without_a_stored_result_counts_by_its_confidence(
    confidence: float, present: bool
) -> None:
    results = {"recommendation": full_results()["recommendation"]}
    for row in results["recommendation"]["agent_breakdown"]:
        row["confidence"] = confidence
    assert (inventory(results)["recommendation.call"].status != "missing") is present
