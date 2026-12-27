"""
Application settings loaded from environment variables.
All values have defaults so the app starts without a .env file (useful in CI).
"""

from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

MIN_API_KEY_LENGTH = 32
# The database name of the production stack (docker-compose.yml and infra/deploy/init-env.sh
# both default to it). A non-production environment refuses it unless ALLOW_PRODUCTION_DB.
PRODUCTION_DB_NAME = "agentsforstocks"


class Settings(BaseSettings):
    # hide_input_in_errors: a ValidationError would otherwise print the input values
    # (API keys, the DATABASE_URL password, provider keys) into logs and tracebacks
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    # Every environment refuses to start without API keys (fail closed); see allow_no_auth
    environment: Literal["development", "test", "production"] = "development"

    # API authentication: comma-separated keys accepted in the X-API-Key header.
    # Generate one with: python -c "import secrets; print(secrets.token_urlsafe(32))"
    api_keys: str = ""
    # Explicit opt-out for a throwaway local setup: start with no keys and no auth.
    # Refused when ENVIRONMENT=production; has no effect once API_KEYS is set.
    allow_no_auth: bool = False
    # A non-production environment refuses a DATABASE_URL that names the production
    # database (PRODUCTION_DB_NAME). Set true only to knowingly work on production data.
    allow_production_db: bool = False

    # Logging: "text" for development, "json" (one object per line) for production
    log_format: Literal["text", "json"] = "text"
    log_level: str = "INFO"

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/agentsforstocks_dev"

    # Anthropic Claude
    anthropic_api_key: str = ""
    # Cheap + fast model for per-agent judgements; stronger model for the final recommendation
    llm_default_model: str = "claude-haiku-4-5"
    llm_reasoning_model: str = "claude-sonnet-4-6"
    llm_timeout_seconds: float = 30.0
    # Default provider for every agent prompt: "anthropic" (Claude), "chain" (free
    # providers first, see LLM_CHAIN), one free provider ("gemini", "groq", "cerebras")
    # or "alt" (below). Per-agent choices go in AGENT_PROFILES — see app/llm/profiles.py
    llm_provider: str = "anthropic"
    # Fallback order for provider "chain": each step is provider[:model]; steps whose
    # provider has no API key are skipped (app/llm/chain.py)
    llm_chain: str = "gemini,groq,cerebras,anthropic:claude-haiku-5-5"

    # Free tiers (app/llm/providers_catalog.py) — each joins once its key is set
    gemini_api_key: str = ""
    groq_api_key: str = ""
    cerebras_api_key: str = ""
    # Overrides for those providers (model, quotas, ...) or extra ones (JSON, inline/file)
    llm_providers: str = ""
    llm_providers_file: str = ""
    # A free provider that would need a longer wait for its rate limit is skipped. The
    # pipeline runs in the background, so it waits: free tiers allow ~10-30 calls a
    # minute and a 5-symbol run makes ~70 calls (with 5 s, 47 of 70 fell back; with
    # 60 s, none did — the run takes ~6 minutes)
    llm_quota_max_wait_seconds: float = 60.0
    # Paid model calls (Claude, a priced alt provider) stop for the market day once
    # they have cost this much; agents then fall back and are marked needs_review.
    # 0 = no cap. Today's free chain costs $0; a day on Claude Haiku ≈ $0.15
    llm_daily_budget_usd: float = 2.0
    # The same prompt reuses the model's stored reply for this many days instead of calling
    # it again (app/llm/replies.py); --force always calls. 0 = always call
    llm_reuse_max_days: int = 30

    # A second, cheaper provider: any OpenAI-compatible chat-completions API with
    # JSON-schema outputs (Gemini, OpenRouter, DeepSeek, a local Ollama, …)
    llm_alt_base_url: str = ""
    llm_alt_api_key: str = ""
    llm_alt_model: str = ""
    # USD per million tokens, for the ledger's cost column (0 = free tier / local)
    llm_alt_input_price: float = 0.0
    llm_alt_output_price: float = 0.0
    llm_alt_timeout_seconds: float = 60.0

    # Agent profile overrides (JSON, inline and/or a file) — provider, model, skills,
    # max_tokens, use_llm per prompt. Example: {"news_sentiment": {"provider": "alt"}}
    agent_profiles: str = ""
    agent_profiles_file: str = ""
    # How often each agent really runs on a symbol (JSON), over app/agents/refresh.py's table
    agent_refresh: str = ""
    # Ledger (llm_calls): keep the exact prompt and reply text of every call, for review
    # and evals; rows older than the retention window are deleted daily by the worker
    llm_capture_content: bool = True
    llm_call_retention_days: int = 90

    # OpenTelemetry (traces, metrics, logs over OTLP/HTTP). The exporters read the
    # standard OTEL_EXPORTER_OTLP_ENDPOINT / OTEL_EXPORTER_OTLP_HEADERS variables.
    otel_enabled: bool = False

    # OpenViking — knowledge/memory layer
    openviking_url: str = "http://localhost:1933"
    openviking_api_key: str = ""
    openviking_enabled: bool = True

    # External financial data
    alpha_vantage_key: str = ""
    fmp_api_key: str = ""
    fmp_daily_call_limit: int = 250  # FMP free tier
    # Rows per FMP request: the free plan answers a `limit` above 5 with HTTP 402 and no
    # data. On a paid plan, raise FMP_EARNINGS_LIMIT to 9 for the full 8-quarter window
    fmp_statement_rows: int = 5
    fmp_earnings_limit: int = 5
    # SEC requires a descriptive User-Agent with contact info
    edgar_user_agent: str = "agentsForStocks research@agentsforstocks.com"
    # Local ragy service (app/providers/filing_news.py): "new since the annual report" on
    # the stock page. Empty URL = off, and the page has no such card. No agent reads it
    ragy_url: str = ""
    ragy_api_key: str = ""
    # Same-day reruns and agents sharing a data point hit the cache instead of the API
    provider_cache_ttl_seconds: int = 6 * 60 * 60

    # Scheduled jobs (app/agents/scheduler.py) — OFF by default: nothing runs on its own
    # until SCHEDULER_ENABLED=true. Each job's timing is a crontab line in New York time;
    # an empty value turns that one job off. `python -m scripts.schedules` lists them.
    scheduler_enabled: bool = False
    pipeline_schedule: str = "30 18 * * mon-fri"  # full pipeline, after the US close
    maintenance_schedule: str = "15 3 * * *"  # prune the llm_calls ledger
    # Agent runs that fail in the daily run (a provider down) are retried this many
    # times, this many minutes apart, with everything downstream of them. 0 = no retry
    pipeline_retry_attempts: int = 2
    pipeline_retry_delay_minutes: int = 30
    # Where the scheduler lives: inside the API process (development), or — in production,
    # RUN_SCHEDULER=false on the API — in exactly one `python -m app.worker`.
    run_scheduler: bool = True
    # Initial watchlist, comma-separated (WATCHLIST=AAPL,MSFT). Only seeds the `watchlist`
    # table once (migration 0005); after that the list is managed through /api/v1/watchlist.
    watchlist: str = "AAPL,MSFT,NVDA,GOOGL,AMZN"
    max_concurrent_symbols: int = 2
    max_concurrent_agents: int = 4
    # Outcome settlement: alpha of every decision is measured against this ticker
    outcome_benchmark: str = "SPY"

    @property
    def watchlist_symbols(self) -> list[str]:
        return [s.strip().upper() for s in self.watchlist.split(",") if s.strip()]

    @property
    def api_key_list(self) -> list[str]:
        return [k.strip() for k in self.api_keys.split(",") if k.strip()]

    @property
    def alt_llm_configured(self) -> bool:
        return bool(self.llm_alt_base_url and self.llm_alt_model)

    @property
    def auth_enabled(self) -> bool:
        return bool(self.api_key_list)

    @model_validator(mode="after")
    def _check_api_keys(self) -> "Settings":
        production = self.environment == "production"
        if production and self.allow_no_auth:
            raise ValueError("ALLOW_NO_AUTH is not allowed when ENVIRONMENT=production")
        if not self.api_key_list and not self.allow_no_auth:
            where = " when ENVIRONMENT=production" if production else ""
            hint = "" if production else " (or ALLOW_NO_AUTH=true for a throwaway local setup)"
            raise ValueError(f"API_KEYS must be set{where}{hint}")
        weak = [k for k in self.api_key_list if len(k) < MIN_API_KEY_LENGTH]
        if weak:
            raise ValueError(f"API keys must be at least {MIN_API_KEY_LENGTH} characters")
        return self

    @model_validator(mode="after")
    def _check_production_database(self) -> "Settings":
        if self.environment == "production" or self.allow_production_db:
            return self
        try:
            url = make_url(self.database_url)
        except ArgumentError:
            return self  # not a URL: the engine fails on it, nothing to compare
        # The asyncpg dialect lets ?database= / ?dbname= override the path, so every
        # name the URL can resolve to is checked, not just the path
        names = [url.database or ""]
        for key in ("database", "dbname"):
            value = url.query.get(key, ())
            names.extend([value] if isinstance(value, str) else value)
        # The URL carries credentials: name the setting, never echo its value
        if any(n.strip().lower() == PRODUCTION_DB_NAME for n in names):
            raise ValueError(
                f"DATABASE_URL names the production database ({PRODUCTION_DB_NAME}) "
                f"but ENVIRONMENT={self.environment}: use a development database, "
                "or set ALLOW_PRODUCTION_DB=true to work on production data on purpose"
            )
        if not url.get_backend_name() == "sqlite" and not any(n.strip() for n in names):
            # No name: asyncpg falls back to PGDATABASE or the user name, unknowable here
            raise ValueError(
                "DATABASE_URL has no database name; name a development database "
                "(an implicit one could resolve to the production database)"
            )
        return self


settings = Settings()
