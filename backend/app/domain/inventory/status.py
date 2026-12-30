"""
One status per inventory block for one stock, from its stored results. Pure, and read
defensively: a stored value of the wrong type or an impossible size gives a status.
"""

from collections.abc import Callable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, get_args

from app.domain.explanations.page import explain_symbol
from app.domain.explanations.questions import UNFIT_MARGIN_ABOVE, Results, StoredResult
from app.domain.explanations.sentence import Sentence, number
from app.domain.explanations.stock import next_report
from app.domain.inventory.catalog import AGENT_INPUTS, BLOCKS, Block, Field
from app.domain.inventory.layout import DEFAULT_LAYOUT, Drawing, drawing
from app.domain.signals import SignalLabel

Status = Literal["shown", "stored_not_shown", "fetched_not_stored", "missing"]
Reason = Literal[
    "provider_returned_nothing",
    "not_in_plan",
    "not_relevant",
    "not_run",
    "not_run_since_added",
    "unknown",
]
REASON_TEXTS: Mapping[Reason, str] = {
    "provider_returned_nothing": "ספק הנתונים לא החזיר אותו",
    "not_in_plan": "תוכנית הנתונים הנוכחית לא כוללת אותו",
    "not_relevant": "לא רלוונטי לסוג ההשקעה הזה",
    "not_run": "הסוכן עוד לא שמר תוצאה למניה הזאת",
    "not_run_since_added": "הסוכן עוד לא רץ מאז שהתחלנו לשמור את הנתון",
    "unknown": "חסר, הסיבה לא ידועה",
}
# What a fund's page keeps under "who said it": the agents of its one question
_FUND_DISCLOSURE = frozenset({"sentiment", "technicals", "market_scanner"})
_NO_WORDS = frozenset({"", "unknown", "n/a", "insufficient data"})


@dataclass(frozen=True)
class BlockStatus:
    id: str
    title: str
    question: str
    agent: str
    figures: list[str]
    status: Status
    reason: Reason | None
    reason_text: str | None
    data_date: date | None  # of the run that produced it; None: there is no data
    drawing: Drawing  # how the regular page draws it (layout.py)
    sentences: list[str]  # the /explanations sentences that are this block


@dataclass(frozen=True)
class Inventory:
    symbol: str
    run_date: date
    blocks: list[BlockStatus]


def stock_inventory(
    symbol: str,
    results: Results,
    page_results: Results,
    today: date,
    *,
    company_only: AbstractSet[str],
    free_plan: bool,
    layout: Sequence[str] = DEFAULT_LAYOUT,
) -> Inventory:
    """
    `results`: each agent's latest stored result (what /explanations reads).
    `page_results`: the latest per agent among the rows the page itself loads, and for
    outcome_review the newest of them with a lesson, as the page picks it.
    `layout`: the block ids on the regular page (layout.py).
    """
    explanations = explain_symbol(symbol, results, today)
    fund = explanations.call.id == "call.fund"
    said = {s.id: s for question in explanations.questions for s in question.sentences}
    said[explanations.call.id] = explanations.call
    blocks = []
    for block in BLOCKS:
        stored = results.get(block.agent)
        if block.element == "lesson":
            stored = page_results.get(block.agent, stored)
        reason: Reason | None = None
        if fund and block.agent in company_only:
            status: Status = "missing"
            reason = "not_relevant"
        elif stored is None:
            status, reason = "missing", "not_run"
        elif block.not_stored_input is not None:
            status, reason = _not_stored(block.not_stored_input, stored.result)
        elif _nothing_arrived(block.agent, stored.result, results):
            status, reason = "missing", _why_nothing(block, stored.result, free_plan)
        elif not (_present(block, symbol, stored.result) or _stated(block, said)):
            status, reason = "missing", _why_missing(block, stored.result, free_plan)
        elif _shown(block, said, page_results, fund, layout):
            status = "shown"
        else:
            status = "stored_not_shown"
        data_date = stored.data_date if stored and status != "missing" else None
        if data_date and block.id == "earnings.next_report":  # dated like its two sentences
            data_date = next_report(stored, today).read_on
        blocks.append(
            BlockStatus(
                id=block.id,
                title=block.title,
                question=block.question,
                agent=block.agent,
                figures=[f.path for f in block.fields],
                status=status,
                reason=reason,
                reason_text=REASON_TEXTS[reason] if reason else None,
                data_date=data_date,
                drawing=drawing(block),
                sentences=list(block.sentences),
            )
        )
    return Inventory(symbol, explanations.run_date, blocks)


def _not_stored(name: str, result: Mapping[str, Any]) -> tuple[Status, Reason | None]:
    gaps = result.get("data_gaps")
    if not isinstance(gaps, list):  # whether it arrived wasn't recorded
        return "missing", "unknown"
    if name in gaps:
        return "missing", "provider_returned_nothing"
    return "fetched_not_stored", None


def _no_input(agent: str, result: Mapping[str, Any]) -> bool:
    """The run recorded every one of the agent's inputs as empty."""
    gaps = result.get("data_gaps")
    inputs = AGENT_INPUTS.get(agent)
    return inputs is not None and isinstance(gaps, list) and inputs <= _names(gaps)


def _nothing_arrived(agent: str, result: Mapping[str, Any], results: Results) -> bool:
    """
    Whether anything the agent says rests on data. The recommendation reads the analysts,
    not a provider: nothing arrived when none of those it weighed had any.
    """
    if agent != "recommendation":
        return _no_input(agent, result)
    breakdown = result.get("agent_breakdown")
    weighed = [
        row
        for row in (breakdown if isinstance(breakdown, list) else [])
        if isinstance(row, Mapping)
        and (number(row.get("weight")) or 0) > 0
        and row.get("signal") != "missing"
    ]
    return bool(weighed) and all(_analyst_empty(row, results) for row in weighed)


def _analyst_empty(row: Mapping[str, Any], results: Results) -> bool:
    name = row.get("agent")
    stored = results.get(name) if isinstance(name, str) else None
    if stored is None:
        return number(row.get("confidence")) == 0
    return _no_input(str(name), stored.result)


def _why_nothing(block: Block, result: Mapping[str, Any], free_plan: bool) -> Reason:
    if _why_missing(block, result, free_plan) == "not_run_since_added":
        return "not_run_since_added"
    if free_plan and block.plan_input is not None:
        return "not_in_plan"
    return "provider_returned_nothing"


def _stated(block: Block, said: Mapping[str, Sentence]) -> bool:
    return block.said_suffices and any(said[i].figures for i in block.sentences if i in said)


@dataclass
class _Found:
    values: list[Any]
    absent: bool = False  # the stored result has no such field at all
    malformed: bool = False  # something else stands where an object or rows belong


def _find(result: Mapping[str, Any], path: str) -> _Found:
    """The values at a dot path; rows on the way give one value each."""
    found = _Found([])
    parts = path.split(".")

    def walk(node: object, depth: int, in_rows: bool = False) -> None:
        if depth == len(parts):
            found.values.append(node)
        elif isinstance(node, list) and not in_rows:  # one list per step: no result nests two
            for row in node:
                walk(row, depth, in_rows=True)
        elif isinstance(node, Mapping):
            if parts[depth] in node:
                walk(node[parts[depth]], depth + 1)
            else:
                found.absent = True
        elif node is None:  # "evidence": null is a result stored before evidence
            found.absent = True
        else:
            found.malformed = True

    walk(result, 0)
    return found


def _word(value: object) -> bool:
    return isinstance(value, str) and value.strip().lower() not in _NO_WORDS


def _usable(value: object, field: Field) -> bool:
    if field.kind == "number":
        figure = number(value)
        return figure is not None and not (field.zero_unknown and figure == 0)
    if field.kind == "text":
        return _word(value)
    if field.kind == "flag":
        return isinstance(value, bool)
    if field.kind == "words":
        return isinstance(value, list) and any(_word(v) for v in value)
    figures = value.values() if isinstance(value, Mapping) else ()
    return any(_usable(v, Field(field.path, zero_unknown=field.zero_unknown)) for v in figures)


def _key_fields(block: Block) -> list[Field]:
    return [f for f in block.fields if not f.context]


def _is_result(result: Mapping[str, Any]) -> bool:
    return result.get("signal") in get_args(SignalLabel)


def _present(block: Block, symbol: str, result: Mapping[str, Any]) -> bool:
    if block.known is not None and not block.known(result):
        return False
    if block.element == "header_name":  # without a name the agent stores the symbol
        name = result.get("company_name")
        return _word(name) and str(name).strip().upper() != symbol.upper()
    if block.element == "disclosure":
        confidence = number(result.get("confidence"))
        return _is_result(result) and confidence is not None and _word(result.get("reasoning"))
    for field in _key_fields(block):
        found = _find(result, field.path)
        if any(_usable(value, field) for value in found.values):
            return True
        # "none found" is stored as an empty list, when the input behind it did arrive
        root = field.path.rpartition(".")[0] or field.path
        if block.empty_is_finding and _find(result, root).values == [[]]:
            gaps = result.get("data_gaps")
            if not (isinstance(gaps, list) and set(block.inputs) & _names(gaps)):
                return True
    return False


def _names(gaps: list[Any]) -> set[str]:
    return {g for g in gaps if isinstance(g, str)}


def _why_missing(block: Block, result: Mapping[str, Any], free_plan: bool) -> Reason:
    """Only what the stored result says; anything else is "unknown"."""
    found = [_find(result, f.path) for f in _key_fields(block)]
    if any(f.malformed for f in found):
        return "unknown"
    if found and all(f.absent and not f.values for f in found):
        return "not_run_since_added" if _is_result(result) else "unknown"
    gaps = result.get("data_gaps")
    empty = _names(gaps) if isinstance(gaps, list) else set()
    if free_plan and block.plan_input in empty:
        return "not_in_plan"
    if empty & set(block.inputs):
        return "provider_returned_nothing"
    values = [value for f in found for value in f.values]
    if block.passthrough and values and all(v is None or _said_unknown(v) for v in values):
        return "provider_returned_nothing"
    return "unknown"


def _said_unknown(value: object) -> bool:
    """The agents' own word for a provider that was silent."""
    return isinstance(value, str) and value.strip().lower() == "unknown"


def _shown(
    block: Block,
    said: Mapping[str, Sentence],
    page_results: Results,
    fund: bool,
    layout: Sequence[str],
) -> bool:
    # The unfit figures belong to the price question's notice: drawn whatever the layout says
    if block.unfit_raw and not fund and _in_raw_figures(block, page_results.get(block.agent)):
        return True
    # For the model's own call, the fixed call panel draws the recommendation's reasoning
    if block.id == "recommendation.view" and "call.model" in said:
        return True
    kind = drawing(block)
    if kind != "fixed" and block.id not in layout:
        return False
    if kind == "card":  # it draws the agent's row from the page's window
        return block.agent in page_results
    for sentence_id in block.sentences:
        sentence = said.get(sentence_id)
        # "אין נתון" shows nothing; "too few reports" still shows how many there are
        if sentence and (sentence.tone != "no_data" or sentence.figures):
            return True
    if block.element is None:
        return False
    stored = page_results.get(block.agent)
    if stored is None:
        return False
    result = stored.result
    if block.element == "header_name":
        return _word(result.get("company_name"))
    if block.element == "header_price":
        metrics = result.get("metrics")
        return isinstance(metrics, Mapping) and number(metrics.get("price")) is not None
    if block.element == "disclosure":
        return not fund or block.agent in _FUND_DISCLOSURE
    if fund:  # the other elements belong to questions a fund's page leaves out
        return False
    if block.element == "description":
        evidence = result.get("evidence")
        return isinstance(evidence, Mapping) and _word(evidence.get("description"))
    if block.element == "lesson":
        lessons = result.get("lessons")
        return isinstance(lessons, list) and len(lessons) > 0
    return True  # "call": the panel shows what the stored recommendation holds


def _is_number(value: object) -> bool:
    return number(value) is not None


def _is_words(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _or_null(check: Callable[[object], bool]) -> Callable[[object], bool]:
    return lambda value: value is None or check(value)


def _of(kind: type) -> Callable[[object], bool]:
    return lambda value: isinstance(value, kind)


# Field by field as zod has it: (must be there, what it accepts)
_PAGE_VALUATION: Mapping[str, tuple[bool, Callable[[object], bool]]] = {
    "signal": (True, _of(str)),
    "confidence": (True, _is_number),
    "reasoning": (True, _of(str)),
    "summary": (False, _of(str)),
    "data_gaps": (False, _is_words),
    "contract_violations": (False, _is_words),
    "needs_review": (False, _is_words),
    "reused_from": (False, _or_null(_of(str))),
    "dcf": (True, lambda v: isinstance(v, Mapping) and all(map(_is_number, v.values()))),
    "owner_earnings_value": (False, _or_null(_is_number)),
    "earnings_power_value": (False, _or_null(_is_number)),
    "ev_ebitda_value": (True, _or_null(_is_number)),
    "avg_intrinsic_value": (True, _is_number),
    "margin_of_safety": (True, _or_null(_is_number)),
    "market_cap": (True, _is_number),
    "growth_rate": (False, _is_number),
    "discount_rate": (False, _is_number),
    "implied_growth": (False, _or_null(_is_number)),
    "cash_flow_dcf_fits": (False, _of(bool)),
}


def _page_reads_valuation(result: Mapping[str, Any]) -> bool:
    return all(
        accepts(result[name]) if name in result else not required
        for name, (required, accepts) in _PAGE_VALUATION.items()
    )


def _in_raw_figures(block: Block, stored: StoredResult | None) -> bool:
    """
    The price question's closed disclosure (frontend UnfitFigures): drawn when the stored
    valuation reads as a result and its model doesn't fit. A closed figure counts as shown.
    """
    if stored is None or not _page_reads_valuation(stored.result):
        return False
    result = stored.result
    dcf = result["dcf"]
    value = number(result["avg_intrinsic_value"])
    margin = number(result["margin_of_safety"])
    cap = number(result["market_cap"])
    if value is None or value <= 0 or margin is None or margin <= UNFIT_MARGIN_ABOVE or cap is None:
        return False
    if block.id == "valuation.margin_of_safety":  # "אין נתון" without a market cap
        return cap > 0
    if block.id == "valuation.implied_growth":  # only beside the company's own growth
        return (
            number(result.get("implied_growth")) is not None
            and number(result.get("growth_rate")) is not None
        )
    if block.id == "valuation.scenarios":
        return any(number(dcf.get(k)) and dcf[k] > 0 for k in ("bear", "base", "bull"))
    return True
