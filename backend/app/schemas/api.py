"""Response/request models for /api/v1 — the contract the frontend is generated from."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, get_args

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from app.agents.recommendation import ComplianceView, ContributionView, RecommendationResult
from app.core.clock import market_today
from app.core.symbols import validate_symbol
from app.domain.classification import EffectiveSector, SectorKey
from app.domain.explanations.call import CallExplanation, ReasonCode, explain_call
from app.domain.explanations.sentence import Sentence, number
from app.domain.explanations.stock import ReportMissing, StockState
from app.domain.inventory.layout import MAX_BLOCKS, MAX_ID_LENGTH, Drawing
from app.domain.inventory.status import Reason, Status
from app.domain.outcomes import AgentEvidence, Evidence, SettledCall
from app.domain.portfolio import Kind
from app.domain.scoring import Action
from app.domain.signals import SignalLabel
from app.providers.filing_news import FilingNews
from app.repositories.llm_calls import GroupBy


class AgentProfileOut(BaseModel):
    """How the agent's main judgement is made (defaults + AGENT_PROFILES overrides)."""

    provider: str
    model: str | None = Field(description="None = the agent's own default (e.g. reasoning model)")
    skills: list[str]
    use_llm: bool


class AgentRefreshOut(BaseModel):
    max_age_days: int
    on_new_report: bool


class AgentInfo(BaseModel):
    name: str
    description: str
    depends_on: list[str]
    recommendation_weight: float
    profile: AgentProfileOut
    refresh: AgentRefreshOut


class AgentResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    agent_type: str
    symbol: str
    run_date: date
    run_id: str
    updated_at: datetime
    result: dict[str, Any] = Field(validation_alias="result_json")


class Recommendation(BaseModel):
    symbol: str
    run_date: date
    updated_at: datetime
    action: Action | None = Field(description="None when the stored action is unknown")
    signal: SignalLabel
    confidence: float
    weighted_score: float | None = Field(description="None when the stored result has none")
    reasoning: str
    summary: str
    agents_available: int
    agents_missing: list[str]
    risk_override_applied: bool
    compliance: ComplianceView
    disclaimer: str
    agent_breakdown: list[ContributionView]
    needs_review: list[str] = Field(
        default_factory=list, description="Why to check this call before trusting it; empty = none"
    )
    explanation: CallExplanation | None = Field(
        description="Why the call matches or differs from the score; None when it can't be told"
    )

    @classmethod
    def from_row(
        cls, symbol: str, run_date: date, updated_at: datetime, result_json: dict[str, Any]
    ) -> "Recommendation":
        action = next((a for a in get_args(Action) if a == result_json.get("action")), None)
        score = number(result_json.get("weighted_score"))
        # A result with an unknown action or no score is still shown, without those two
        result = RecommendationResult.model_validate(
            {**result_json, "action": action or "HOLD", "weighted_score": score or 0.0}
        )
        return cls(
            symbol=symbol,
            run_date=run_date,
            updated_at=updated_at,
            action=action,
            weighted_score=score,
            explanation=explain_call(
                action=action,
                score=score,
                analysts_reported=result.agents_available,
                risk_override_applied=result.risk_override_applied,
                reasoning_replaced=result.compliance.status == "fail",
            ),
            **result.model_dump(
                exclude={"action", "weighted_score", "agent_breakdown", "compliance"}
            ),
            compliance=result.compliance,
            agent_breakdown=result.agent_breakdown,
        )


class SymbolOverview(BaseModel):
    symbol: str
    recommendation: Recommendation | None


QuestionId = Literal["company", "business", "growth", "price", "risk", "now", "change_mind"]


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: QuestionId
    sentences: list[Sentence]


class ExplanationsOut(BaseModel):
    """
    Hebrew sentences over the stored results, built when read (ADR-0001). A sentence's
    `text` has one `{key}` slot per figure; show each `display` left to right. A figure
    shown on its own takes its Hebrew `unit` after it.
    """

    model_config = ConfigDict(from_attributes=True)

    symbol: str
    run_date: date
    call: Sentence
    disclaimer: str
    questions: list[QuestionOut] = Field(description="Always seven, in page order")


class NextReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date | None
    days_left: int | None
    read_on: date | None = Field(description="The day the date was read")
    missing: ReportMissing | None = Field(description="Why there is no date")


class DayChangeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    pct: float = Field(description="In percent units: -0.6 is a fall of 0.6%")
    date: date


class HomeStockOut(BaseModel):
    """One watched stock. With `readable` false every other field but `symbol` is null."""

    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str | None = Field(description="Provider text; None when only the symbol is known")
    state: StockState | None
    readable: bool = Field(description="False when the stored data can't be read")
    action: Action | None
    score: float | None
    confidence: float | None
    code: ReasonCode | None = Field(description="Why the call matches or differs from the score")
    data_date: date | None
    sessions_since: int | None = Field(description="NYSE sessions after data_date, through as_of")
    line: Sentence | None = Field(description="One Hebrew sentence, shaped as in /explanations")
    next_report: NextReportOut | None = Field(description="None for a fund")
    day_change: DayChangeOut | None


class HomeOut(BaseModel):
    """The home page, read from stored rows. Later cards add fields."""

    as_of: date
    disclaimer: str
    stocks: list[HomeStockOut] = Field(description="In the watchlist's order")


class InventoryBlockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str = Field(description="Stable block id, <agent>.<name>")
    title: str
    question: str = Field(description="The page question it belongs to, as in /explanations")
    agent: str
    figures: list[str] = Field(description="Its fields in the agent's stored result (dot paths)")
    status: Status
    reason: Reason | None = Field(description="Only when missing")
    reason_text: str | None = Field(description="The reason in Hebrew")
    data_date: date | None = Field(
        description="Of the run that produced the data (for a reused result, the original); "
        "None when missing"
    )
    drawing: Drawing = Field(
        description="How the regular page draws it. fixed: always there; native: its own "
        "form, part of the default layout; card: once added; none: never stored, can't be added"
    )
    sentences: list[str] = Field(description="The /explanations sentence ids that are this block")


class InventoryOut(BaseModel):
    """Every block of information about one stock and where it is, computed when read."""

    model_config = ConfigDict(from_attributes=True)

    symbol: str
    run_date: date
    blocks: list[InventoryBlockOut]


class ErrorOut(BaseModel):
    detail: str


class LayoutOut(BaseModel):
    """The blocks on the regular stock page, in order. Fixed blocks aren't listed."""

    model_config = ConfigDict(from_attributes=True)

    blocks: list[str]
    is_default: bool


class LayoutUpdate(BaseModel):
    """The whole new list; each id at most once."""

    model_config = ConfigDict(extra="forbid")

    blocks: list[Annotated[str, StringConstraints(max_length=MAX_ID_LENGTH)]] = Field(
        max_length=MAX_BLOCKS, examples=[["moat.gross_margin", "earnings.reaction"]]
    )


class SectorOut(BaseModel):
    key: EffectiveSector
    label: str = Field(description="Hebrew")


class ClassificationOut(BaseModel):
    """Where one stock belongs: the user's correction beside the provider's label."""

    model_config = ConfigDict(from_attributes=True)

    symbol: str
    sector: EffectiveSector = Field(
        description="The one the site uses: fund, the user's, the provider's, unclassified"
    )
    sector_label: str = Field(description="Hebrew")
    user_sector: SectorKey | None = Field(description="None: the user set no sector")
    niche: str | None = Field(description="The user's free text; show it as plain text")
    provider_sector: str | None = Field(description="Provider text; None when it gave none")
    provider_industry: str | None = Field(description="Provider text; None when it gave none")
    corrected: bool = Field(description="The user has a correction for this stock")


class ClassificationsOut(BaseModel):
    sectors: list[SectorOut] = Field(description="All 13, in the site's order")
    stocks: list[ClassificationOut] = Field(description="Watched stocks, in the list's order")


class ClassificationUpdate(BaseModel):
    """The whole correction: a field left out or null is removed. Give at least one."""

    model_config = ConfigDict(extra="forbid")

    sector: SectorKey | None = Field(default=None, examples=["communication_services"])
    niche: str | None = Field(
        default=None,
        description="One line, at most 40 characters after trimming",
        examples=["Streaming"],
    )


class PriceBarOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date
    open: float | None
    high: float | None
    low: float | None
    close: float
    volume: float | None
    sma20: float | None
    sma50: float | None
    rsi14: float | None


class PriceHistory(BaseModel):
    symbol: str
    range: Literal["1M", "3M", "6M", "1Y"]
    bars: list[PriceBarOut]


class WatchlistItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    position: int
    added_at: datetime


class WatchlistAdd(BaseModel):
    symbol: str = Field(description="Ticker, e.g. AAPL or BRK.B", examples=["AAPL"])

    @field_validator("symbol")
    @classmethod
    def _valid_symbol(cls, value: str) -> str:
        return validate_symbol(value)


class WatchlistOrder(BaseModel):
    symbols: list[str] = Field(description="Every watchlist symbol, in the new order")

    @field_validator("symbols")
    @classmethod
    def _valid_symbols(cls, value: list[str]) -> list[str]:
        return [validate_symbol(s) for s in value]


class AgentRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    run_id: str
    pipeline_run_id: str | None
    agent_type: str
    symbol: str
    run_date: date
    status: Literal["completed", "skipped", "reused", "failed"]
    error: str | None
    started_at: datetime
    finished_at: datetime
    fetch_ms: int | None
    analyze_ms: int | None
    llm_calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    llm_fallbacks: int
    llm_reused: int


class LLMCallOut(BaseModel):
    """One request to the model, with the exact text sent and received (when captured)."""

    model_config = ConfigDict(from_attributes=True)

    call_id: str
    created_at: datetime
    pipeline_run_id: str | None
    run_id: str | None
    agent: str | None
    symbol: str | None
    provider: str | None = Field(description="Which provider answered; None before migration 0004")
    model: str
    prompt_name: str | None
    prompt_version: str
    status: Literal["ok", "error"]
    stop_reason: str | None
    error: str | None
    latency_ms: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    cost_usd: float | None
    system_prompt: str | None
    prompt: str | None
    response: str | None


class LLMUsageRow(BaseModel):
    """Token and cost totals for one group (agent, model, day or prompt version)."""

    model_config = ConfigDict(from_attributes=True)

    key: str
    calls: int
    errors: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    cost_usd: float
    avg_latency_ms: float


class LLMUsageReport(BaseModel):
    since: datetime
    group_by: GroupBy
    rows: list[LLMUsageRow]
    total_calls: int
    total_input_tokens: int
    total_output_tokens: int
    total_cost_usd: float


class PipelineRunRequest(BaseModel):
    symbols: list[str] | None = Field(
        default=None, description="Defaults to the watchlist", max_length=50
    )
    agents: list[str] | None = Field(default=None, description="Defaults to every agent")
    force: bool = Field(default=False, description="Re-run agents that already ran today")


class PipelineRunAccepted(BaseModel):
    pipeline_run_id: str
    run_date: date
    symbols: list[str]
    agents: list[str]
    force: bool


class LLMProviderOut(BaseModel):
    """A configured model provider: its place in the fallback chain, limits and use today."""

    name: str
    model: str
    structured_mode: str = Field(description="native (Claude), json_schema or json_object")
    chain_position: int | None = Field(description="1 = tried first; None = not in LLM_CHAIN")
    rpm: int | None
    tpm: int | None
    rpd: int | None
    tpd: int | None
    day_start: datetime = Field(description="When the provider's daily quota last reset")
    day_requests: int
    day_tokens: int


class TrackStatsOut(BaseModel):
    """
    The evidence behind a group of settled calls. A call is independent when its window
    doesn't overlap the last counted one on that symbol; the rates use only those, and
    are None below 30 independent calls over 8 market periods.
    """

    daily_rows: int = Field(description="Every settled daily call in the group")
    calls: int = Field(description="Independent calls")
    hits: int = Field(description="Independent calls that were right")
    periods: int = Field(
        description="Blocks of `horizon` trading sessions that the independent calls cover"
    )
    hit_rate: float | None = Field(description="hits / calls (0-1); None without enough calls")
    mean_alpha_captured: float | None = Field(
        description="Mean alpha earned by following each independent call (long, short or out), "
        "as a fraction; None without enough calls"
    )

    @classmethod
    def from_evidence(cls, found: Evidence) -> "TrackStatsOut":
        return cls(
            daily_rows=found.daily_rows,
            calls=found.calls,
            hits=found.hits,
            periods=found.periods,
            hit_rate=found.hit_rate,
            mean_alpha_captured=found.mean_alpha_captured,
        )


class TrackGroupOut(TrackStatsOut):
    key: str = Field(description="The signal (bullish / neutral / bearish) or confidence bucket")


class AgentTrackRecord(BaseModel):
    agent: str
    overall: TrackStatsOut
    by_signal: list[TrackGroupOut]
    by_confidence: list[TrackGroupOut]

    @classmethod
    def from_evidence(cls, found: AgentEvidence) -> "AgentTrackRecord":
        def groups(items: dict[str, Evidence]) -> list[TrackGroupOut]:
            return [
                TrackGroupOut(key=key, **TrackStatsOut.from_evidence(e).model_dump())
                for key, e in items.items()
            ]

        return cls(
            agent=found.agent,
            overall=TrackStatsOut.from_evidence(found.overall),
            by_signal=groups(found.by_signal),
            by_confidence=groups(found.by_confidence),
        )


class TrackRecordReport(BaseModel):
    horizon: int = Field(description="Trading sessions after the decision (5, 20 or 60)")
    since: date | None
    settled: int
    pending: int = Field(description="Outcomes whose window has not fully traded yet")
    unavailable: int = Field(description="Windows that never got prices (e.g. delisted)")
    agents: list[AgentTrackRecord] = Field(description="Recommendation first, then by name")


class OutcomeCallOut(BaseModel):
    decision_date: date
    exit_date: date
    signal: SignalLabel
    confidence: float
    raw_return: float
    benchmark_return: float
    alpha: float
    hit: bool
    benchmark: str
    counted: bool = Field(description="One of the independent calls behind `overall`")

    @classmethod
    def from_call(cls, call: SettledCall, *, counted: bool) -> "OutcomeCallOut":
        return cls(
            decision_date=call.decision_date,
            exit_date=call.exit_date,
            signal=call.signal,
            confidence=call.confidence,
            raw_return=call.raw_return,
            benchmark_return=call.raw_return - call.alpha,
            alpha=call.alpha,
            hit=call.hit,
            benchmark=call.benchmark,
            counted=counted,
        )


class SymbolTrackRecord(BaseModel):
    symbol: str
    horizon: int
    overall: TrackStatsOut
    pending: int
    calls: list[OutcomeCallOut] = Field(description="Settled recommendations, newest first")


class FilingNewsLineOut(BaseModel):
    date: date
    form: str
    text: str
    quotes: list[str] = Field(description="Parts of the filing, word for word")
    url: str | None = Field(description="The filing at the SEC")


class SymbolFilingNews(BaseModel):
    symbol: str
    status: Literal["off", "ready", "out_of_date", "not_prepared", "not_covered"]
    since: date | None = Field(description="Filing date of the annual report it starts from")
    checked_at: datetime | None = Field(description="Last time new filings were looked for")
    unconfirmed: int = Field(description="Statements left out: their quote didn't check out")
    lines: list[FilingNewsLineOut] = Field(description="Most important first; written by a model")

    @classmethod
    def from_news(cls, symbol: str, news: FilingNews | None) -> "SymbolFilingNews":
        digest = news.digest if news else None
        return cls(
            symbol=symbol,
            status=news.status if news else "off",
            since=digest.since if digest else None,
            checked_at=news.checked_at if news else None,
            unconfirmed=digest.unconfirmed if digest else 0,
            lines=(
                [FilingNewsLineOut(**line.model_dump()) for line in digest.lines] if digest else []
            ),
        )


# ---------------------------------------------------------------------------
# Portfolio ledger (app/domain/portfolio.py). Requests take exact decimals; responses
# give numbers (JSON floats) for display — the ledger itself is replayed in Decimal.
# ---------------------------------------------------------------------------
_Quantity = Annotated[Decimal, Field(gt=0, lt=Decimal("1e12"), max_digits=18, decimal_places=6)]


class TransactionIn(BaseModel):
    trade_date: date
    kind: Kind
    symbol: str | None = Field(default=None, description="For BUY, SELL, DIVIDEND, TRANSFER_IN")
    shares: _Quantity | None = None
    price: _Quantity | None = Field(
        default=None, description="Per share; for TRANSFER_IN, the cost per share"
    )
    fee: Annotated[Decimal, Field(ge=0, lt=Decimal("1e12"), max_digits=18, decimal_places=6)] = (
        Decimal(0)
    )
    amount: _Quantity | None = Field(default=None, description="For DEPOSIT, WITHDRAW, DIVIDEND")
    note: str | None = Field(default=None, max_length=200)

    @field_validator("symbol")
    @classmethod
    def _valid_symbol(cls, value: str | None) -> str | None:
        return None if value is None else validate_symbol(value)

    @field_validator("trade_date")
    @classmethod
    def _not_in_the_future(cls, value: date) -> date:
        if value > market_today():
            raise ValueError("the trade date can't be in the future")
        return value


class TransactionOut(BaseModel):
    id: int
    trade_date: date
    kind: Kind
    symbol: str | None
    shares: float | None
    price: float | None
    fee: float
    amount: float | None
    note: str | None
    created_at: datetime


class PositionOut(BaseModel):
    symbol: str
    shares: float
    avg_cost: float
    cost_basis: float = Field(description="What the shares held cost, fees included")
    realised_pnl: float = Field(description="Booked by sales of this symbol")
    dividends: float
    # null: no price at all, so no value (never valued at 0)
    price: float | None
    price_as_of: date | None = Field(description="The session of the price")
    price_stale: bool = Field(description="The last stored close: no live quote came back")
    value: float | None
    unrealised_pnl: float | None
    unrealised_pct: float | None
    day_change: float | None = Field(description="For the shares held since the previous close")
    weight: float | None = Field(description="Percent of the whole portfolio, cash included")


class PortfolioOut(BaseModel):
    cash: float
    holdings_value: float = Field(description="The holdings with a price")
    total_value: float = Field(description="Holdings with a price, plus cash")
    unrealised_pnl: float
    day_change: float
    day_change_pct: float | None
    cost_basis: float = Field(description="Cost of the shares held, fees included")
    deposited: float = Field(description="Deposits minus withdrawals")
    transferred_in: float = Field(description="Cost of the shares that came in without cash")
    realised_pnl: float = Field(description="Every sale's P/L, sold-out symbols included")
    dividends: float
    fees: float
    unpriced: list[str] = Field(description="Held, but no price: left out of the totals")
    positions: list[PositionOut]


class PerformancePointOut(BaseModel):
    day: date
    value: float = Field(description="Cash and holdings at that session's closes")
    flow: float = Field(description="Money put in that session (taken out: negative)")
    index: float = Field(description="Growth of 1 since the start, time-weighted")
    benchmark: float | None = Field(description="The benchmark's growth of 1, same sessions")


class MoverOut(BaseModel):
    symbol: str
    change: float = Field(description="This week, for the shares held now")
    change_pct: float


class PerformanceOut(BaseModel):
    benchmark: str
    since: date | None = Field(description="The first session valued; None: no entries yet")
    total_return_pct: float | None = Field(description="Time-weighted, since `since`")
    benchmark_return_pct: float | None
    week_start: date | None = Field(
        description="The close the week is measured from; None: the ledger began this week"
    )
    week_change: float | None = Field(description="Value change this week, money put in left out")
    week_change_pct: float | None = Field(description="Time-weighted, this week")
    gainers: list[MoverOut]
    losers: list[MoverOut]
    series: list[PerformancePointOut]


class SectorShareOut(BaseModel):
    sector: str = Field(description='"Cash" for the cash, "Fund" for an ETF or mutual fund')
    value: float
    weight: float = Field(description="Percent of the whole portfolio")
    target: float | None = Field(description="The wanted percent; None: no target")
    drift: float | None = Field(description="Weight minus target, in percentage points")
    symbols: list[str]


class PairOut(BaseModel):
    first: str
    second: str
    correlation: float = Field(description="Of daily returns, -1 to 1")
    sessions: int = Field(description="The daily returns compared")


class RiskOut(BaseModel):
    largest_symbol: str | None
    largest_weight: float | None
    cash_weight: float | None
    beta: float | None = Field(description="Value-weighted over the holdings with a beta")
    beta_coverage: float | None = Field(description="Percent of the holdings' value with a beta")
    together: list[PairOut] = Field(description="Holdings whose daily returns move together")


class ActionShareOut(BaseModel):
    action: str = Field(description='BUY / HOLD / SELL, or "Not analysed yet"')
    value: float
    weight: float
    symbols: list[str]


class CallChangeOut(BaseModel):
    symbol: str
    action: Action
    previous: Action
    run_date: date


class ExposureOut(BaseModel):
    sectors: list[SectorShareOut]
    risk: RiskOut
    actions: list[ActionShareOut]
    changed: list[CallChangeOut] = Field(description="Holdings whose call changed last run")


class SectorTargetIn(BaseModel):
    sector: str = Field(min_length=1, max_length=64)
    target_pct: Decimal = Field(ge=0, le=100, max_digits=5, decimal_places=2)

    @field_validator("sector")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("a sector needs a name")
        return value


class SectorTargetOut(BaseModel):
    sector: str
    target_pct: float
