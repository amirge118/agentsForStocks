"""
Every block of information the system knows about, in one list (ADR-0001: ids are
`<agent>.<name>`, never reused; a rename adds an old → new entry here).

A field of an agent result is either named by a block or listed in `EXCLUDED` with a
reason; a test walks the result models and fails on any other field.

How a block is shown on the regular page is declared here and checked against the page:
`sentences` are ids from /explanations (status.py runs the same code the endpoint does),
`element` is a part of the page the frontend draws from the stored results (a test
renders the page and changes each block's figures: see test_inventory_page_contract.py).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any, Literal

from app.domain.explanations.sentence import number
from app.domain.explanations.stored_markers import (
    factor_has_data,
    insider_data_missing,
    news_missing_reason,
)

Kind = Literal["number", "text", "flag", "words", "map"]
# The parts of the page that read the stored results themselves, not a sentence
Element = Literal["header_name", "header_price", "description", "disclosure", "call", "lesson"]


@dataclass(frozen=True)
class Field:
    """One stored figure: a dot path in the result, through nested objects and rows."""

    path: str
    kind: Kind = "number"
    zero_unknown: bool = False  # this figure is stored as 0 when it isn't known
    context: bool = False  # a label or a flag: alone it is not the block's information


@dataclass(frozen=True)
class Block:
    id: str
    title: str
    question: str
    fields: tuple[Field, ...] = ()
    sentences: tuple[str, ...] = ()
    element: Element | None = None
    # Also in the closed disclosure of raw figures, when the valuation model doesn't fit
    unfit_raw: bool = False
    # The agent's inputs (data_gaps names) whose emptiness explains a missing figure
    inputs: tuple[str, ...] = ()
    # The figure is the provider's own: a stored null means the provider had none
    passthrough: bool = False
    # An empty list is an answer ("none found"), not a gap
    empty_is_finding: bool = False
    # Comes only from an endpoint the free data plan doesn't include
    plan_input: str | None = None
    # The agent reads this input and keeps none of it
    not_stored_input: str | None = None
    # False: what is stored is a placeholder, not a figure
    known: Callable[[Mapping[str, Any]], bool] | None = None
    # A sentence with a figure is the block, though no field of it is stored
    said_suffices: bool = False

    @property
    def agent(self) -> str:
        return self.id.partition(".")[0]


def num(path: str, *, zero_unknown: bool = False) -> Field:
    return Field(path, "number", zero_unknown=zero_unknown)


def text(path: str) -> Field:
    return Field(path, "text")


def label(path: str) -> Field:
    return Field(path, "text", context=True)


def flag(path: str, *, context: bool = False) -> Field:
    return Field(path, "flag", context=context)


def rows(prefix: str, *numbers: str) -> tuple[Field, ...]:
    return tuple(num(f"{prefix}.{name}") for name in numbers)


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _quarters_known(result: Mapping[str, Any]) -> bool:
    quarters = result.get("quarters_analyzed")
    return isinstance(quarters, int | float) and quarters > 0


def _strategies_known(result: Mapping[str, Any]) -> bool:
    return bool(result.get("strategies"))


def _factors_known(result: Mapping[str, Any]) -> bool:
    factors = result.get("factors")
    return isinstance(factors, list) and any(
        isinstance(f, Mapping) and factor_has_data(f) for f in factors
    )


def _insiders_known(result: Mapping[str, Any]) -> bool:
    return not insider_data_missing(str(_mapping(result.get("insider")).get("detail", "")))


def _news_known(result: Mapping[str, Any]) -> bool:
    return news_missing_reason(str(_mapping(result.get("news")).get("detail", ""))) is None


# The inputs each agent fetches: the names its data_gaps can hold (a test ties them to
# the agents). With all of them empty, whatever the agent stored is a default, a
# placeholder or words about nothing. The two agents that read other results, not a
# provider, aren't listed
AGENT_INPUTS: Mapping[str, frozenset[str]] = {
    "broad_analysis": frozenset({"profile", "business_text", "info"}),
    "financial_history": frozenset({"income", "balance", "cash_flow", "ratios"}),
    "moat": frozenset({"business_text", "ratios", "balance", "profile"}),
    "fundamentals": frozenset({"data"}),
    "growth": frozenset({"transcripts", "estimates", "income"}),
    "earnings": frozenset({"surprises", "earnings_dates", "history"}),
    "valuation": frozenset({"info", "fmp_cash_flow", "fmp_profile", "fmp_income"}),
    "risk": frozenset({"risk_text", "balance", "ratios", "info"}),
    "technicals": frozenset({"data"}),
    "sentiment": frozenset({"insider_trades", "headlines"}),
    "market_scanner": frozenset({"info", "history"}),
    "institutional": frozenset({"holders", "ownership_trend", "info"}),
}
_VALUATION_INPUTS = ("info", "fmp_income", "fmp_cash_flow", "fmp_profile")
# agents/market_scanner.py stores this when no model judged the scan
_SCAN_NOT_JUDGED = "LLM unavailable"


def _margin_known(result: Mapping[str, Any]) -> bool:
    """A 0.0 without a market cap is from before the margin could be null (agents/valuation.py)."""
    cap = number(result.get("market_cap"))
    return cap is None or cap > 0


def _valued(result: Mapping[str, Any]) -> bool:
    value = number(result.get("avg_intrinsic_value"))
    return value is not None and value > 0


def _rule_compared(result: Mapping[str, Any]) -> bool:
    """With nothing to compare the rule stores neutral at 0."""
    return _valued(result) and _margin_known(result)


def _fit_known(result: Mapping[str, Any]) -> bool:
    """ "Fits" is the default; "doesn't fit" is read from the company's sector."""
    return result.get("cash_flow_dcf_fits") is False or _valued(result)


def _assumptions_known(result: Mapping[str, Any]) -> bool:
    """Without a value, a cash flow or a revenue history, every assumption is a default."""
    source = result.get("growth_source")
    own_growth = isinstance(source, str) and not source.startswith("no revenue history")
    cash = number(_mapping(result.get("evidence")).get("cash_flow"))
    return _valued(result) or cash is not None or own_growth


def _intangibles_known(result: Mapping[str, Any]) -> bool:
    """A 0 is a finding only when the run recorded that the balance sheet arrived."""
    gaps = result.get("data_gaps")
    return number(result.get("intangibles_pct")) != 0 or (
        isinstance(gaps, list) and "balance" not in gaps
    )


def _scan_judged(result: Mapping[str, Any]) -> bool:
    """With the model down the risk level is a fixed "medium"."""
    return bool(result.get("observations")) or not str(result.get("reasoning", "")).startswith(
        _SCAN_NOT_JUDGED
    )


def _view(agent: str, question: str, title: str) -> Block:
    """The agent's own call and words, under "מי אמר את זה"."""
    return Block(
        f"{agent}.view",
        title,
        question,
        (
            text("signal"),
            num("confidence"),
            text("reasoning"),
            Field("needs_review", "words", context=True),
        ),
        element="disclosure",
    )


# Old id → new id. A saved layout (domain/inventory/layout.py) keeps working after a rename
RENAMED: Mapping[str, str] = {}

BLOCKS: tuple[Block, ...] = (
    # 1. What does the company do?
    Block(
        "broad_analysis.name",
        "שם החברה",
        "company",
        (text("company_name"),),
        element="header_name",
        inputs=("profile",),
    ),
    Block(
        "broad_analysis.profile",
        "תחום, ענף ושווי שוק",
        "company",
        (text("sector"), text("industry"), num("market_cap_b", zero_unknown=True)),
        sentences=("company.profile",),
        inputs=("profile", "info"),
        passthrough=True,
    ),
    Block(
        "broad_analysis.description",
        "תיאור החברה מספק הנתונים",
        "company",
        (text("evidence.description"),),
        element="description",
        inputs=("profile",),
        passthrough=True,
    ),
    Block(
        "broad_analysis.company_facts",
        "מנכ״ל, מספר עובדים ותאריך ההנפקה",
        "company",
        (text("evidence.ceo"), num("evidence.employees"), text("evidence.ipo_date")),
        inputs=("profile",),
        passthrough=True,
    ),
    Block(
        "broad_analysis.business_section",
        "פרק העסק בדוח השנתי",
        "company",
        not_stored_input="business_text",
    ),
    _view("broad_analysis", "company", "דעת סוכן סקירת החברה"),
    # 2. Is the business good?
    Block(
        "moat.gross_margin",
        "רווח גולמי ממוצע",
        "business",
        (num("avg_gross_margin", zero_unknown=True),),
        sentences=("business.gross_margin",),
        inputs=("ratios",),
    ),
    Block(
        "moat.margin_stability",
        "יציבות הרווח הגולמי",
        "business",
        (num("gross_margin_variance", zero_unknown=True),),
        sentences=("business.margin_swing",),
        inputs=("ratios",),
    ),
    Block(
        "moat.intangibles",
        "נכסים לא מוחשיים מתוך הנכסים",
        "business",
        (num("intangibles_pct"),),
        inputs=("balance",),
        known=_intangibles_known,
    ),
    Block(
        "moat.keywords",
        "מילים בדוח שמעידות על יתרון תחרותי",
        "business",
        (Field("moat_keywords", "words"),),
        inputs=("business_text",),
        empty_is_finding=True,
    ),
    Block(
        "financial_history.fcf_growth",
        "קצב השינוי בתזרים המזומנים החופשי",
        "business",
        (num("fcf_cagr"),),
        sentences=("business.cash_flow",),
        inputs=("cash_flow",),
    ),
    Block(
        "financial_history.income_statement",
        "דוח רווח והפסד לאורך השנים",
        "business",
        (
            label("evidence.years.year"),
            *rows("evidence.years", "revenue", "gross_profit", "net_income", "ebitda"),
        ),
        inputs=("income",),
    ),
    Block(
        "financial_history.balance_sheet",
        "חוב, מזומנים והון לאורך השנים",
        "business",
        rows("evidence.years", "total_debt", "cash", "equity"),
        inputs=("balance",),
    ),
    Block(
        "financial_history.cash_flows",
        "תזרים המזומנים לאורך השנים",
        "business",
        rows("evidence.years", "operating_cash_flow", "capex", "free_cash_flow"),
        inputs=("cash_flow",),
    ),
    Block(
        "financial_history.margins",
        "שולי רווח ותשואה להון לאורך השנים",
        "business",
        rows(
            "evidence.years", "gross_margin", "net_margin", "operating_margin", "return_on_equity"
        ),
        inputs=("ratios",),
    ),
    Block(
        "fundamentals.factors",
        "ארבעת המדדים הפיננסיים",
        "business",
        (
            label("factors.name"),
            text("factors.signal"),
            num("factors.score"),
            text("factors.detail"),
        ),
        sentences=("business.factors",),
        inputs=("data",),
        known=_factors_known,
    ),
    Block(
        "fundamentals.vote",
        "תוצאת ההצבעה בין המדדים",
        "business",
        (text("evidence.majority"), num("evidence.agreeing"), num("evidence.base_confidence")),
        inputs=("data",),
        known=_factors_known,
    ),
    _view("financial_history", "business", "דעת סוכן ההיסטוריה הפיננסית"),
    _view("moat", "business", "דעת סוכן היתרון התחרותי"),
    _view("fundamentals", "business", "דעת סוכן המדדים הפיננסיים"),
    # 3. Is it growing?
    Block(
        "growth.latest_revenue",
        "צמיחת ההכנסות משנה לשנה",
        "growth",
        (label("evidence.revenue_growth.year"), num("evidence.revenue_growth.growth")),
        sentences=("growth.latest_revenue",),
        inputs=("income",),
    ),
    Block(
        "financial_history.revenue_growth",
        "קצב צמיחת ההכנסות הרב-שנתי",
        "growth",
        (num("revenue_cagr"),),
        sentences=("growth.revenue_trend",),
        inputs=("income",),
    ),
    Block(
        "financial_history.net_income_growth",
        "קצב צמיחת הרווח הנקי הרב-שנתי",
        "growth",
        (num("net_income_cagr"),),
        inputs=("income",),
    ),
    Block(
        "growth.estimates",
        "תחזיות האנליסטים קדימה",
        "growth",
        (
            label("evidence.estimates.period"),
            *rows("evidence.estimates", "revenue_avg", "eps_avg", "analysts"),
            num("analyst_coverage", zero_unknown=True),
        ),
        inputs=("estimates",),
    ),
    Block(
        "growth.documents",
        "המסמכים שהסוכן קרא",
        "growth",
        (
            text("evidence.documents.source"),
            text("evidence.documents.date"),
            num("evidence.documents.quarter"),
            num("evidence.documents.year"),
            flag("transcript_available", context=True),
            flag("earnings_release_used", context=True),
        ),
        inputs=("transcripts",),
    ),
    Block(
        "growth.report_text",
        "טקסט שיחת המשקיעים או ההודעה על הדוח",
        "growth",
        not_stored_input="transcripts",
    ),
    Block(
        "earnings.beats",
        "עמידה בתחזיות בדוחות האחרונים",
        "growth",
        (num("quarters_analyzed", zero_unknown=True), num("beat_rate")),
        sentences=("growth.beats",),
        inputs=("surprises",),
        known=_quarters_known,
    ),
    Block(
        "earnings.surprises",
        "תוצאות רבעוניות מול התחזיות",
        "growth",
        (
            num("avg_surprise_pct"),
            label("evidence.quarters.date"),
            *rows("evidence.quarters", "eps_actual", "eps_estimated", "surprise_pct"),
        ),
        inputs=("surprises",),
        known=_quarters_known,
    ),
    Block(
        "earnings.reaction",
        "תגובת המחיר אחרי דוחות",
        "growth",
        (
            num("avg_1d_return", zero_unknown=True),
            num("evidence.avg_3d_return_pct"),
        ),
        inputs=("surprises", "history"),
    ),
    _view("growth", "growth", "דעת סוכן הצמיחה"),
    _view("earnings", "growth", "דעת סוכן הדוחות מול התחזיות"),
    # 4. Is it expensive?
    Block(
        "valuation.margin_of_safety",
        "מרווח ביטחון",
        "price",
        (num("margin_of_safety"),),
        sentences=("price.margin",),
        unfit_raw=True,
        inputs=_VALUATION_INPUTS,
        known=_margin_known,
    ),
    Block(
        "valuation.implied_growth",
        "הצמיחה שהמחיר מניח",
        "price",
        (num("implied_growth"), Field("growth_rate", context=True)),
        sentences=("price.implied_growth",),
        unfit_raw=True,
        inputs=("fmp_income",),
        said_suffices=True,  # "the model assumed X", without a revenue history
    ),
    Block(
        "valuation.intrinsic_value",
        "השווי המוערך מול שווי השוק",
        "price",
        (
            num("avg_intrinsic_value", zero_unknown=True),
            Field("market_cap", zero_unknown=True, context=True),
        ),
        unfit_raw=True,
        inputs=_VALUATION_INPUTS,
    ),
    Block(
        "valuation.scenarios",
        "תרחישי השווי לפי תזרים המזומנים",
        "price",
        (Field("dcf", "map", zero_unknown=True),),
        unfit_raw=True,
        inputs=("info", "fmp_cash_flow"),
    ),
    Block(
        "valuation.methods",
        "שווי לפי שיטות הערכה נוספות",
        "price",
        (
            num("ev_ebitda_value", zero_unknown=True),
            num("earnings_power_value", zero_unknown=True),
        ),
        inputs=("info", "fmp_cash_flow"),
    ),
    Block(
        "valuation.assumptions",
        "הנחות מודל השווי",
        "price",
        (
            text("growth_source"),
            num("discount_rate", zero_unknown=True),
            num("evidence.cash_flow"),
            text("evidence.cash_flow_source"),
        ),
        inputs=_VALUATION_INPUTS,
        known=_assumptions_known,
    ),
    # "Stored, not shown" although a sentence depends on it (price.weak_fit, only when it
    # doesn't fit): the flag itself isn't drawn
    Block(
        "valuation.model_fit",
        "התאמת מודל השווי לחברה",
        "price",
        (flag("cash_flow_dcf_fits"),),
        sentences=("price.weak_fit",),
        inputs=_VALUATION_INPUTS,
        known=_fit_known,
    ),
    Block(
        "valuation.rule",
        "הסימן לפי כלל מרווח הביטחון",
        "price",
        (text("evidence.rule_signal"), num("evidence.rule_confidence")),
        inputs=_VALUATION_INPUTS,
        known=_rule_compared,
    ),
    Block(
        "fundamentals.multiples",
        "מכפילי המחיר",
        "price",
        (text("factors.detail"),),
        sentences=("price.multiples",),
        inputs=("data",),
        known=_factors_known,
    ),
    _view("valuation", "price", "דעת סוכן הערכת השווי"),
    # 5. What can go wrong?
    Block(
        "risk.debt",
        "חוב מול הון",
        "risk",
        (num("debt_to_equity"),),
        sentences=("risk.debt",),
        inputs=("ratios", "info"),
        passthrough=True,
    ),
    Block(
        "risk.current_ratio",
        "היחס השוטף",
        "risk",
        (num("current_ratio", zero_unknown=True),),
        sentences=("risk.current_ratio",),
        inputs=("ratios", "info"),
        passthrough=True,
    ),
    Block(
        "risk.beta",
        "תנודתיות מול השוק",
        "risk",
        (num("beta", zero_unknown=True),),
        sentences=("risk.beta",),
        inputs=("info",),
        passthrough=True,
    ),
    Block(
        "risk.short_ratio",
        "ימים לכיסוי מכירות בחסר",
        "risk",
        (num("evidence.short_ratio"),),
        inputs=("info",),
        passthrough=True,
    ),
    Block(
        "risk.liquidity_trend",
        "מגמת המזומנים והחוב",
        "risk",
        (text("evidence.liquidity_trend"),),
        inputs=("balance",),
    ),
    Block(
        "risk.keywords",
        "ביטויי סיכון בדוח השנתי",
        "risk",
        (Field("risk_keywords", "words"),),
        inputs=("risk_text",),
        empty_is_finding=True,
    ),
    Block(
        "risk.risk_factors",
        "פרק גורמי הסיכון בדוח השנתי",
        "risk",
        not_stored_input="risk_text",
    ),
    _view("risk", "risk", "דעת סוכן הסיכונים"),
    # 6. What is happening now?
    Block(
        "market_scanner.price",
        "מחיר ושינוי ביום האחרון",
        "now",
        (num("metrics.price"), Field("metrics.change_pct", context=True)),
        element="header_price",
        inputs=("history", "info"),
        passthrough=True,
    ),
    Block(
        "market_scanner.vs_sma20",
        "המחיר מול הממוצע של 20 ימים",
        "now",
        (num("metrics.price_vs_sma20_pct"),),
        sentences=("now.price_vs_average",),
        inputs=("history", "info"),
    ),
    Block(
        "market_scanner.trading",
        "ממוצעים נעים ומחזור מסחר",
        "now",
        (num("metrics.sma_20"), num("metrics.sma_50"), num("metrics.volume_ratio")),
        inputs=("history",),
    ),
    Block(
        "market_scanner.observations",
        "תצפיות ורמת הסיכון של הסריקה",
        "now",
        (Field("observations", "words"), text("risk_level")),
        known=_scan_judged,
    ),
    Block(
        "market_scanner.multiples",
        "שווי שוק ומכפילים ביום הסריקה",
        "now",
        (
            text("evidence.sector"),
            num("evidence.market_cap"),
            num("evidence.trailing_pe"),
            num("evidence.forward_pe"),
        ),
        inputs=("info",),
        passthrough=True,
    ),
    Block(
        "technicals.trend",
        "המדד הטכני המשוקלל",
        "now",
        (num("composite"),),
        sentences=("now.trend",),
        inputs=("data",),
        known=_strategies_known,
    ),
    Block(
        "technicals.strategies",
        "חמש האסטרטגיות הטכניות",
        "now",
        (Field("strategies", "map"), text("evidence.rule_signal")),
        inputs=("data",),
    ),
    Block(
        "sentiment.insiders",
        "סיכום עסקאות המנהלים",
        "now",
        (text("insider.signal"), num("insider.confidence"), text("insider.detail")),
        sentences=("now.insiders",),
        inputs=("insider_trades",),
        known=_insiders_known,
    ),
    Block(
        "sentiment.news",
        "הטון של הכותרות",
        "now",
        (text("news.signal"), num("news.confidence"), text("news.detail")),
        sentences=("now.news",),
        inputs=("headlines",),
        known=_news_known,
    ),
    Block(
        "sentiment.headlines",
        "הכותרות האחרונות",
        "now",
        tuple(text(f"evidence.headlines.{f}") for f in ("title", "publisher", "date", "link")),
        inputs=("headlines",),
    ),
    Block(
        "sentiment.insider_trades",
        "עסקאות המנהלים",
        "now",
        (
            label("evidence.insider_trades.date"),
            text("evidence.insider_trades.name"),
            label("evidence.insider_trades.role"),
            text("evidence.insider_trades.side"),
            *rows("evidence.insider_trades", "shares", "value"),
        ),
        inputs=("insider_trades",),
        empty_is_finding=True,
    ),
    Block(
        "institutional.direction",
        "כיוון הגופים המוסדיים",
        "now",
        (text("direction"),),
        sentences=("now.institutions",),
        inputs=("holders",),
        passthrough=True,
    ),
    Block(
        "institutional.ownership",
        "שיעור האחזקה של הגופים המוסדיים",
        "now",
        (num("institutional_pct"), num("top5_concentration"), num("net_share_change")),
        inputs=("holders", "info"),
        passthrough=True,
    ),
    Block(
        "institutional.holders",
        "המחזיקים הגדולים",
        "now",
        (text("evidence.holders.name"), *rows("evidence.holders", "shares", "change")),
        inputs=("holders",),
    ),
    Block(
        "institutional.ownership_trend",
        "שינוי האחזקות לפי דיווחים רבעוניים",
        "now",
        (
            label("evidence.ownership_trend.date"),
            text("evidence.ownership_trend.investor"),
            *rows("evidence.ownership_trend", "shares", "change"),
        ),
        inputs=("ownership_trend",),
        plan_input="ownership_trend",
    ),
    Block(
        "earnings.next_report",
        "מועד הדוח הבא",
        "now",
        (text("next_earnings"),),
        sentences=("now.next_report", "change_mind.report"),
        inputs=("earnings_dates",),
        passthrough=True,
    ),
    _view("technicals", "now", "דעת סוכן הניתוח הטכני"),
    _view("sentiment", "now", "דעת סוכן החדשות והמנהלים"),
    _view("market_scanner", "now", "דעת סוכן סורק השוק"),
    _view("institutional", "now", "דעת סוכן הגופים המוסדיים"),
    # 7. What would change our mind?
    Block(
        "recommendation.call",
        "הקריאה והציון",
        "change_mind",
        (
            text("action"),
            num("weighted_score"),
            num("agents_available"),
            flag("risk_override_applied", context=True),
        ),
        element="call",
    ),
    # "Stored, not shown" although the sentences under "what would change our mind" are
    # worked out from it: the regular page doesn't draw its figures
    Block(
        "recommendation.breakdown",
        "פירוט הציון לפי סוכן",
        "change_mind",
        (
            label("agent_breakdown.agent"),
            text("agent_breakdown.signal"),
            num("agent_breakdown.confidence"),
            num("agent_breakdown.weight"),
            num("agent_breakdown.contribution"),
            text("agent_breakdown.reasoning"),
            label("agent_breakdown.compliance_status"),
            label("agent_breakdown.compliance_findings.rule"),
            label("agent_breakdown.compliance_findings.severity"),
            label("agent_breakdown.compliance_findings.phrase"),
            flag("agent_breakdown.needs_review", context=True),
            Field("agents_missing", "words", context=True),
        ),
    ),
    Block(
        "outcome_review.lessons",
        "לקחים מקריאות עבר",
        "change_mind",
        (
            label("lessons.decision_date"),
            label("lessons.signal"),
            num("lessons.confidence"),
            num("lessons.horizon_days"),
            label("lessons.benchmark"),
            num("lessons.raw_return"),
            num("lessons.alpha"),
            flag("lessons.hit", context=True),
            text("lessons.text"),
        ),
        element="lesson",
    ),
    _view("recommendation", "change_mind", "נימוק ההמלצה"),
    replace(
        _view("outcome_review", "change_mind", "דעת סוכן בדיקת הקריאות"),
        # without a lesson its words only say there was nothing to review
        known=lambda result: bool(result.get("lessons")),
    ),
)

# Result fields that are no block, and why. "*" applies to every agent
EXCLUDED: Mapping[tuple[str, str], str] = {
    ("*", "summary"): "repeats the signal, confidence and reasoning in one line",
    ("*", "data_gaps"): "not information about the stock: it gives the missing blocks a reason",
    ("*", "contract_violations"): "a check of the agent's answer; T-41 shows it beside the view",
    ("*", "compliance"): "a review of the reasoning's wording, shown as a notice with it",
    ("*", "reused_from"): "it is every block's data date",
    ("earnings", "next_earnings_read_on"): "it is the date of the next-report sentences",
    ("valuation", "evidence.statement_currency"): "the page names no currency yet",
    ("valuation", "evidence.market_currency"): "the page names no currency yet",
    ("valuation", "evidence.currencies_differ"): "the price question says it in words",
    ("moat", "evidence.industry"): "the same provider field as broad_analysis.profile",
    ("market_scanner", "evidence.quote_type"): "only tells a fund from a company",
    ("recommendation", "disclaimer"): "fixed legal text, the same for every stock",
}
