"""
One status per inventory block for one stock, from its stored results. Pure, and read
defensively: a stored value of the wrong type or an impossible size gives a status.
"""

from collections.abc import Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, get_args

from app.domain.explanations.page import explain_symbol
from app.domain.explanations.questions import UNFIT_MARGIN_ABOVE, Results, StoredResult
from app.domain.explanations.sentence import Sentence, number
from app.domain.inventory.catalog import BLOCKS, Block, Field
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
    "not_relevant": "לא רלוונטי לנייר הזה",
    "not_run": "הסוכן עוד לא שמר תוצאה למניה הזאת",
    "not_run_since_added": "הסוכן עוד לא רץ מאז שהשדה נוסף",
    "unknown": "חסר, הסיבה לא ידועה",
}
# What a fund's page keeps under "who said it": the agents of its one question
_FUND_DISCLOSURE = frozenset({"sentiment", "technicals", "market_scanner"})
_NO_WORDS = frozenset({"", "unknown", "n/a"})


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
) -> Inventory:
    """
    `results`: each agent's latest stored result (what /explanations reads).
    `page_results`: the latest per agent among the rows the page itself loads, and for
    outcome_review the newest of them with a lesson, as the page picks it.
    """
    explanations = explain_symbol(symbol, results, today)
    fund = explanations.call.id == "call.fund"
    said = {s.id: s for question in explanations.questions for s in question.sentences}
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
        elif not _present(block, symbol, stored.result):
            status, reason = "missing", _why_missing(block, stored.result, free_plan)
        elif _shown(block, said, page_results, fund):
            status = "shown"
        else:
            status = "stored_not_shown"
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
                data_date=stored.data_date if stored and status != "missing" else None,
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


@dataclass
class _Found:
    values: list[Any]
    absent: bool = False  # the stored result has no such field at all
    malformed: bool = False  # something else stands where an object or rows belong


def _find(result: Mapping[str, Any], path: str) -> _Found:
    """The values at a dot path; rows on the way give one value each."""
    found = _Found([])
    parts = path.split(".")

    def walk(node: object, depth: int) -> None:
        if depth == len(parts):
            found.values.append(node)
        elif isinstance(node, list):
            for row in node:
                walk(row, depth)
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


def _shown(block: Block, said: Mapping[str, Sentence], page_results: Results, fund: bool) -> bool:
    for sentence_id in block.sentences:
        sentence = said.get(sentence_id)
        # "אין נתון" shows nothing; "too few reports" still shows how many there are
        if sentence and (sentence.tone != "no_data" or sentence.figures):
            return True
    if block.unfit_raw and not fund and _in_raw_figures(block, page_results.get(block.agent)):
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


def _in_raw_figures(block: Block, stored: StoredResult | None) -> bool:
    """
    The price question's closed disclosure (frontend UnfitFigures): drawn when the stored
    valuation reads as a result and its model doesn't fit. A closed figure counts as shown.
    """
    if stored is None:
        return False
    result = stored.result
    dcf = result.get("dcf")
    value = number(result.get("avg_intrinsic_value"))
    margin = number(result.get("margin_of_safety"))
    cap = number(result.get("market_cap"))
    ev_ebitda = result.get("ev_ebitda_value")
    drawn = (
        _is_result(result)
        and number(result.get("confidence")) is not None
        and isinstance(result.get("reasoning"), str)
        and isinstance(dcf, Mapping)
        and all(number(v) is not None for v in dcf.values())
        and "ev_ebitda_value" in result
        and (ev_ebitda is None or number(ev_ebitda) is not None)
        and value is not None
        and value > 0
        and margin is not None
        and margin > UNFIT_MARGIN_ABOVE
        and cap is not None
    )
    if not drawn:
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
