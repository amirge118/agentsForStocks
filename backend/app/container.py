"""
Composition root — the one place that constructs concrete dependencies.

Everything else receives what it needs through constructors, which keeps
modules decoupled and lets tests swap in fakes (see tests/factories.py).
"""

import logging
import os
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import date

import anthropic
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.base import Agent, AgentContext
from app.agents.catalog import load_agents
from app.agents.outcome_review import SessionOutcomesReader
from app.agents.refresh import RefreshBook, latest_report
from app.agents.registry import AgentRegistry
from app.agents.runner import AgentRunner, SessionResultsReader
from app.core.config import Settings
from app.knowledge.openviking_store import OpenVikingStore
from app.knowledge.store import KnowledgeStore, NullKnowledgeStore
from app.llm.chain import FallbackChain, parse_chain
from app.llm.client import LLMClient
from app.llm.openai_compat import OpenAICompatibleClient
from app.llm.profiles import ProfileBook
from app.llm.provider import ALT, ANTHROPIC, LLMProvider
from app.llm.providers_catalog import alt_spec, configured, load_specs
from app.llm.quota import ProviderQuota, UsageLoader
from app.llm.recording import DbLLMCallRecorder, LedgerSpend, LedgerUsage, LLMCallRecorder
from app.llm.replies import StoredReplies
from app.llm.router import LLMRouter
from app.llm.spend import DailySpend, SpendLoader
from app.pipeline.assets import FundDetector
from app.pipeline.job_runs import JobRecorder
from app.pipeline.launcher import PipelineLauncher
from app.pipeline.lock import PipelineLock
from app.pipeline.orchestrator import PipelineOrchestrator
from app.pipeline.settlement import OutcomeSettler
from app.providers.cache import TTLCache
from app.providers.edgar import EdgarClient
from app.providers.filing_news import FilingNewsClient
from app.providers.fmp import DailyCallBudget, FmpClient
from app.providers.http import HttpClient
from app.providers.rate_limit import RateLimiter
from app.providers.retry import RetryPolicy
from app.providers.yahoo_chart import YahooChartClient
from app.providers.yfinance import Quote, YFinanceClient
from app.repositories.provider_calls import StoredCallCounter

logger = logging.getLogger(__name__)

# Requests per second per domain (SEC allows 10/s; stay well below every limit)
_RATE_LIMITS = {
    "financialmodelingprep.com": 4.0,
    "www.sec.gov": 5.0,
    "data.sec.gov": 5.0,
    "yahoo": 2.0,
    "query1.finance.yahoo.com": 2.0,  # the chart fallback (YahooChartClient)
    "feeds.finance.yahoo.com": 2.0,  # its news feed
}


@dataclass
class Container:
    settings: Settings
    refresh: RefreshBook
    registry: AgentRegistry
    agent_context: AgentContext
    knowledge: KnowledgeStore
    runner: AgentRunner
    orchestrator: PipelineOrchestrator
    launcher: PipelineLauncher
    lock: PipelineLock
    # Does the ticker exist? True / False, or None when the check can't be made now
    ticker_exists: Callable[[str], Awaitable[bool | None]]
    # Latest prices of several symbols in one request (symbols, how long it stays good)
    quotes: Callable[[Sequence[str], float | None], Awaitable[dict[str, Quote]]]
    # Daily closes of several symbols for [start, end), in one request
    daily_closes: Callable[
        [Sequence[str], date, date], Awaitable[dict[str, tuple[tuple[date, float], ...]]]
    ]
    # What was filed since the 10-K, for the stock page; None = off. Not in AgentContext on
    # purpose: it leans to bad news and would move the signals (app/providers/filing_news.py)
    filing_news: FilingNewsClient | None
    session_factory: async_sessionmaker[AsyncSession]
    http: HttpClient
    local_http: HttpClient
    llm: LLMRouter
    settler: OutcomeSettler

    def build_agent(self, name: str) -> Agent:
        return self.registry.get(name).agent_cls(self.agent_context)

    async def aclose(self) -> None:
        await self.launcher.aclose()
        await self.http.aclose()
        await self.local_http.aclose()
        await self.llm.aclose()


def build_llm_router(
    settings: Settings,
    recorder: LLMCallRecorder,
    usage: UsageLoader | None = None,
    spent: SpendLoader | None = None,
) -> LLMRouter:
    """
    Claude always; each free provider whose API key is set (app/llm/providers_catalog.py);
    the OpenAI-compatible "alt" provider when LLM_ALT_* is configured; and "chain",
    which tries them in LLM_CHAIN order. `usage` seeds the free-tier quotas from the ledger,
    `spent` the day's spend on paid calls (LLM_DAILY_BUDGET_USD, shared by every client).
    """
    spend = DailySpend(settings.llm_daily_budget_usd, spent)
    providers: dict[str, LLMProvider] = {
        ANTHROPIC: LLMClient(
            anthropic.AsyncAnthropic(
                api_key=settings.anthropic_api_key or None,
                timeout=settings.llm_timeout_seconds,
                max_retries=2,  # SDK retries 429/5xx/connection errors with backoff
            ),
            default_model=settings.llm_default_model,
            recorder=recorder,
            capture_content=settings.llm_capture_content,
            spend=spend,
        )
    }
    specs = load_specs(settings.llm_providers, settings.llm_providers_file)
    if settings.alt_llm_configured:
        specs[ALT] = alt_spec(
            settings.llm_alt_base_url,
            settings.llm_alt_model,
            input_price=settings.llm_alt_input_price,
            output_price=settings.llm_alt_output_price,
            timeout_seconds=settings.llm_alt_timeout_seconds,
        )
    for spec, key in configured(specs, _provider_keys(settings)):
        providers[spec.name] = OpenAICompatibleClient(
            base_url=spec.base_url,
            api_key=key,
            default_model=spec.model,
            name=spec.name,
            structured_mode=spec.structured_mode,
            extra_body=spec.extra_body,
            reasoning_tokens=spec.reasoning_tokens,
            quota=(
                ProviderQuota(
                    spec.name,
                    spec.limits,
                    max_wait_seconds=settings.llm_quota_max_wait_seconds,
                    load_usage=usage,
                )
                if spec.limits.bounded
                else None
            ),
            recorder=recorder,
            capture_content=settings.llm_capture_content,
            prices={spec.model: spec.price},
            spend=spend,
            timeout_seconds=spec.timeout_seconds,
        )
    # Claude without a key would only add a failed call to every chain run
    in_chain = {
        name: client
        for name, client in providers.items()
        if name != ANTHROPIC or settings.anthropic_api_key
    }
    chain = FallbackChain(parse_chain(settings.llm_chain), in_chain)
    router = LLMRouter(providers, default_provider=settings.llm_provider, chain=chain)
    if not router.configured(settings.llm_provider):
        logger.warning(
            "LLM_PROVIDER is not configured — agents will use their rule-based fallback",
            extra={"provider": settings.llm_provider},
        )
    return router


def _provider_keys(settings: Settings) -> dict[str, str]:
    """API keys by variable name: the built-in ones from settings (.env), others from env."""
    return {
        **os.environ,
        "LLM_ALT_API_KEY": settings.llm_alt_api_key,
        "GEMINI_API_KEY": settings.gemini_api_key,
        "GROQ_API_KEY": settings.groq_api_key,
        "CEREBRAS_API_KEY": settings.cerebras_api_key,
    }


def build_container(
    settings: Settings, session_factory: async_sessionmaker[AsyncSession]
) -> Container:
    rate_limiter = RateLimiter(_RATE_LIMITS)
    cache = TTLCache(ttl_seconds=settings.provider_cache_ttl_seconds)
    http = HttpClient(rate_limiter=rate_limiter, cache=cache)
    # A service on this machine: a reader waits for it, so one short attempt and a short memory
    local_http = HttpClient(
        rate_limiter=rate_limiter,
        cache=TTLCache(ttl_seconds=60),
        retry_policy=RetryPolicy(max_attempts=1, timeout_seconds=3.0),
    )
    llm = build_llm_router(
        settings,
        DbLLMCallRecorder(session_factory),
        usage=LedgerUsage(session_factory),
        spent=LedgerSpend(session_factory),
    )
    knowledge: KnowledgeStore = (
        OpenVikingStore(settings.openviking_url, settings.openviking_api_key or None)
        if settings.openviking_enabled
        else NullKnowledgeStore()
    )
    fmp = FmpClient(
        http,
        settings.fmp_api_key,
        DailyCallBudget(
            settings.fmp_daily_call_limit, counter=StoredCallCounter(session_factory, "fmp")
        ),
        statement_rows=settings.fmp_statement_rows,
        earnings_limit=settings.fmp_earnings_limit,
    )
    chart = YahooChartClient(http)
    yahoo = YFinanceClient(
        rate_limiter=rate_limiter,
        cache=cache,
        # When Yahoo refuses yfinance's crumb (cloud hosts): prices from the chart
        # endpoint, fundamentals from FMP
        fallback=chart,
        fundamentals=fmp.get_info_fields if settings.fmp_api_key else None,
    )
    fmp.use_statements(yahoo.get_statements)  # symbols FMP's plan doesn't cover
    context = AgentContext(
        yfinance=yahoo,
        fmp=fmp,
        edgar=EdgarClient(http, settings.edgar_user_agent),
        llm=llm,
        results=SessionResultsReader(session_factory),
        reasoning_model=settings.llm_reasoning_model,
        profiles=ProfileBook.from_config(settings.agent_profiles, settings.agent_profiles_file),
        outcomes=SessionOutcomesReader(session_factory),
        replies=(
            StoredReplies(session_factory, settings.llm_reuse_max_days)
            if settings.llm_reuse_max_days > 0
            else None
        ),
    )
    registry = load_agents()
    refresh = RefreshBook.from_config(settings.agent_refresh)

    async def reported(symbol: str) -> date | None:
        return latest_report(await fmp.get_earnings_surprises(symbol))

    # The consensus behind a claim comes from the same cached earnings rows the agents read
    runner = AgentRunner(
        session_factory, knowledge, refresh, reported, earnings_rows=fmp.get_earnings_surprises
    )
    orchestrator = PipelineOrchestrator(
        runner,
        registry,
        build_agent=lambda name: registry.get(name).agent_cls(context),
        max_concurrent_symbols=settings.max_concurrent_symbols,
        max_concurrent_agents=settings.max_concurrent_agents,
        is_fund=FundDetector(context.yfinance),
    )
    lock = PipelineLock(session_factory)
    return Container(
        refresh=refresh,
        settings=settings,
        registry=registry,
        agent_context=context,
        knowledge=knowledge,
        runner=runner,
        orchestrator=orchestrator,
        launcher=PipelineLauncher(orchestrator, registry, lock, JobRecorder(session_factory)),
        lock=lock,
        ticker_exists=chart.symbol_exists,
        quotes=yahoo.get_quotes,
        daily_closes=yahoo.get_daily_closes,
        filing_news=(
            FilingNewsClient(local_http, settings.ragy_url, settings.ragy_api_key)
            if settings.ragy_url
            else None
        ),
        session_factory=session_factory,
        http=http,
        local_http=local_http,
        llm=llm,
        settler=OutcomeSettler(
            session_factory, context.yfinance, benchmark=settings.outcome_benchmark
        ),
    )
