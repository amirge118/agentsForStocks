"""
AgentRunner — executes one agent for one symbol with the cross-cutting rules:

  1. idempotency — skip if a result already exists for (agent, symbol, market date),
                   unless a daily agent's result predates that day's close
  2. recall      — pull relevant memory from the knowledge store
  3. fetch → analyze → contract checks (app/agents/contracts.py: data gaps, no-data
                   confidence cap, per-agent invariants) → compliance review of the
                   reasoning (app/agents/compliance.py) → a result built on a
                   fallback because the model was unavailable is marked needs_review
  4. persist     — upsert the typed result (re-runs replace, never duplicate)
  5. claims      — the testable assumptions behind a fresh, live result, in their own
                   transaction after the result's (app/domain/claims.py; never fail the run)
  6. learnings   — best-effort knowledge writes (never fail the run)
  7. audit       — every outcome, failures included, is recorded in agent_runs,
                   with phase timings and the run's LLM usage (tokens, cost, fallbacks)

Each run gets its own DB session, so agents can run concurrently.
"""

import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Literal
from uuid import uuid4

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.base import Agent, AnalysisResult
from app.agents.compliance import apply_compliance
from app.agents.contracts import apply_contract, cap_confidence, missing_inputs
from app.agents.refresh import RefreshBook, awaits_the_close, reusable
from app.core.clock import market_today, utcnow
from app.core.context import RunUsage, bind_run
from app.domain.claims import (
    NO_CONSENSUS,
    ClaimDraft,
    Consensus,
    NoClaim,
    consensus_on,
    still_ahead,
)
from app.knowledge.store import KnowledgeStore
from app.models.agent_run import AgentRun
from app.observability import metrics
from app.repositories.agent_results import AgentResultRepository
from app.repositories.agent_runs import AgentRunRepository
from app.repositories.claims import ClaimRepository

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

RunStatus = Literal["completed", "skipped", "reused", "failed"]


@dataclass(frozen=True)
class RunOutcome:
    agent: str
    symbol: str
    run_id: str
    status: RunStatus
    result: AnalysisResult | None = None
    error: str | None = None
    usage: RunUsage | None = None


class AgentRunner:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        knowledge: KnowledgeStore,
        refresh: RefreshBook | None = None,
        reported: Callable[[str], Awaitable[date | None]] | None = None,
        *,
        earnings_rows: Callable[[str], Awaitable[list[dict]]] | None = None,
    ) -> None:
        """
        refresh: how long each agent's result stays good (app/agents/refresh.py).
        reported: the newest day a symbol reported earnings, for `on_new_report`.
        earnings_rows: a symbol's earnings rows, for the consensus behind a claim and to
        tell whether an annual result is out already.
        """
        self._session_factory = session_factory
        self._knowledge = knowledge
        self._refresh = refresh or RefreshBook()
        self._reported = reported
        self._earnings_rows = earnings_rows

    async def run(
        self,
        agent: Agent,
        symbol: str,
        run_date: date,
        *,
        force: bool = False,
        pipeline_run_id: str | None = None,
        as_of: date | None = None,
    ) -> RunOutcome:
        """
        `as_of`: a historical run — the agent's providers serve only what was known on
        that day (AgentContext.as_of) and the knowledge base, which is not dated, is
        not consulted.
        """
        run_id = str(uuid4())
        started_at = utcnow()
        timings = _Timings()
        # Every log line and LLM call inside the block carries these ids
        with (
            bind_run(
                pipeline_run_id=pipeline_run_id, run_id=run_id, agent=agent.name, symbol=symbol
            ) as usage,
            tracer.start_as_current_span(
                "agent.run",
                attributes={"agent": agent.name, "symbol": symbol, "run_id": run_id},
            ) as span,
        ):
            usage.fresh_judgements = force
            logger.info("Agent run started")
            if as_of is not None:
                agent.ctx = agent.ctx.as_of(as_of, market_today())
                logger.info("Historical run: data as of %s", as_of.isoformat())
            outcome = await self._execute(
                agent, symbol, run_date, run_id, force, timings, usage, live=as_of is None
            )
            if outcome.status == "completed" and outcome.result is not None:
                for learning in agent.learnings(symbol, outcome.result):
                    await self._knowledge.store(symbol, agent.name, learning)
                logger.info(
                    "Agent run completed",
                    extra={
                        "signal": outcome.result.signal,
                        "duration_ms": _ms_since(started_at),
                        "fetch_ms": timings.fetch_ms,
                        "analyze_ms": timings.analyze_ms,
                        **_usage_fields(usage),
                    },
                )
            await self._record(outcome, run_date, started_at, pipeline_run_id, timings, usage)
            _observe(span, agent.name, outcome.status, _ms_since(started_at), usage, outcome.error)
        return replace(outcome, usage=usage)

    async def _execute(
        self,
        agent: Agent,
        symbol: str,
        run_date: date,
        run_id: str,
        force: bool,
        timings: "_Timings",
        usage: RunUsage,
        live: bool = True,
    ) -> RunOutcome:
        try:
            async with self._session_factory() as session:
                repo = AgentResultRepository(session)
                stored_at = await repo.stored_at(agent.name, symbol, run_date)
                if not force and stored_at is not None:
                    policy = self._refresh.resolve(agent.name)
                    if not awaits_the_close(policy, stored_at, run_date, utcnow()):
                        logger.info("Agent run skipped — already ran today")
                        return RunOutcome(agent.name, symbol, run_id, "skipped")
                    logger.info("Agent runs again: its result predates today's close")
                if not force and live:
                    reused = await self._reuse(agent, symbol, run_date, run_id, repo)
                    if reused is not None:
                        await session.commit()
                        return reused

                memory = await self._knowledge.recall(symbol, agent.name) if live else []
                phase = time.perf_counter()
                with tracer.start_as_current_span("agent.fetch"):
                    data = await agent.fetch(symbol, run_date)
                timings.fetch_ms = _ms(phase)
                agent.data_gaps = missing_inputs(data)
                phase = time.perf_counter()
                with tracer.start_as_current_span("agent.analyze"):
                    analysed = await agent.analyze(symbol, data, memory)
                timings.analyze_ms = _ms(phase)
                checked = apply_contract(
                    agent.name, symbol, data, analysed, agent.invariants, agent.confidence_limits
                )
                result = _flag_fallbacks(apply_compliance(agent.name, symbol, checked), usage)

                await repo.upsert(
                    agent_type=agent.name,
                    symbol=symbol,
                    run_date=run_date,
                    run_id=run_id,
                    result=result.model_dump(mode="json"),
                )
                await session.commit()
        except Exception as exc:
            logger.error("Agent run failed", extra={"error": str(exc)}, exc_info=True)
            return RunOutcome(agent.name, symbol, run_id, "failed", error=str(exc))
        if live:  # a run of a past date must never create a claim that looks live
            await self._record_claims(agent, symbol, run_date, run_id, data, result)
        return RunOutcome(agent.name, symbol, run_id, "completed", result=result)

    async def _record_claims(
        self,
        agent: Agent,
        symbol: str,
        run_date: date,
        run_id: str,
        data: object,
        result: AnalysisResult,
    ) -> None:
        """
        Best effort, after the result is committed and outside its session: nothing here
        can change the result or the run's outcome.
        """
        if not agent.claims:
            return
        if result.needs_review:
            logger.info("No claims recorded", extra={"reason": "the result needs review"})
            return
        try:
            consensus = await self._consensus(agent, symbol, run_date)
            drafts = [claim(data, result, consensus) for claim in agent.claims]
            rows = await self._rows_behind(symbol, drafts)
            async with self._session_factory() as session:
                repo = ClaimRepository(session)
                for draft in drafts:
                    if isinstance(draft, ClaimDraft):
                        draft = still_ahead(draft, rows, run_date)
                    if isinstance(draft, NoClaim):
                        logger.info(
                            "No claim recorded",
                            extra={"claim_type": draft.claim_type, "reason": draft.reason},
                        )
                        continue
                    added = await repo.add(
                        draft,
                        symbol=symbol,
                        agent=agent.name,
                        run_date=run_date,
                        run_id=run_id,
                        signal=result.signal,
                    )
                    logger.info(
                        "Claim recorded" if added else "Claim already on record",
                        extra={"claim_type": draft.claim_type},
                    )
                await session.commit()
        except Exception as exc:
            logger.error("Could not record claims", extra={"error": str(exc)}, exc_info=True)
            metrics.claim_write_failures.add(1, {"agent": agent.name})

    async def _consensus(self, agent: Agent, symbol: str, run_date: date) -> Consensus:
        if not agent.claims_use_consensus or self._earnings_rows is None:
            return NO_CONSENSUS
        return consensus_on(await self._earnings_rows(symbol), run_date)

    async def _rows_behind(self, symbol: str, drafts: list[ClaimDraft | NoClaim]) -> list[dict]:
        """
        The earnings rows, which show whether an annual result is out already. Read only when
        an annual claim is about to be written. A read that fails writes nothing: a claim
        can't be corrected, and a later run can still record it.
        """
        annual = any(isinstance(d, ClaimDraft) and d.due_event == "annual_report" for d in drafts)
        if not annual or self._earnings_rows is None:
            return []
        return await self._earnings_rows(symbol)

    async def _reuse(
        self,
        agent: Agent,
        symbol: str,
        run_date: date,
        run_id: str,
        repo: AgentResultRepository,
    ) -> RunOutcome | None:
        """The last result copied to `run_date` while it is still good, else None: run."""
        policy = self._refresh.resolve(agent.name)
        if policy.max_age_days <= 0:
            return None
        stored = await repo.latest_before(agent.name, symbol, run_date)
        if stored is None:
            return None
        day, result = stored
        source = date.fromisoformat(result.get("reused_from") or day.isoformat())
        if not reusable(policy, result, source, run_date):
            return None
        if policy.on_new_report and await self._new_report_since(symbol, source):
            return None
        copied = {**result, "reused_from": source.isoformat()}
        try:
            validated = agent.result_model.model_validate(copied)
        except ValueError:  # stored under an older shape of the result
            return None
        validated = cap_confidence(validated, agent.confidence_limits)
        try:
            validated = await agent.refresh_reused(symbol, validated, run_date)
        except Exception as exc:  # the copy without the news is still good
            logger.warning("Could not refresh the reused result", extra={"error": str(exc)})
        await repo.upsert(
            agent_type=agent.name,
            symbol=symbol,
            run_date=run_date,
            run_id=run_id,
            result=validated.model_dump(mode="json"),
        )
        logger.info("Agent run reused a stored result", extra={"reused_from": source.isoformat()})
        return RunOutcome(agent.name, symbol, run_id, "reused", result=validated)

    async def _new_report_since(self, symbol: str, source: date) -> bool:
        if self._reported is None:
            return False
        try:
            latest = await self._reported(symbol)
        except Exception as exc:  # max_age_days still bounds how stale this can get
            logger.warning("Could not check for a new report", extra={"error": str(exc)})
            return False
        return latest is not None and latest >= source

    async def _record(
        self,
        outcome: RunOutcome,
        run_date: date,
        started_at: datetime,
        pipeline_run_id: str | None,
        timings: "_Timings",
        usage: RunUsage,
    ) -> None:
        """Audit-trail write. A failure here is logged but never masks the run's outcome."""
        try:
            async with self._session_factory() as session:
                AgentRunRepository(session).add(
                    AgentRun(
                        run_id=outcome.run_id,
                        pipeline_run_id=pipeline_run_id,
                        agent_type=outcome.agent,
                        symbol=outcome.symbol,
                        run_date=run_date,
                        status=outcome.status,
                        error=outcome.error,
                        started_at=started_at,
                        finished_at=utcnow(),
                        fetch_ms=timings.fetch_ms,
                        analyze_ms=timings.analyze_ms,
                        llm_calls=usage.llm_calls,
                        input_tokens=usage.input_tokens,
                        output_tokens=usage.output_tokens,
                        cost_usd=_cost(usage),
                        llm_fallbacks=usage.llm_fallbacks,
                        llm_reused=usage.llm_reused,
                    )
                )
                await session.commit()
        except Exception as exc:
            logger.error("Could not record agent run", extra={"error": str(exc)})


def _flag_fallbacks(result: AnalysisResult, usage: RunUsage) -> AnalysisResult:
    """
    A judgement the model never made must not pass for one: a rule-based fallback
    (often a neutral 0%) would otherwise be stored like any other HOLD.
    """
    if not usage.llm_fallbacks:
        return result
    noun = "judgement" if usage.llm_fallbacks == 1 else "judgements"
    reason = f"model unavailable for {usage.llm_fallbacks} {noun}: a rule-based fallback was used"
    logger.warning("Result needs review", extra={"reason": reason})
    return result.model_copy(update={"needs_review": [*result.needs_review, reason]})


@dataclass
class _Timings:
    fetch_ms: int | None = None
    analyze_ms: int | None = None


def _ms(since: float) -> int:
    return round((time.perf_counter() - since) * 1000)


def _ms_since(started_at: datetime) -> int:
    return round((utcnow() - started_at).total_seconds() * 1000)


def _cost(usage: RunUsage) -> float | None:
    """None when no call was priced (unknown model), so 0 never means 'unknown'."""
    if usage.llm_calls and not usage.cost_complete and usage.cost_usd == 0:
        return None
    return round(usage.cost_usd, 6)


def _observe(
    span: trace.Span,
    agent: str,
    status: str,
    duration_ms: int,
    usage: RunUsage,
    error: str | None,
) -> None:
    """Span attributes and metrics for one finished agent run."""
    span.set_attribute("agent.status", status)
    for key, value in _usage_fields(usage).items():
        if value is not None:
            span.set_attribute(f"llm.{key}" if key != "llm_calls" else key, value)
    if status == "failed":
        span.set_status(Status(StatusCode.ERROR, error))
    attrs = {"agent": agent, "status": status}
    metrics.agent_runs.add(1, attrs)
    metrics.agent_run_duration.record(duration_ms, attrs)
    if usage.llm_fallbacks:
        metrics.agent_fallbacks.add(usage.llm_fallbacks, {"agent": agent})


def _usage_fields(usage: RunUsage) -> dict[str, object]:
    return {
        "llm_calls": usage.llm_calls,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "cost_usd": _cost(usage),
        "llm_fallbacks": usage.llm_fallbacks,
        "llm_reused": usage.llm_reused,
    }


class SessionResultsReader:
    """ResultsReader backed by short-lived sessions (used by the recommendation agent)."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def get_for_date(
        self, symbol: str, run_date: date, agent_types: list[str]
    ) -> dict[str, dict]:
        async with self._session_factory() as session:
            return await AgentResultRepository(session).get_for_date(symbol, run_date, agent_types)
