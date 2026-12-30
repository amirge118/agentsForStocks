# CLAUDE.md — agentsForStocks

> Canonical rules for Claude Code. Read this first on every session.

## Language Rules

Detailed coding standards are in `.claude/rules/` — Claude enforces these automatically:
- Python: `.claude/rules/python.md` (types, logging, secrets, testing, bandit)
- TypeScript: `.claude/rules/typescript.md` (Zod, no-any, repository pattern, no console.log)

## Quick Start

```bash
# One command on your machine: fills in what .env lacks, stack up, every agent on one symbol, report
sh infra/deploy/try.sh AAPL [--force]

# Whole stack in Docker (db → migrate → api + worker → frontend); needs .env
docker compose up --build

# On a server: HTTPS (Caddy, Let's Encrypt for $DOMAIN) + daily DB backups — docs/deploy.md
sh infra/deploy/init-env.sh && docker compose --profile https --profile backup up -d --build

# ... plus monitoring: Grafana with traces, metrics, logs and the agents dashboard (:3001)
# (set OTEL_ENABLED=true in .env)
docker compose --profile observability up --build

# Backend dependencies (runtime + test/lint tools; add requirements-knowledge.txt for OpenViking)
cd backend && pip install -r requirements-dev.txt

# Backend (FastAPI on :8000)
cd backend && uvicorn app.main:app --reload

# Frontend (Next.js on :3000)
cd frontend && npm run dev

# Apply DB migrations
cd backend && alembic upgrade head

# Does it all work? Preflight + every agent on a few symbols + a report (PASS / WARN / FAIL)
sh infra/deploy/verify.sh AAPL NVDA JPM XOM JNJ          # Docker
cd backend && python -m scripts.verify AAPL NVDA [--force] [--json report.json]

# Before a real run: check keys + connectivity to Claude, FMP, Yahoo, SEC (exit 1 = not ready)
cd backend && python -m scripts.preflight

# Run the pipeline once, now (all agents, or a subset)
cd backend && python -m scripts.run_pipeline AAPL MSFT [--agents technicals valuation] [--force]
# ... or as of a past day: point-in-time data only — use a separate DATABASE_URL
cd backend && python -m scripts.run_pipeline AAPL --date 2026-06-15

# Settle past decisions against realised prices (the daily job does it before the agents)
cd backend && python -m scripts.settle_outcomes [--symbols AAPL] [--as-of 2026-10-01]

# Track record: each agent's hit rate and alpha captured from the settled outcomes
cd backend && python -m scripts.track_report [--horizon 5|20|60] [--since 2026-09-01]

# Backtest the recommendation weights/thresholds on the settled outcomes (no model calls)
cd backend && python -m scripts.backtest_weights [--horizon 20] [--since 2026-09-01] [--top 15]

# Review stored results that predate the per-agent compliance gate (idempotent)
cd backend && python -m scripts.review_compliance [--dry-run]

# One agent's state and where to start improving it (DB only — no model or FMP calls);
# the loop: docs/agent-improvement-loop.md, every round logged in docs/agent-journal.md
cd backend && python -m scripts.agent_card recommendation [--days 30]

# Token usage and cost per agent / model / day / prompt version (from the llm_calls ledger)
cd backend && python -m scripts.token_report [--days 30] [--by model]

# Evals: accuracy, stability, faithfulness and cost of a model / prompt / skill configuration.
# Without --yes only the cost estimate is printed (a real run calls the model and costs money)
cd backend && python -m evals.run --suite scenarios --repeats 3 [--judge] [--profiles '{"*": {...}}'] --label x --yes
cd backend && python -m evals.compare evals/reports/<a>.json evals/reports/<b>.json
cd backend && python -m evals.capture --days 7     # real prompts from the ledger → evals/datasets/ledger.jsonl
cd backend && python -m evals.capture --outcomes && python -m evals.run --suite outcomes --label x --yes  # vs realised alpha

# What runs on its own, and when (everything is OFF until SCHEDULER_ENABLED=true)
cd backend && python -m scripts.schedules

# Production scheduler: API processes with RUN_SCHEDULER=false + exactly one worker
cd backend && python -m app.worker

# Run all backend tests (coverage gate: 80%; set TEST_POSTGRES_URL to include the Postgres tests)
cd backend && pytest

# Run all frontend tests (type-check, lint, unit)
cd frontend && npm run typecheck && npm run lint && npm test

# Run E2E tests
cd frontend && npm run test:e2e
```

## Architecture in One Paragraph

Frontend (Next.js 16 App Router) talks to Backend (FastAPI) via JSON REST under `/api/v1/`. Frontend has zero business logic and zero direct DB access. Backend layers: HTTP router → Pydantic schemas → `pipeline/` orchestrator → `agents/` (via `AgentRunner`) → `domain/` (pure financial logic) + `providers/` (yfinance, FMP, SEC EDGAR) + `llm/` (Claude) → `repositories/` → models/DB. Dependencies are wired once in `app/container.py` and injected through `AgentContext`. Agents run once per weekday as a dependency graph (registry), are idempotent, and store typed results in PostgreSQL.

## Non-Obvious Gotchas (Read Before Writing Code)

### 1. Mandatory Request/Response Logging (backend)
Every new backend API endpoint MUST be covered by the logging middleware. Reference: `backend/app/middleware/request_logging.py`. Redacts: `password`, `token`, `secret`, `api_key`, `authorization`. Log level: INFO for 2xx/3xx, WARNING for 4xx, ERROR for 5xx.

### 2. FUTURE_IMPROVEMENTS.md is Mandatory
For every feature request, improvement idea, or "nice to have" identified during implementation: add it to `FUTURE_IMPROVEMENTS.md` at the repo root. Use `- [ ] Description [PRIORITY]`. Never skip this.

### 3. Async SQLAlchemy 2.0 Patterns
Use `select()` (not `query()`). Use `AsyncSession` injected via `Depends(get_db_session)`. Use `selectinload`/`joinedload` for eager loading. **Test DB uses `sqlite+aiosqlite:///:memory:`** — do NOT assume PostgreSQL in tests. See `backend/tests/conftest.py` for fixture pattern.

### 4. Agent Idempotency — Non-Negotiable
Every agent run MUST be idempotent. `AgentRunner` enforces it: it skips an (agent, symbol, market date) that already has a result and writes through `AgentResultRepository.upsert`. Never write results from inside an agent. Every execution (including failures) is also recorded in `agent_runs`. Use `market_today()` from `app/core/clock.py`, never `date.today()`. A new date doesn't always mean a new run: while an agent's result is still good under its policy in `app/agents/refresh.py` (`AGENT_REFRESH` overrides), the runner copies it to today (`reused`) without fetching data or calling a model. A new agent needs a line in that table. A daily agent's result stored before that day's 16:00 ET close is replaced by the first run after the close, so a morning run can't keep the close from being analysed.

### 5. External API Rate Limiting
All calls to `yfinance`, financial APIs, or any external service MUST go through `app/providers/` (`HttpClient` / `YFinanceClient`), which provide:
- Exponential backoff + retry on transient errors only (3 attempts, 1s/2s/4s)
- Per-domain rate limiting (`RateLimiter`, limits in `app/container.py`)
- Timeout of 10s max per request, plus a TTL cache shared by all agents
FMP calls also count against `DailyCallBudget` (free tier = 250/day), kept in the `provider_calls` table so a restart or a second process can't reset it. FMP is called on `/stable/<endpoint>?symbol=` (the old `/api/v3/` is closed to new accounts); an endpoint outside the plan (HTTP 402 — on the free plan: transcripts, institutional ownership) returns no data instead of failing the agent. When yfinance can't get prices (Yahoo refuses its crumb on cloud hosts), `YahooChartClient` (`providers/yahoo_chart.py`) fills in history and the quote; data with no chart equivalent (earnings dates, insider trades, news) comes back empty, so the agent runs on with a data gap. When `info` comes back without a market cap (a quote-only answer), `FmpClient.get_info_fields` fills the fundamentals under yfinance's names and units (`providers/fmp.py` `to_info_fields`: D/E in percent, margins and growth as fractions); yfinance's own values always win. Each statement endpoint is fetched once per symbol whatever `limit` an agent asks (`FMP_STATEMENT_ROWS`), and an endpoint that answered 402 isn't asked again: about 12 FMP calls per symbol per run — 60 of the 250 free calls for the 5-symbol watchlist. Free fallbacks from SEC EDGAR: insider trades from Form 4 (sentiment) and the 8-K earnings release when there is no transcript (growth). A missing field is no evidence: never default it to 0 in a calculation or a prompt — keep it `None` and show N/A (`formatting.num` / `pct`; see the fundamentals vote, `valuation.summarize`, the risk agent). Claude is called only through `app/llm/client.py` (structured outputs).

### 6. TanStack Query v5 Patterns
Use `isPending` for loading skeletons (NOT `isLoading` — that's v4). Get query client via `useQueryClient()` hook. On mutation success: `invalidateQueries`. On mutation error: `toast({ variant: "destructive" })`.

### 7. No Direct `fetch` in Components
Use `get`/`post`/`put`/`del` from `@/lib/api/client.ts`. Never call `fetch()` directly from components or hooks.

### 8. Finance Number Formatting
- Currency: `toLocaleString("en-US", { style: "currency", currency: "USD" })`
- Percentages: `${n >= 0 ? "+" : ""}${n.toFixed(2)}%`
- Prices: `font-mono` class; numeric tables: `tabular-nums`
- Gain: `text-ok` / `bg-ok-soft`. Loss: `text-bad` / `bg-bad-soft` (`toneClasses()` in `lib/format.ts`)
- Mono (Atkinson Hyperlegible Mono, tabular, slashed zero) is for what was measured: prices, scores, tokens, ids, times — never a label, a head or a button

### 9. API Contract Workflow
After changing a backend schema or route: `cd backend && python -m scripts.export_openapi`, then `cd frontend && npm run generate:api`. `tests/integration/test_openapi_contract.py` fails while `frontend/openapi.json` is stale, and `npm run typecheck` fails while a Zod schema in `src/types/api.ts` no longer matches the generated types.

### 10. Authentication
- Backend: every `/api/v1` route requires `X-API-Key` (keys in `API_KEYS`, checked in `app/api/auth.py`; `/health` is public). Settings refuses to start without keys in every environment; the only opt-out is an explicit `ALLOW_NO_AUTH=true` (refused when `ENVIRONMENT=production`). A non-production environment also refuses a `DATABASE_URL` whose database is the production one (`agentsforstocks`) unless `ALLOW_PRODUCTION_DB=true`; the default dev database is `agentsforstocks_dev`. New routers go under `api_router`, so they inherit the check.
- Frontend: the browser never sees the key. It calls the same-origin proxy `src/app/api/backend/[...path]/route.ts`, which adds `BACKEND_API_KEY` from server-only env (`src/lib/server/env.ts`, `import "server-only"`). The dashboard itself is protected by Basic auth in `src/proxy.ts` (Next 16 "proxy", formerly middleware) (`DASHBOARD_PASSWORD`; required under `next start`).
- The proxy only forwards writes that are same-origin and `application/json` (CSRF protection — Basic-auth credentials are sent by the browser automatically).

### 11. Every LLM Call Is Measured — Keep It That Way
`LLMClient.generate` records each request (success or failure) in `llm_calls`: tokens, cost (`app/llm/pricing.py` — add a price when you add a model), latency, `prompt_version` (hash of the system prompt) and, with `LLM_CAPTURE_CONTENT=true`, the exact prompt and reply. Always pass `prompt_name=`; agents go through `Agent.judge()`, which does. On `LLMError`, call `note_fallback()` so the run's `llm_fallbacks` is counted. Paid calls stop for the day at `LLM_DAILY_BUDGET_USD` (`app/llm/spend.py`; a new paid client takes the shared `DailySpend`).

### 12. Run Context in Logs
`AgentRunner` and `PipelineOrchestrator` bind `pipeline_run_id` / `run_id` / `agent` / `symbol` in contextvars (`app/core/context.py`); `ContextFilter` adds them to every log line. Don't pass these ids through `extra=` by hand. Log extras are redacted by whole word (`api_key`, `access_token`), so `input_tokens` stays readable.

### 13. Observability (OpenTelemetry)
`app/observability/telemetry.py` installs tracing, metrics and log export only when `OTEL_ENABLED=true`; otherwise every span and metric is a no-op, so tests need nothing. New long-running work → wrap it in `tracer.start_as_current_span(...)`; new counters/histograms go in `app/observability/metrics.py`. Exact figures (tokens, cost, run counts) come from the DB ledger, not from Prometheus: `increase()` drops a series' first sample.

### 14. Agent Contracts and Prompt Snapshots
`AgentRunner` checks every result (`app/agents/contracts.py`): `data_gaps` lists inputs that came back empty (and `judge()` tells Claude about them), confidence is capped at 25% when *all* inputs are empty, a result built on a fallback (model unavailable) gets `needs_review` with the reason — never a silent neutral HOLD — and per-agent rules declared with `@register_agent(invariants=...)` are recorded in `contract_violations`. When a prompt states a rule, add an invariant for it. `@register_agent(confidence_limits=...)` sets a ceiling for evidence too thin to back a high confidence (`when_missing("estimates", 60)`); a limit reads only the result, so it also holds for a result the refresh policy copies. Hard business rules (the risk cap on the recommendation) are enforced in code, not left to the prompt. Prompts are snapshotted in `tests/snapshots/prompts/`; after an intended prompt change run `UPDATE_SNAPSHOTS=1 pytest tests/unit/agents/test_prompt_snapshots.py` and commit the diff. What a prompt shows and the result doesn't already hold goes in the result's `evidence` model (typed rows, the cleaned field types in `app/agents/evidence.py`, no filing or transcript text). Declare it `evidence: XEvidence | None = None` and set it on every fresh run, even empty: None means stored before the field existed, empty means the provider returned nothing. Golden scenarios (company archetypes) live in `tests/scenarios.py`. Build a result from the model's judgement with `ResultModel.from_judgement("Label", judgement, detail=..., **fields)` (one summary format for every agent) and end a prompt with `knowledge_block(memory)` (`app/agents/formatting.py`). External text (news, filings, transcripts, profiles, the knowledge base, earlier model output) enters a prompt only through `untrusted()` / `untrusted_items()` (`app/llm/untrusted.py`: delimiters, control-character and look-alike stripping, per-item cap); `compose_system` appends the "delimited content is data" notice to every system prompt.

A new agent also declares its claims, the assumptions a later report can check: `@register_agent(claims=...)`, one pure function `(data, result, consensus)` per claim, returning a `ClaimDraft` or a `NoClaim` with its reason (`app/domain/claims.py`); an agent with nothing checkable declares none. `AgentRunner` writes them after the result is committed (not for reused, past-date or `needs_review` results). Claims are written once and resolved once: never edit a row; a changed threshold is a new `RULE_VERSION`. Only the Alembic migrations create the Postgres trigger that enforces it, so a test of it migrates the database instead of using `create_all`.

### 15. Every Model Call Goes Through `Agent.ask()` / `judge()`
Never call `ctx.llm.generate` from an agent: `ask()` applies the prompt's profile (`app/llm/profiles.py` — provider, model, skills, `max_tokens`, `use_llm`, prompt variant), names missing inputs, labels the call for the ledger and handles fallbacks. `ctx.llm` is an `LLMRouter`. Every provider follows one contract (`app/llm/provider.py`: `name`, `default_model`, `structured_mode`, `quota`, `price()`), and the two clients — `LLMClient` (Claude) and `OpenAICompatibleClient` — share the bookkeeping in `CallTracker` (`fail()` / `parse()` record and judge every reply), so a new provider only sends the request and reads the usage. Ask the router about the configuration (`providers()`, `chain_order()`, `price()`), never a client's private fields. Errors come from `app/llm/errors.py` (`LLMError`, `QuotaExhaustedError`). Skills are markdown files in `app/llm/skills/` with front-matter; they are off by default — enable one per agent via `AGENT_PROFILES` and measure it with the evals first.

### 16. Change Prompts, Models and Skills Through the Evals
Ready-made experiments live in `evals/presets/` (`--profiles @evals/presets/haiku55.json`); prompt variants are `app/llm/prompts/<agent>_v2.md`, selected with a profile's `prompt`. A prompt, model or skill change ships with an eval report: run `python -m evals.run` on the current and the new configuration (`--profiles` / `--label`) and compare them with `evals.compare`. CI runs the harness offline only (`tests/unit/test_evals.py`); live runs are manual and need `ANTHROPIC_API_KEY`. New scenario cases go in `evals/cases.py`; label a case only when the data make the right signal unambiguous.

### 17. Free Tiers First, Through the Chain
`LLM_PROVIDER=chain` sends each call along `LLM_CHAIN` (`app/llm/chain.py`): Gemini → Groq → Cerebras (`app/llm/providers_catalog.py`, on when their `*_API_KEY` is set) → Claude Haiku 5.5. Each free provider has a `ProviderQuota` (`app/llm/quota.py`): a call that won't fit its RPM/TPM within `LLM_QUOTA_MAX_WAIT_SECONDS`, or its daily limit, is skipped without being sent, and a 429 cools the provider down instead of retrying. Daily counts are seeded from `llm_calls.provider`, so record the provider on every call. Model ids and quotas change often: override them in `LLM_PROVIDERS` and confirm with `python -m scripts.preflight`, which checks each model id against the provider's `/models`. Groq and Cerebras use `json_object` mode (schema in the system prompt), so every reply is still validated by Pydantic. Where it shows: `GET /api/v1/llm/providers` (chain order, limits, use today from the ledger) and the Tokens & cost page, `/llm/usage?group_by=provider` and `token_report --by provider`, and the Grafana "Model providers" row (calls per provider, use today, chain fall-throughs).

### 18. Dependency Versions Come From the Registry, Never From Memory
Model training data lags the registries, so a version "remembered" is usually a release or a major behind.
- Before adding or bumping a dependency, look up the current release: `npm view <pkg> version peerDependencies` / `pip index versions <pkg>` — and check it fits its peers (`npm ls`, `pip check`).
- Pin exactly (`==` / no `^`) and commit the lockfile; let Dependabot propose later bumps.
- Holding a dependency back is a decision, not a default: write the reason in `FUTURE_IMPROVEMENTS.md` (Dependencies) and add an `ignore` for it in `.github/dependabot.yml` (see aiosqlite, TypeScript 7).
- A major upgrade ships with evidence: the CI commands below green, the official codemod/upgrade tool where one exists (reviewed, not trusted blindly — `@tailwindcss/upgrade` renamed cva variant keys), and a before/after screenshot comparison when it touches the UI.

### 19. Design Skills (`.claude/skills/`)
Two design skills are vendored in the repo (sources and update steps: `.claude/skills/VENDORED.md`):
- `hallmark` — the design system for the dashboard. Its description says to use it on an existing design only when the user names it; the owner has named it for this project, so UI work on the dashboard follows it (`/hallmark redesign <path>`, `/hallmark audit <path>`). Port its HTML/CSS output into Tailwind 4 tokens and React components; its floor rules (tokens only, no `transition: all`, `:focus-visible` everywhere, ...) apply to all frontend code.
- `scroll-craft` — scroll-driven storytelling pages (e.g. a per-symbol analysis story). Use its taste and verification rules; don't drop its vanilla-JS engine into React-owned DOM.
- Charts follow the `dataviz` skill. Every frontend PR attaches desktop and mobile screenshots (Playwright).

### 20. Scheduled Jobs Are Off Until Turned On
Nothing runs on its own unless `SCHEDULER_ENABLED=true` (default false: the app isn't live, and a run costs FMP and LLM quota). Every job is in one table, `jobs()` in `app/agents/scheduler.py`, each with a crontab setting in New York time; an empty value turns that job off:

| Job | Setting (default) | What it does |
|---|---|---|
| `daily_pipeline` | `PIPELINE_SCHEDULE` (`30 18 * * mon-fri`) | full pipeline for the watchlist |
| `nightly_maintenance` | `MAINTENANCE_SCHEDULE` (`15 3 * * *`) | prune `llm_calls` past `LLM_CALL_RETENTION_DAYS` |

A job due while the host slept (a laptop at 16:30 ET) runs when it wakes, up to 16 hours late (`MISFIRE_GRACE`); several missed runs coalesce into one. Where they run: `RUN_SCHEDULER=true` runs them in the API process (development); in production `RUN_SCHEDULER=false` on the API plus one `python -m app.worker` (which idles while the switch is off). `/health` reports the scheduler as `disabled`, `external`, `ok` or `stopped`, and — with the switch on — each job's latest due run from `job_runs` (`ok`, `running`, `partial`, `failed`, `missed`; a miss is logged once a day). Every run of the pipeline (daily, its retries, manual) holds `PipelineLock` (`app/pipeline/lock.py`, a Postgres advisory lock): a manual run during another gets 409. Failed agent runs are retried later that day with everything downstream of them (`app/pipeline/retry.py`, `PIPELINE_RETRY_*`). Outside the app, only CI (push/PR) and Dependabot (weekly PRs) are scheduled. A new job goes in `jobs()` and `build_scheduler`, with its own `*_SCHEDULE` setting.

### 21. Funds (ETFs) Skip the Company Agents
A fund has no 10-K, statements, earnings or moat. `@register_agent(company_only=True)` marks the agents that analyse a company (fundamentals, valuation, moat, financial_history, growth, earnings, institutional, risk, broad_analysis, the recommendation and outcome_review); for a symbol whose `quoteType` is ETF or MUTUALFUND (`app/domain/assets.py`, set by yfinance, the Yahoo chart's `instrumentType` or FMP's `isEtf`) the orchestrator runs only the others (market_scanner, technicals, sentiment) and reports the rest as `skipped` — not recorded in `agent_runs`. The FMP fundamentals fill is not fetched for a fund. A new agent that reads company filings must set `company_only=True`.

### 22. Valuation Uses the Company's Own Numbers
`app/domain/valuation.py`: growth from the FMP revenue history (CAGR + latest year, 0-25%), a CAPM discount rate from beta (7-13%), owner earnings with maintenance capex ≈ D&A as the cash flow, DCF bear/base/bull around them plus sector EV/EBITDA, and a reverse DCF (`implied_growth`). There is no haircut: the 20% margin-of-safety threshold is the only conservatism. The live calibration is pinned in `tests/unit/domain/test_valuation.py` (AAPL vs MSFT, 2026-10-26); a change that moves it ships with an eval report.

## Key File Map

| What you need | Where |
|---|---|
| Agent classes (one file per agent) | `backend/app/agents/` — register in `agents/catalog.py` |
| Agent contract / run lifecycle | `backend/app/agents/base.py` / `backend/app/agents/runner.py` |
| Agent registry (deps, weights, order) | `backend/app/agents/registry.py` |
| Decision outcomes (forward returns vs benchmark, 5/20/60 sessions) | `backend/app/domain/outcomes.py`, `backend/app/pipeline/settlement.py`, table `decision_outcomes` |
| Testable assumptions behind results (version 1 rules, ADR-0001 §1), table `claims` | `backend/app/domain/claims.py`, `backend/app/repositories/claims.py`, the claim functions beside each agent's invariants |
| Lessons from settled calls + track record (point-in-time) | `backend/app/agents/outcome_review.py` → `AgentContext.outcomes` → recommendation prompt |
| Track record read side (API, page, card) | `backend/app/api/v1/endpoints/outcomes.py`, `GET /symbols/{symbol}/outcomes`, `frontend/src/components/features/outcomes/`, `stocks/track-record-card.tsx` |
| "New since the annual report" on the stock page: read from the local ragy service (off unless `RAGY_URL` is set). For a person only: it leans to bad news, so it must never enter `AgentContext` or a prompt | `backend/app/providers/filing_news.py`, `GET /symbols/{symbol}/filing-news`, `stocks/filing-news-card.tsx` |
| Point-in-time providers (runs of a past date: no data from after it) | `backend/app/providers/point_in_time.py`, applied by `AgentRunner(as_of=)` when the orchestrator runs a date before today |
| Plans for larger features | `docs/plans/` |
| Improving one agent: the loop, the agent card, the journal | `docs/agent-improvement-loop.md`, `backend/app/ops/agent_card.py` (`scripts.agent_card`), `docs/agent-journal.md` |
| Pipeline orchestration + scheduler | `backend/app/pipeline/orchestrator.py`, `backend/app/agents/scheduler.py`, `backend/app/worker.py` |
| Preflight / manual runs | `backend/app/ops/`, `backend/scripts/preflight.py`, `backend/scripts/run_pipeline.py` |
| Pure financial logic | `backend/app/domain/` |
| External data clients (rate limit, retry, cache) | `backend/app/providers/` |
| Claude client + system prompts | `backend/app/llm/client.py`, `backend/app/llm/prompts/*.md` |
| Model providers: contract, router, chain, free tiers, quotas | `backend/app/llm/provider.py`, `router.py`, `chain.py`, `providers_catalog.py`, `quota.py`, `openai_compat.py` |
| Remote MCP data sources (FactSet, S&P, ...) | `backend/app/llm/mcp.py` → `Agent.judge(mcp_servers=...)` |
| DB access | `backend/app/repositories/` |
| Watchlist (DB table; `WATCHLIST` env only seeds it once, migration 0005) | `backend/app/repositories/watchlist.py`, `backend/app/api/v1/endpoints/watchlist.py` |
| Portfolio ledger, API only — no screen shows or takes the user's money (UI removed 2026-12-26) (transactions → cash, holdings, P/L; amounts never in a prompt, a log or the repo) | `backend/app/domain/portfolio.py`, `backend/app/repositories/portfolio.py`, `backend/app/api/v1/endpoints/portfolio.py`, `docs/plans/portfolio.md` |
| Dependency wiring | `backend/app/container.py` |
| Migrations | `backend/alembic/` (`alembic upgrade head`) |
| Server deployment (runbook, Caddy, backups, `.env` generator) | `docs/deploy.md`, `infra/caddy/`, `infra/backup/`, `infra/deploy/init-env.sh` |
| FastAPI routers | `backend/app/api/v1/endpoints/` |
| Pydantic schemas | `backend/app/schemas/` |
| SQLAlchemy models | `backend/app/models/` |
| Logging middleware | `backend/app/middleware/request_logging.py` |
| Frontend API client | `frontend/src/lib/api/client.ts` |
| Frontend custom hooks | `frontend/src/lib/hooks/` |
| TypeScript response types | `frontend/src/types/` |

## Directory Conventions

```
backend/
  app/
    agents/           # One file per agent + base.py, runner.py, registry.py, catalog.py, scheduler.py
    pipeline/         # orchestrator.py — runs the agent dependency graph per symbol
    domain/           # Pure functions: valuation, technicals, scoring, ... (no I/O)
    providers/        # yfinance / FMP / EDGAR clients + http, retry, rate_limit, cache
    llm/              # LLMClient + prompts/<agent>.md
    knowledge/        # KnowledgeStore protocol, OpenViking + null implementations
    repositories/     # SQL lives here only
    api/v1/endpoints/ # FastAPI routers
    schemas/          # Pydantic request/response models
    models/           # SQLAlchemy models (AgentResult, AgentRun, LLMCall, WatchlistItem)
    middleware/       # request_logging.py
    container.py      # Composition root
  tests/
    unit/             # pytest unit tests (mock all external deps)
    integration/      # pytest integration tests (test API endpoints)

frontend/
  openapi.json        # API contract, exported from the backend (python -m scripts.export_openapi)
  src/
    app/              # Next.js App Router pages (keep thin)
    components/
      features/       # Domain components (agents/, stocks/, dashboard/)
      features/common/ # query-states.tsx: Loading / LoadError / Empty — use them for every query
      ui/             # Shadcn primitives (never hand-roll)
    lib/
      api/            # client.ts (only place with fetch) + repositories.ts + repository-context
      hooks/          # TanStack Query hooks (queries.ts) + use-toast
    types/            # openapi.d.ts (generated) + api.ts (Zod schemas, checked against it)
  e2e/                # Playwright specs (API mocked with page.route)
```

## Dark Theme Tokens (Hallmark "Console")

Tokens live in `frontend/src/app/globals.css` (`@theme`); never write a raw colour (`zinc-*`, `green-*`, hex) — sloplint and the Hallmark floor reject it.

| Token | Use |
|---|---|
| `bg-paper` | Page canvas |
| `bg-paper-2` | Cards, panels |
| `bg-paper-3` | Deepest step: table headers, inputs, code, the top bar |
| `border-rule` / `border-rule-2` | Hairline borders / the selected row, outline controls |
| `text-ink` / `text-ink-2` / `text-muted` | Primary / secondary / labels |
| `bg-accent text-accent-ink` | Amber: the one primary action, the current place, a person |
| `text-cool` / `bg-cool-soft` | Blue: an instrument (a reading, a version) |
| `text-ok` / `text-bad` (+ `bg-ok-soft` / `bg-bad-soft`) | Gain / loss and status only |

Radii: `rounded-card` (10px) for panels, `rounded-control` (6px) for controls, `rounded-chip` (4px) for badges. No shadows. Fonts: IBM Plex Sans Hebrew (`font-sans`), Atkinson Hyperlegible Mono (`font-mono`), both via `next/font` in `layout.tsx`.

Card pattern: `rounded-card border border-rule bg-paper-2`

## CI

`.github/workflows/ci.yml` runs on every push to main and every PR — keep it green:
- **backend**: ruff, black, bandit, pip-audit, pytest (SQLite + a PostgreSQL 16 service; deprecation warnings are errors), `alembic upgrade/check/downgrade` on Postgres.
- **frontend**: `npm ci`, generated API types up to date, typecheck (Zod ↔ OpenAPI), lint, `npm audit`, Jest with coverage, Playwright E2E on the production build.
- **docker**: builds both images and brings the whole stack up with Docker Compose, then smoke-tests health, auth, the proxy and a manual run.
Dependabot (`.github/dependabot.yml`) opens weekly update PRs for pip, npm, Docker base images and GitHub Actions.
Run the same commands locally before pushing.

## Testing Requirements

- Backend: pytest, 80%+ coverage, `@pytest.mark.asyncio`, mock yfinance and all external APIs.
- Frontend: Jest + React Testing Library, test loading/error/success states. Playwright for E2E.
- Pyramid: 70% unit / 20% integration / 10% E2E.
- Every new file under `backend/app/` MUST have a corresponding test file before merging.
- Coverage must remain ≥ 80% (enforced by `--cov-fail-under=80`).
- Never mark a feature complete without tests.
- Agent tests: build agents with `tests/factories.make_context()` (fake providers + `FakeLLM`); test the run lifecycle through `AgentRunner` and assert on DB state.
- Concurrent pipeline tests must use the `concurrent_session_factory` fixture (the in-memory DB shares one connection between sessions).

## Commit Format

```
<type>(<scope>): <subject>
```
Types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `perf`, `ci`
Scopes: `agents`, `stocks`, `scheduler`, `api`, `frontend`, `db`, `infra`
Example: `feat(agents): add MarketScannerAgent with sector rotation logic`

## AI dev team

Config: `.claude/dev-team.json`; status: `docs/STATUS.md`; backlog: `docs/BACKLOG.md`; use `/team-lead` or `/team-lite`.
Production is the Docker Compose stack on the Mac, and `backend/.env` points at its database: commands that reach it need the user's approval (see `environments` in the config).

## Standing approvals (granted by the user on 2026-12-08)

- Agents may commit on their own feature branches.
- Agents may push feature branches and open PRs without asking each time.
- The team-lead may merge approved PRs (green CI, QA approval, and security approval when it applies) into `main` without asking each time.

The user granted the push and merge approvals knowingly, as an exception to their global rule that standing approvals do not cover pushing or merging to the default branch.

Never: force push, direct push to `main`, merging to `main` without green CI and QA approval, deleting branches others own, and any action against production without the user's approval.
