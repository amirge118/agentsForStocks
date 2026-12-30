<div dir="rtl">

# ארכיטקטורה: agentsForStocks (מצב קיים)

| שדה | ערך |
|---|---|
| סוג המסמך | תיעוד המערכת כפי שהיא, לא תכנון מחדש (אימוץ פרויקט קיים) |
| נכון ל- | 2026-12-08, ענף `feat/agents-health-fixes`, HEAD `0742bdd` |
| שיטה | קריאת קוד ומסמכים בלבד. לא הורצו docker, alembic, psql או סקריפטים של ה-backend |
| החלטות שנבחרו | `docs/adr/0000-existing-stack.md`, ולאתר המידע [`docs/adr/0001-information-site-data.md`](adr/0001-information-site-data.md) ו-[`docs/adr/0002-home-and-sector-reads.md`](adr/0002-home-and-sector-reads.md) |

**סימון:** כל טענה משמעותית מצוטטת לקובץ (ושורה כשזה חשוב). מה שמסומן **[הסקה]** נגזר מהקוד ולא כתוב במפורש בשום מקום.

---

## 1. בשורה אחת

מערכת למשתמש יחיד שמריצה כל יום מסחר 14 סוכנים על כל מניה ב-watchlist, שופטת את הנתונים בעזרת מודל שפה, מחשבת המלצה משוקללת BUY / HOLD / SELL, שומרת הכל ב-PostgreSQL ומציגה אותו בדשבורד Next.js. אחר כך היא מודדת כל החלטה מול המחיר בפועל (`README.md:5-10`, `backend/app/agents/catalog.py:6-21`, `backend/app/pipeline/settlement.py:1-16`).

---

## 2. הקשר (Context)

```mermaid
flowchart LR
    Owner([Owner: single user])
    subgraph AFS["agentsForStocks (Docker Compose on the owner's Mac)"]
        UI[Next.js dashboard]
        API[FastAPI api]
        W[worker: APScheduler]
        DB[(PostgreSQL 16)]
    end
    YF[Yahoo Finance<br/>yfinance + chart/RSS endpoints]
    FMP[Financial Modeling Prep<br/>/stable REST, 250 calls/day]
    SEC[SEC EDGAR<br/>10-K, 8-K, Form 4]
    LLM[LLM providers<br/>Gemini, Groq, Cerebras, Anthropic, alt]
    GH[GitHub: CI + Dependabot]

    Owner -- "HTTPS/HTTP + Basic auth" --> UI
    UI -- "X-API-Key (server side)" --> API
    API --> DB
    W --> DB
    API & W --> YF & FMP & SEC & LLM
    GH -. "PRs, CI" .- AFS
```

- המשתמש היחיד ניגש רק לדשבורד. המפתח של ה-API נשאר בצד השרת (`frontend/src/app/api/backend/[...path]/route.ts:1-10`).
- כל הקריאות החיצוניות עוברות דרך `backend/app/providers/` ו-`backend/app/llm/` (`CLAUDE.md:111-116`, `CLAUDE.md:151-152`).

---

## 3. קונטיינרים ופרופילים

הכל מוגדר ב-`docker-compose.yml`. ה-backend בנוי כ-image אחד לכל התהליכים (`backend/Dockerfile:1-8`).

```mermaid
flowchart TB
    subgraph default["default profile"]
        db[(db: postgres:16-alpine<br/>127.0.0.1:5433)]
        migrate[migrate: alembic upgrade head<br/>one-shot]
        api[api: uvicorn app.main:app<br/>127.0.0.1:8000]
        worker[worker: python -m app.worker]
        fe[frontend: node server.js<br/>127.0.0.1:3000]
    end
    subgraph https["profile https"]
        caddy[caddy 2.11.7<br/>:80 / :443]
    end
    subgraph backup["profile backup"]
        bk[backup: pg_dump daily<br/>./backups]
    end
    subgraph obs["profile observability"]
        lgtm[grafana/otel-lgtm 0.36.0<br/>127.0.0.1:3001, :4318]
    end
    subgraph know["profile knowledge"]
        ov[openviking :main<br/>127.0.0.1:1933]
        ovm[openviking-mcp :main<br/>127.0.0.1:2033]
    end
    db --> migrate --> api & worker
    api --> fe --> caddy
    db --> bk
    api & worker -. OTLP .-> lgtm
    lgtm -. SQL .-> db
    api & worker -. optional .-> ov
```

| שירות | פרופיל | תפקיד | מקור |
|---|---|---|---|
| `db` | ברירת מחדל | PostgreSQL 16, volume `postgres_data`, פורט מקומי בלבד | `docker-compose.yml:36-51` |
| `migrate` | ברירת מחדל | מריץ `alembic upgrade head` ויוצא. `api` ו-`worker` עולים רק אחרי שהצליח | `docker-compose.yml:53-60` |
| `api` | ברירת מחדל | FastAPI. תמיד `ENVIRONMENT=production` ו-`RUN_SCHEDULER=false` בקונטיינר | `docker-compose.yml:21-27`, `62-68` |
| `worker` | ברירת מחדל | תהליך המתזמן היחיד. בריא כל עוד PID 1 חי | `docker-compose.yml:70-85` |
| `frontend` | ברירת מחדל | Next.js standalone, Basic auth, proxy ל-API | `docker-compose.yml:87-100`, `frontend/next.config.ts` (`output: "standalone"`) |
| `caddy` | `https` | השירות היחיד שפתוח לאינטרנט. TLS מ-Let's Encrypt עבור `$DOMAIN` | `docker-compose.yml:102-128`, `infra/caddy/Caddyfile` |
| `backup` | `backup` | `pg_dump` יומי ל-`./backups`, שומר `BACKUP_KEEP_DAYS` (14) | `docker-compose.yml:130-146`, `infra/backup/backup.sh` |
| `observability` | `observability` | Grafana + OTel collector + Tempo + Loki + Prometheus בקונטיינר אחד. גישת admin אנונימית, לכן מקומי בלבד | `docker-compose.yml:148-172`, `docs/deploy.md:137-142` |
| `openviking`, `openviking-mcp` | `knowledge` | שכבת זיכרון אופציונלית לסוכנים | `docker-compose.yml:174-207`, `backend/app/knowledge/` |

כל הפורטים חוץ מ-Caddy קשורים ל-`127.0.0.1` (`docker-compose.yml:13`).

---

## 4. מבנה התיקיות

| נתיב | תוכן | מקור |
|---|---|---|
| `backend/app/main.py` | אפליקציית FastAPI, `/health`, CORS, middleware | `backend/app/main.py` |
| `backend/app/worker.py` | תהליך המתזמן | `backend/app/worker.py:1-9` |
| `backend/app/container.py` | composition root: היחיד שבונה תלויות קונקרטיות | `backend/app/container.py:1-6` |
| `backend/app/api/` | `auth.py` (X-API-Key), `deps.py`, `v1/endpoints/*` | `backend/app/api/v1/router.py` |
| `backend/app/agents/` | קובץ לכל סוכן + `base`, `runner`, `registry`, `catalog`, `scheduler`, `refresh`, `contracts`, `compliance` | `CLAUDE.md:228` |
| `backend/app/pipeline/` | `orchestrator`, `launcher`, `lock`, `retry`, `settlement`, `job_runs`, `assets` | הקבצים עצמם |
| `backend/app/domain/` | לוגיקה פיננסית טהורה, בלי I/O | `README.md:151` |
| `backend/app/providers/` | לקוחות yfinance, Yahoo chart, FMP, EDGAR, ו-http/retry/rate limit/cache/point-in-time | `CLAUDE.md:231` |
| `backend/app/llm/` | router, chain, clients, quota, spend, replies, profiles, skills, MCP, `prompts/*.md` | `CLAUDE.md:207` |
| `backend/app/knowledge/` | `KnowledgeStore`: OpenViking או מימוש null | `backend/app/container.py:196-200` |
| `backend/app/repositories/` | כל ה-SQL | `CLAUDE.md:234` |
| `backend/app/models/`, `schemas/` | מודלים של SQLAlchemy, סכמות Pydantic | `backend/app/models/__init__.py` |
| `backend/app/observability/` | OpenTelemetry ומטריקות | `CLAUDE.md:145-146` |
| `backend/app/ops/`, `backend/scripts/` | preflight, verify, agent card, דוחות, הרצה ידנית | `CLAUDE.md:39-81` |
| `backend/evals/` | harness ל-evals של פרומפטים, מודלים ו-skills | `CLAUDE.md:154-155` |
| `backend/alembic/versions/` | 13 migrations (`0001`-`0013`) | `backend/alembic/versions/` |
| `frontend/src/app/` | דפים (App Router) ו-proxy `/api/backend` | `frontend/src/app/` |
| `frontend/src/lib/` | `api/client.ts` (המקום היחיד עם `fetch`), repositories, hooks, `server/env.ts` | `frontend/src/lib/api/client.ts:1-8` |
| `frontend/src/types/` | `openapi.d.ts` (נוצר) ו-`api.ts` (Zod) | `CLAUDE.md:131-132` |
| `infra/` | `caddy/`, `backup/`, `deploy/` (`init-env.sh`, `try.sh`, `verify.sh`), `grafana/`, `openviking/` | `infra/` |

---

## 5. רכיבי ה-backend

### 5.1 ה-API

- FastAPI 0.162 על Starlette 1.10 ו-Uvicorn (`backend/requirements.txt`).
- כל נתיב תחת `/api/v1` דורש `X-API-Key` דרך dependency על ה-router כולו. `/health` ציבורי (`backend/app/api/v1/router.py:11`, `backend/app/main.py:76`).
- `/health` מחזיר 200 או 503 לפי ה-DB והמתזמן, ומצב כל job מתוך `job_runs` (`backend/app/main.py:76-113`).
- `RequestLoggingMiddleware` רושם method, path, query מצונזר, status ומשך. גוף הבקשה לא נרשם (`backend/app/middleware/request_logging.py:1-50`).

### 5.2 ה-worker והמתזמן

- APScheduler 3.11 (`AsyncIOScheduler`) באזור הזמן של ניו יורק (`backend/app/agents/scheduler.py:208`).
- כל ה-jobs בטבלה אחת, `jobs()` (`backend/app/agents/scheduler.py:139-154`):

| Job | הגדרה (ברירת מחדל) | מה הוא עושה |
|---|---|---|
| `daily_pipeline` | `PIPELINE_SCHEDULE` (`30 18 * * mon-fri`) | settlement של החלטות קודמות, ואז ה-pipeline המלא על ה-watchlist |
| `nightly_maintenance` | `MAINTENANCE_SCHEDULE` (`15 3 * * *`) | מחיקת `llm_calls` ישנים מ-`LLM_CALL_RETENTION_DAYS` ו-`llm_replies` שפגו |
| `retry_failed_agents_<n>` | נוצר בזמן ריצה | ניסיון חוזר לריצות סוכן שנכשלו, `PIPELINE_RETRY_ATTEMPTS` פעמים בהפרש `PIPELINE_RETRY_DELAY_MINUTES` |

- שום דבר לא רץ לבד עד `SCHEDULER_ENABLED=true` (`backend/app/core/config.py:112`, `backend/app/agents/scheduler.py:166-169`).
- job שהוחמץ בזמן שהמחשב ישן רץ כשהוא מתעורר, עד 16 שעות באיחור. כמה החמצות מתאחדות לריצה אחת (`backend/app/agents/scheduler.py:49-53`, `233-237`).
- כל ריצת job נרשמת ב-`job_runs` (`backend/app/pipeline/job_runs.py`).
- גם ריצה ידנית (מה-API, מ-`scripts.run_pipeline` ומ-`scripts.verify`) נרשמת שם תחת `manual_pipeline`, גם כשהיא קורסת או מבוטלת. ריצה שנדחתה וריצה של תאריך עבר לא נרשמות, ו-`/health` לא שופט את הרישום הזה.
- הפונקציה `run_progress` קובעת אם רישום עדיין רץ, הסתיים או נקטע (במצב `running` יותר מ-4 שעות).

### 5.3 ה-pipeline

| רכיב | אחריות | מקור |
|---|---|---|
| `PipelineOrchestrator` | בונה "רמות" מתוך גרף התלויות של ה-registry. סוכנים באותה רמה רצים במקביל. שני semaphores: `MAX_CONCURRENT_SYMBOLS` (2) ו-`MAX_CONCURRENT_AGENTS` (4). לקרן סל (ETF) מדלג על הסוכנים של חברה | `backend/app/pipeline/orchestrator.py:1-12`, `65-84`, `137-167` |
| `PipelineLauncher` | ריצה ידנית מה-API: בדיקת קלט, נעילה, `asyncio.create_task`, ומחזיר 202 מיד | `backend/app/pipeline/launcher.py:52-86` |
| `PipelineLock` | ריצה אחת בכל זמן, בין כל התהליכים: advisory lock של Postgres על חיבור ייעודי. ב-SQLite נעילה בתוך התהליך | `backend/app/pipeline/lock.py:1-11`, `67-89` |
| `FailedRunRetry` | מתזמן ריצה חוזרת של זוגות (סוכן, מניה) שנכשלו, יחד עם כל מה שתלוי בהם (`force=True`) | `backend/app/pipeline/retry.py:1-10`, `53-107` |
| `OutcomeSettler` | בלי LLM. יוצר שורות pending לכל (מניה, יום) לכל horizon, ומחשב תשואה ו-alpha מול `OUTCOME_BENCHMARK` (SPY) כשהחלון נסחר | `backend/app/pipeline/settlement.py:1-16` |

### 5.4 הסוכנים וה-registry

- סוכן נרשם עם `@register_agent(...)`. ממנו נגזרים סדר הריצה, המשקלים בהמלצה ומידע ל-API (`backend/app/agents/registry.py:1-6`).
- `catalog.py` מייבא את כל 14 המודולים (`backend/app/agents/catalog.py:6-21`).

| סוכן | משקל | תלוי ב- | `company_only` | מקור |
|---|---:|---|---|---|
| `financial_history` | 20 | | כן | `agents/financial_history.py:31-35` |
| `valuation` | 20 | | כן | `agents/valuation.py:81-85` |
| `moat` | 15 | | כן | `agents/moat.py:33-37` |
| `risk` | 15 | | כן | `agents/risk.py:49-53` |
| `broad_analysis` | 10 | | כן | `agents/broad_analysis.py:31-35` |
| `growth` | 10 | | כן | `agents/growth.py:38-42` |
| `institutional` | 5 | | כן | `agents/institutional.py:45-49` |
| `earnings` | 5 | | כן | `agents/earnings.py:59-63` |
| `fundamentals` | 0 | | כן | `agents/fundamentals.py:32-36` |
| `technicals` | 0 | | לא | `agents/technicals.py:33` |
| `sentiment` | 0 | | לא | `agents/sentiment.py:33` |
| `market_scanner` | 0 | | לא | `agents/market_scanner.py:39` |
| `outcome_review` | 0 | | כן | `agents/outcome_review.py:84-89` |
| `recommendation` | (מסכם) | 8 הסוכנים בעלי המשקל + `outcome_review` | כן | `agents/recommendation.py:51-61`, `107-113` |

לכן לכל מניה יש שתי רמות: 13 סוכנים במקביל, ואחריהם `recommendation` **[הסקה מ-`registry.execution_levels`]**. ההמלצה: BUY כשהציון מעל `+15`, SELL כשהוא מתחת ל-`-15`, ואות risk שלילי בביטחון גבוה מגביל BUY ל-HOLD (`README.md:68-71`, `README.md:91`, `backend/app/domain/scoring.py`).

**מחזור חיים של ריצת סוכן** (`backend/app/agents/runner.py:1-17`, `130-183`):
1. אידמפוטנטיות: יש תוצאה ל-(סוכן, מניה, יום מסחר)? מדלגים (`skipped`). חריג: סוכן יומי שהתוצאה שלו נשמרה לפני הסגירה רץ שוב.
2. שימוש חוזר: אם מדיניות הרענון (`backend/app/agents/refresh.py`, `AGENT_REFRESH`) אומרת שהתוצאה האחרונה עדיין טובה, היא מועתקת להיום (`reused`) בלי נתונים ובלי מודל.
3. recall מה-knowledge store, ואז `fetch` ו-`analyze`.
4. בדיקות חוזה: `data_gaps`, תקרת ביטחון 25% כשכל הקלטים ריקים, invariants לכל סוכן, `confidence_limits` (`backend/app/agents/contracts.py`).
5. שער compliance על הנימוק (סעיף 10.4), ואז `needs_review` אם המודל לא ענה.
6. upsert ל-`agent_results`, learnings ל-knowledge store (best effort), ורשומת audit ב-`agent_runs` גם בכישלון.
7. הנחות (`claims`): אחרי שהתוצאה נשמרה, ובטרנזקציה נפרדת. רק לתוצאה טרייה של היום (לא `reused`, לא ריצה של תאריך עבר, לא `needs_review`). כישלון נרשם בלוג ונספר ולא משנה את התוצאה (`backend/app/domain/claims.py`).

### 5.5 שכבת ה-LLM

```mermaid
flowchart LR
    Agent["Agent.ask() / judge()"] --> Profiles[ProfileBook<br/>provider, model, skills, max_tokens, prompt variant]
    Profiles --> Replies{StoredReplies<br/>same prompt hash?}
    Replies -- hit --> Agent
    Replies -- miss --> Router[LLMRouter]
    Router --> Chain[FallbackChain<br/>LLM_CHAIN]
    Router --> Claude[LLMClient<br/>Anthropic SDK]
    Chain --> Gemini[Gemini] --> Groq[Groq] --> Cerebras[Cerebras] --> ClaudeH[Anthropic: claude-haiku-5-5]
    Gemini & Groq & Cerebras -. ProviderQuota .- Q[(RPM/TPM/day)]
    Claude & ClaudeH -. DailySpend .- S[(LLM_DAILY_BUDGET_USD)]
    Claude & Chain --> Ledger[(llm_calls)]
```

| רכיב | אחריות | מקור |
|---|---|---|
| `Agent.ask()` / `judge()` | הדרך היחידה של סוכן למודל: מחיל profile, מציין קלטים חסרים, מתייג לספר החשבונות ומטפל ב-fallback | `CLAUDE.md:151-152` |
| `LLMRouter` | שולח כל קריאה ל-provider שה-profile בחר, ועונה על שאלות קונפיגורציה | `backend/app/llm/router.py:1-11` |
| `FallbackChain` | עובר לשלב הבא על 429, 5xx, timeout, תשובה לא תקינה או מכסה מלאה. קריאות עם MCP הולכות רק ל-Anthropic | `backend/app/llm/chain.py:1-19` |
| `LLMClient` | היחיד שקורא ל-Anthropic API. structured outputs מסכמת Pydantic | `backend/app/llm/client.py:1-11` |
| `OpenAICompatibleClient` | Gemini, Groq, Cerebras ו-"alt". ב-Groq/Cerebras מצב `json_object` ואימות Pydantic | `backend/app/llm/openai_compat.py`, `CLAUDE.md:158` |
| `ProviderQuota` | מכסה בצד הלקוח לכל ספק חינמי. נזרע מ-`llm_calls.provider` אחרי restart | `backend/app/llm/quota.py:1-15` |
| `DailySpend` | תקרה יומית לקריאות בתשלום. נזרעת מהספר | `backend/app/llm/spend.py:1-10` |
| `StoredReplies` | שימוש חוזר בתשובה מאומתת כשה-hash של הבקשה זהה, עד `LLM_REUSE_MAX_DAYS` | `backend/app/llm/replies.py:1-7` |
| `CallTracker`, `DbLLMCallRecorder` | כל בקשה, גם כושלת, נרשמת ב-`llm_calls` עם tokens, עלות, latency ו-`prompt_version` | `CLAUDE.md:139-140`, `backend/app/llm/recording.py` |
| `prompts/*.md`, `skills/*.md` | פרומפט לכל סוכן, וריאנטים `_v2`/`_v3`. skills כבויים כברירת מחדל | `backend/app/llm/prompts/`, `backend/app/llm/skills/` |
| `mcp.py` | שרתי MCP מרוחקים (FactSet, S&P ועוד) ל-Claude. אף סוכן לא מעביר `mcp_servers` היום (רק `agents/base.py` מעביר הלאה), ראו `FUTURE_IMPROVEMENTS.md:159` | `backend/app/llm/mcp.py:1-7` |

### 5.6 ספקי נתונים

| ספק | מה הוא נותן | הגבלות ומנגנונים | מקור |
|---|---|---|---|
| `YFinanceClient` | מחירים, `info`, חדשות, עסקאות insiders, דוחות | fallback ל-`YahooChartClient` כש-Yahoo חוסם את ה-crumb. שדות יסוד חסרים מתמלאים מ-FMP | `backend/app/container.py:210-219`, `CLAUDE.md:116` |
| `FmpClient` | דוחות, הערכות אנליסטים, 13F, פרופיל | `DailyCallBudget` (250) נשמר ב-`provider_calls`. 402 מחזיר "אין נתונים" ולא נכשל. `/stable/` בלבד | `backend/app/providers/fmp.py:1-17` |
| `EdgarClient` | 10-K (business, risk factors), 8-K, Form 4 | `EDGAR_USER_AGENT` חובה לפי SEC | `backend/app/container.py:223`, `docs/deploy.md:24` |
| `HttpClient` | שכבה משותפת | retry (3 ניסיונות, 1/2/4 שניות) רק על שגיאות זמניות, timeout של 10 שניות, rate limit לכל domain, TTL cache עם איחוד בקשות זהות | `CLAUDE.md:112-115`, `backend/app/container.py:53-61`, `backend/app/providers/cache.py:1-12` |
| point-in-time | ריצה על תאריך עבר רואה רק מה שהיה ידוע אז | מופעל כש-`run_date` קודם להיום | `backend/app/providers/point_in_time.py:1-22`, `backend/app/pipeline/orchestrator.py:194-195` |

### 5.7 שכבת הידע (אופציונלית)

`OpenVikingStore` עוטף לקוח סינכרוני ב-thread. שגיאות ב-recall וב-store נרשמות ונבלעות (`backend/app/knowledge/openviking_store.py:1-60`). כשהיא כבויה יש `NullKnowledgeStore` (`backend/app/container.py:196-200`). החבילה `openviking` לא נכללת ב-`requirements.txt` אלא ב-`requirements-knowledge.txt`.

---

## 6. ה-frontend

- Next.js 16.4 (App Router), React 19.3, TypeScript 6 strict, TanStack Query 5, Zod 4, Tailwind 4 (`frontend/package.json`).
- דפים: `/` (רשימת המעקב; `/watchlist` מפנה אליו), `/symbols/[symbol]`, `/symbols/[symbol]/extended` (`/details` מפנה אליו), `/symbols/[symbol]/story`, `/agents`, `/runs`, `/runs/[runId]`, `/track-record`, `/usage` (`frontend/src/app/`).
- אין דף שמציג או קולט כסף: דף הפורטפוליו הוסר ב-2026-12-26. ספר העסקאות וה-API שלו נשארו ב-backend (`docs/plans/portfolio.md`).
- זרימת נתונים: page → hook (`lib/hooks/queries.ts`) → repository → `lib/api/client.ts` → `/api/backend/<path>` → `${BACKEND_URL}/api/v1/<path>`. כל תשובה עוברת אימות Zod (`frontend/src/lib/api/client.ts:1-8`).
- חוזה ה-API: `scripts.export_openapi` כותב `frontend/openapi.json`, `npm run generate:api` מייצר `openapi.d.ts`, ו-`npm run typecheck` נכשל כש-Zod לא תואם (`CLAUDE.md:131-132`).
- ה-proxy מקבל רק path segments בטוחים, ומעביר כתיבה רק מאותו origin ועם `application/json` (`frontend/src/app/api/backend/[...path]/route.ts:17-54`).

---

## 7. מודל הנתונים

### 7.1 דיאגרמה

אין foreign keys בכלל. הקשרים לוגיים, דרך עמודות משותפות (`backend/app/models/*.py`).

```mermaid
erDiagram
    agent_results {
        string id PK
        string agent_type
        string symbol
        date run_date
        string run_id
        json result_json
        timestamptz updated_at
    }
    agent_runs {
        string run_id PK
        string pipeline_run_id
        string agent_type
        string symbol
        date run_date
        string status
        text error
        int llm_calls
        float cost_usd
        int llm_fallbacks
        int llm_reused
    }
    llm_calls {
        string call_id PK
        timestamptz created_at
        string pipeline_run_id
        string run_id
        string agent
        string provider
        string model
        string prompt_version
        string status
        float cost_usd
        text system_prompt
        text prompt
        text response
    }
    llm_replies {
        string key PK
        string prompt_name
        text reply
        timestamptz created_at
    }
    decision_outcomes {
        string id PK
        string symbol
        date decision_date
        int horizon_days
        string status
        float alpha
    }
    watchlist {
        string symbol PK
        int position
    }
    provider_calls {
        string provider PK
        date day PK
        int calls
    }
    job_runs {
        string id PK
        string job_id
        string status
        text detail
    }
    portfolio_transactions {
        int id PK
        date trade_date
        string kind
        string symbol
        numeric shares
        numeric price
        numeric amount
    }
    daily_closes {
        string symbol PK
        date day PK
        numeric close
    }
    sector_targets {
        string sector PK
        numeric target_pct
    }
    page_layouts {
        string page PK
        json blocks
    }
    symbol_classifications {
        string symbol PK
        string sector
        string niche
    }
    claims {
        string id PK
        string symbol
        string agent
        date run_date
        string run_id
        string claim_type
        float threshold
        date due_by
        string status
    }
    agent_runs ||..o| agent_results : "run_id (logical)"
    agent_runs ||..o{ claims : "run_id (logical)"
    agent_runs ||..o{ llm_calls : "run_id (logical)"
    agent_results }o..o{ decision_outcomes : "symbol + run_date = decision_date"
    watchlist |o..o{ agent_results : "symbol"
    portfolio_transactions }o..o{ daily_closes : "symbol"
```

### 7.2 הטבלות

| טבלה | מטרה | מפתח / ייחודיות | נכתבת על ידי | שמירה | migration |
|---|---|---|---|---|---|
| `agent_results` | התוצאה האחרונה לכל (סוכן, מניה, יום) | `uq_agent_symbol_date` | `AgentRunner` (upsert) | לצמיתות | `0001` |
| `agent_runs` | audit לכל ריצת סוכן, כולל כישלונות, זמנים ושימוש ב-LLM | `run_id` | `AgentRunner._record` | לצמיתות | `0002` |
| `llm_calls` | ספר כל קריאות המודל, כולל הטקסט המלא כש-`LLM_CAPTURE_CONTENT=true` (ברירת מחדל) | `call_id` | `DbLLMCallRecorder` | `LLM_CALL_RETENTION_DAYS` (90) | `0003`, `0004` |
| `watchlist` | המניות ל-pipeline, לפי סדר | `symbol` | API watchlist, הוספה אוטומטית מעסקה | לצמיתות. `WATCHLIST` זורע פעם אחת | `0005` |
| `decision_outcomes` | תשואה ו-alpha של כל החלטה, ל-5/20/60 ימי מסחר | `uq_outcome_symbol_date_horizon` | `OutcomeSettler` | לצמיתות | `0006` |
| `provider_calls` | מונה קריאות FMP ליום | (`provider`, `day`) | `StoredCallCounter` | לצמיתות | `0007` |
| `job_runs` | כל ריצה של job מתוזמן ושל pipeline ידני | `id` | `JobRecorder` | לצמיתות | `0007` |
| `llm_replies` | תשובות מאומתות לשימוש חוזר | hash של הבקשה | `StoredReplies` | `LLM_REUSE_MAX_DAYS` (30) | `0008` |
| `portfolio_transactions` | ספר עסקאות. מזומן, אחזקות ורווח והפסד נגזרים ממנו | `id` | API portfolio | לצמיתות | `0009` |
| `daily_closes` | מחיר סגירה של יום שנגמר, נשמר פעם אחת | (`symbol`, `day`) | שכבת הנתונים של הפורטפוליו | לצמיתות | `0010` |
| `sector_targets` | יעד אחוז לכל סקטור | `sector` | API portfolio | לצמיתות | `0011` |
| `claims` | הנחה אחת שאפשר לבדוק מאחורי תוצאה. נכתבת פעם אחת ומוכרעת פעם אחת | `uq_claim_symbol_agent_type_date` | `AgentRunner` אחרי שמירת התוצאה (`ClaimRepository.add`), והכרעה ב-`resolve` (T-46) | לצמיתות | `0012` |
| `page_layouts` | סדר הבלוקים של הדף הרגיל (T-43). אין שורה: ברירת המחדל מהקוד (`domain/inventory/layout.py`) | `page` | API layouts (upsert, הכתיבה האחרונה קובעת) | עד `DELETE` | `0013` |
| `symbol_classifications` | תיקוני סקטור ונישה של המשתמש, לתצוגה בלבד: אף סוכן, ספק או חישוב שווי לא קורא אותם (T-63). אין שורה: תווית הספק. מניה שיצאה מהרשימה שומרת את התיקון | `symbol` | API classifications (upsert, הכתיבה האחרונה קובעת) | עד `DELETE` | `0014` |

ב-Postgres, triggers מהמיגרציה `0012` חוסמים כל מחיקה, `TRUNCATE` וכל עדכון ב-`claims`, חוץ ממעבר אחד מ-`open` לסטטוס סופי שנוגע רק בעמודות ההכרעה. טבלאות שנבנות ב-`create_all` (בדיקות) הן בלי ה-triggers. כללי הכתיבה נמצאים ב-[ADR-0001](adr/0001-information-site-data.md) סעיף 1.

סכומי כסף נשמרים כ-`Numeric(18, 6)` (`backend/app/models/portfolio_transaction.py:16`). המדיניות קובעת שסכומי הפורטפוליו לא נכנסים לפרומפט, ללוג או לריפו (`CLAUDE.md:211`, `docs/plans/portfolio.md` סעיף Privacy).

### 7.3 הרשאות גישה לכל טבלה, לפי תפקיד

אין RLS ואין משתמשי DB נפרדים. כל התהליכים מתחברים עם אותו משתמש, ובברירת המחדל זה `postgres` (`docker-compose.yml:26`, `40`). ההרשאה היחידה היא בשכבת ה-API, ויש בה תפקיד אחד.

| תפקיד | איך מזוהה | מה מותר |
|---|---|---|
| בעל הדשבורד | Basic auth (`DASHBOARD_USER`/`DASHBOARD_PASSWORD`) ב-`frontend/src/proxy.ts` | כל דף, וכל נתיב API דרך ה-proxy |
| מחזיק מפתח API | `X-API-Key` מתוך `API_KEYS` (`backend/app/api/auth.py:38-58`) | כל `/api/v1`, קריאה וכתיבה. אין scopes |
| `api` / `worker` / `migrate` | משתמש ה-DB מ-`DATABASE_URL` | הכל, כולל DDL |
| Grafana (`observability`) | אותם פרטי DB (`docker-compose.yml:156-160`) | קריאה בפועל של `llm_calls` ו-`agent_runs`, אבל עם הרשאות מלאות |
| `backup` | אותם פרטי DB | `pg_dump` |

| טבלה | קריאה ב-API | כתיבה ב-API |
|---|---|---|
| `agent_results` | `GET /home`, `GET /symbols`, `/symbols/{s}/recommendation`, `/symbols/{s}/results`, `/symbols/{s}/inventory` | אין (רק ה-pipeline) |
| `agent_runs` | `GET /runs` | עקיף: `POST /pipeline/runs` |
| `llm_calls` | `GET /llm/usage`, `/llm/calls`, `/runs/{id}/llm-calls`, `/llm/providers` | אין |
| `decision_outcomes` | `GET /outcomes/track-record`, `/symbols/{s}/outcomes` | אין |
| `watchlist` | `GET /watchlist` | `POST /watchlist`, `DELETE /watchlist/{s}`, `PUT /watchlist/order` |
| `portfolio_transactions` | `GET /portfolio*` | `POST`/`PUT`/`DELETE /portfolio/transactions` |
| `sector_targets` | `GET /portfolio/exposure` | `PUT /portfolio/sector-targets` |
| `daily_closes`, `provider_calls`, `job_runs`, `llm_replies` | עקיף בלבד (`/health`, חישובי פורטפוליו) | אין |
| `claims` | אין עדיין (T-46) | אין |
| `page_layouts` | `GET /layouts/stock`, `/symbols/{s}/inventory` | `PUT`, `DELETE /layouts/stock` |
| `symbol_classifications` | `GET /classifications` | `PUT`, `DELETE /symbols/{s}/classification` |

### 7.4 טבלאות מתוכננות (עוד לא קיימות)

ההחלטות, הטיפוסים והנימוקים נמצאים ב-[ADR-0001](adr/0001-information-site-data.md). כל טבלה נוספת במיגרציה משלה עם המשימה שבונה אותה, בלי לשנות נתונים קיימים. הטבלאות ייכנסו ל-7.1 עד 7.3 כשהן ייבנו.

| טבלה | מטרה | מפתח / ייחודיות | נכתבת על ידי | קריאה ב-API | כתיבה ב-API | משימה |
|---|---|---|---|---|---|---|
| `experiments` | רישום ניסוי מראש ותוצאת התקופה השמורה, שנפתחת פעם אחת (trigger ב-Postgres) | `id` | פקודת CLI | מספר הקריאות בלבד עד הפתיחה | אין | T-47 |

כללי הגישה זהים לשאר הטבלאות: כל נתיב דורש `X-API-Key`, ואין RLS (סעיף 7.3).

### 7.5 קריאות ורשומות מתוכננות לדף הבית ולסקטורים (עוד לא קיימות)

החוזים המלאים, עם דוגמה לכל אחד, נמצאים ב-[ADR-0002](adr/0002-home-and-sector-reads.md). כל קריאה כאן קוראת תוצאות שמורות בלבד, בלי ספק ובלי מודל, ודורשת `X-API-Key`. מספר השאילתות לא תלוי במספר המניות. הנתיבים ייכנסו לסעיף 8 כשהם ייבנו.

| נתיב | קלט | פלט | שגיאות עיקריות | משימה |
|---|---|---|---|---|
| דף הבית: `GET /home` | אין | שורה לכל מניה ברשימה, מה השתנה, מצב הריצה האחרונה | אין: חלק שנכשל חוזר כ-`null` | משימות T-55, T-57, T-59, T-60, T-61 |
| השוואה: `GET /comparison` | רשימת `symbols`, מ-1 עד 50 | תא אחד לכל שאלה ולכל מניה, מתוך המשפטים של `/explanations` | רשימה ריקה או ארוכה מדי: 422 | משימה T-67 |
| סיכום סקטור: `GET /sectors/{sector}` | מפתח אחד מתוך 13 | ספירת קריאות, חציונים, מי בולט, דוחות קרובים | מפתח לא מוכר: 404 | משימה T-68 |

שינויים ברשומות קיימות, בלי טבלה חדשה ובלי מיגרציה:

- **ריצות ידניות:** כבר נבנה (T-73). הן נרשמות ב-`job_runs` תחת `manual_pipeline`, גם כשהן קורסות.
- **מועד הדוח הבא:** מתרענן כשתוצאת `earnings` ממוחזרת, מנתונים שכבר נמצאים במטמון (T-74).
- **ראיות הערכת השווי:** נוספים מטבע הדוחות ומטבע שווי השוק (T-72), תווית הסקטור, הענף והמכפיל (T-75). כשהמטבעות שונים, לא נשמר שום שווי שחושב מהדוחות.

הטבלה `symbol_classifications` (סעיף 7.2) נוספה במיגרציה `0014`. תיקון של מניה שיצאה מרשימת המעקב נשאר שמור, ומוחל שוב כשהיא חוזרת.

---

## 8. חוזה ה-API

כל הנתיבים תחת `/api/v1` ודורשים `X-API-Key`. ההגדרה המלאה של הסכמות נמצאת ב-`frontend/openapi.json` וב-`backend/app/schemas/api.py`. הטבלה כאן מסכמת.

| Method + path | קלט | פלט | שגיאות עיקריות | מקור |
|---|---|---|---|---|
| `GET /health` (ציבורי) | | `{status, checks, jobs?}` | 503 degraded | `main.py:76-113` |
| `GET /agents` | | `AgentInfo[]` | | `endpoints/agents.py:14` |
| `GET /home` | | `HomeOut`: שורה לכל מניה ברשימה, מתוצאות שמורות בלבד, בלי ספק ובלי מודל (T-55, ADR-0002) | | `endpoints/home.py`, `domain/explanations/home.py` |
| `GET /symbols` | | `SymbolOverview[]` | | `endpoints/symbols.py:41` |
| `GET /symbols/{symbol}/recommendation` | symbol מאומת | `Recommendation` | 404, 422 | `endpoints/symbols.py:58` |
| `GET /symbols/{symbol}/results` | | `AgentResultOut[]` | 422 | `endpoints/symbols.py:70` |
| `GET /symbols/{symbol}/inventory` | | `InventoryOut`: כל בלוק מידע עם סטטוס, סיבה ותאריך (T-40) | 404, 422 | `endpoints/symbols.py`, `domain/inventory/` |
| `GET /layouts/stock` | | `LayoutOut {blocks, is_default}` | | `endpoints/layouts.py`, `domain/inventory/layout.py` |
| `PUT /layouts/stock` | `{blocks}`: עד 100 מזהים, כל אחד פעם אחת, גוף עד 16KB | `LayoutOut` | 413, 422 | `endpoints/layouts.py` |
| `DELETE /layouts/stock` | | 204 | | `endpoints/layouts.py` |
| `GET /classifications` | | `ClassificationsOut {sectors, stocks}`: כל מניה ברשימה עם הסקטור בפועל, התיקון ותווית הספק (T-63) | | `endpoints/classifications.py`, `domain/classification.py` |
| `PUT /symbols/{symbol}/classification` | `{sector?, niche?}`, לפחות אחד; נישה עד 40 תווים בשורה אחת; גוף עד 4KB | `ClassificationOut` | 404 לא ברשימה, 413, 422, 503 | `endpoints/classifications.py` |
| `DELETE /symbols/{symbol}/classification` | | 204 | 404, 503 | `endpoints/classifications.py` |
| `GET /symbols/{symbol}/prices` | `range=1M\|3M\|6M\|1Y` | `PriceHistory` | 502 ספק לא זמין | `endpoints/symbols.py:87-107` |
| `GET /symbols/{symbol}/outcomes` | | `SymbolTrackRecord` | | `endpoints/symbols.py:110` |
| `GET /runs` | `symbol, run_date, status, pipeline_run_id, hide_skipped, limit≤1000` | `AgentRunOut[]` | 422 | `endpoints/runs.py:24-49` |
| `POST /pipeline/runs` | `PipelineRunRequest {symbols≤50?, agents?, force}` | 202 `PipelineRunAccepted` | 409 ריצה פעילה, 422 | `endpoints/runs.py:52-80`, `schemas/api.py:216-228` |
| `GET /llm/usage` | `days 1-365, group_by` | `LLMUsageReport` | | `endpoints/llm.py:24` |
| `GET /llm/calls` | | `LLMCallOut[]` (כולל טקסט הפרומפט והתשובה) | | `endpoints/llm.py:45`, `schemas/api.py:161-188` |
| `GET /runs/{run_id}/llm-calls` | | `LLMCallOut[]` | | `endpoints/llm.py:59` |
| `GET /llm/providers` | | `LLMProviderOut[]` | | `endpoints/llm.py:67` |
| `GET /outcomes/track-record` | | `TrackRecordReport` | | `endpoints/outcomes.py:34` |
| `GET /watchlist` | | `WatchlistItemOut[]` | | `endpoints/watchlist.py:24` |
| `POST /watchlist` | `{symbol}` | 201 `WatchlistItemOut` | 409 קיים, 422 טיקר לא קיים או רשימה מלאה | `endpoints/watchlist.py:29-54` |
| `DELETE /watchlist/{symbol}` | | 204 | 404 | `endpoints/watchlist.py:57-68` |
| `PUT /watchlist/order` | `{symbols[]}` | `WatchlistItemOut[]` | 422 | `endpoints/watchlist.py:71-80` |
| `GET /portfolio` | | `PortfolioOut` | | `endpoints/portfolio.py:91` |
| `GET /portfolio/performance` | | `PerformanceOut` | | `endpoints/portfolio.py:101` |
| `GET /portfolio/exposure` | | `ExposureOut` | | `endpoints/portfolio.py:123` |
| `PUT /portfolio/sector-targets` | | `SectorTargetOut[]` | | `endpoints/portfolio.py:182` |
| `GET /portfolio/transactions` | | `TransactionOut[]` | | `endpoints/portfolio.py:199` |
| `POST /portfolio/transactions` | `TransactionIn` (Decimal עם גבולות, `note≤200`) | 201 `TransactionOut` | 422 `LedgerError` | `endpoints/portfolio.py:204-222`, `schemas/api.py:344-356` |
| `PUT /portfolio/transactions/{id}` | `TransactionIn` | `TransactionOut` | 404, 422 | `endpoints/portfolio.py:225-245` |
| `DELETE /portfolio/transactions/{id}` | | 204 | 404, 422 | `endpoints/portfolio.py:248-260` |

שגיאות מוחזרות בפורמט ברירת המחדל של FastAPI (`{"detail": ...}`). אין קודי שגיאה ציבוריים קבועים.

מה הדף הרגיל מצייר לפי הפריסה השמורה (T-43) כתוב במקום אחד: [DESIGN.md סעיף 3.1.1](DESIGN.md#311-choosing-blocks-what-the-regular-page-draws-t-43).

---

## 9. הזרימות העיקריות

### 9.1 ה-pipeline היומי

```mermaid
sequenceDiagram
    autonumber
    participant S as APScheduler (worker)
    participant J as JobRecorder (job_runs)
    participant L as PipelineLock (pg advisory)
    participant ST as OutcomeSettler
    participant O as PipelineOrchestrator
    participant R as AgentRunner
    participant A as Agent
    participant P as providers/
    participant M as LLMRouter
    participant DB as PostgreSQL

    S->>J: run("daily_pipeline")
    J->>DB: INSERT job_runs (running)
    J->>L: acquire(wait up to 2h)
    L->>DB: pg_try_advisory_lock (own connection)
    J->>ST: settle()
    ST->>P: closes for pending symbols + SPY
    ST->>DB: upsert decision_outcomes (commit per symbol)
    J->>DB: SELECT watchlist
    J->>O: run(symbols)
    loop each symbol (max 2) / level / agent (max 4)
        O->>R: run(agent, symbol, market_today)
        R->>DB: stored_at? (skip / reuse per refresh policy)
        R->>A: fetch()
        A->>P: Yahoo / FMP / EDGAR (rate limit, retry, cache, FMP budget)
        R->>A: analyze()
        A->>M: judge() (reply reuse, chain, quota, spend)
        M->>DB: INSERT llm_calls
        R->>R: contract checks + compliance + needs_review
        R->>DB: upsert agent_results
        R->>DB: INSERT agent_runs
    end
    O-->>J: PipelineReport
    J->>L: release
    alt some agent runs failed
        J->>S: add_job(retry_failed_agents_1, now + 30 min)
    end
    J->>DB: UPDATE job_runs (completed / partial / failed)
```

מקורות: `backend/app/agents/scheduler.py:70-102`, `backend/app/pipeline/orchestrator.py:86-196`, `backend/app/agents/runner.py:77-267`, `backend/app/pipeline/retry.py:53-107`.

### 9.2 ריצה ידנית מהדשבורד

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant N as Next.js (proxy.ts + /api/backend)
    participant API as FastAPI
    participant LN as PipelineLauncher
    participant L as PipelineLock
    participant O as Orchestrator (task in api process)

    B->>N: POST /api/backend/pipeline/runs (Basic auth, JSON, same origin)
    N->>API: POST /api/v1/pipeline/runs + X-API-Key
    API->>LN: launch(symbols or watchlist, agents, force)
    LN->>L: acquire(no wait)
    alt lock busy or a task already running
        LN-->>API: PipelineBusyError
        API-->>B: 409
    else
        LN->>O: asyncio.create_task(run)
        API-->>B: 202 {pipeline_run_id}
        B->>N: poll GET /runs?pipeline_run_id=...
    end
```

מקורות: `backend/app/api/v1/endpoints/runs.py:52-80`, `backend/app/pipeline/launcher.py:52-104`.

---

## 10. נושאים רוחביים

### 10.1 אימות והרשאות

- **Backend:** `X-API-Key` מול `API_KEYS`, השוואה ב-constant time מול כל המפתחות (`backend/app/api/auth.py:38-58`). מפתח קצר מ-32 תווים נדחה. `ENVIRONMENT=production` בלי מפתחות לא עולה (`backend/app/core/config.py`, `_check_api_keys`). בלי מפתחות `Settings` לא עולה בשום סביבה, אלא עם opt-out מפורש `ALLOW_NO_AUTH=true` (נדחה ב-production); סביבה שאינה production גם דוחה `DATABASE_URL` ששם ה-DB שלו הוא של production (`agentsforstocks`) בלי `ALLOW_PRODUCTION_DB=true` (`backend/app/core/config.py`).
- **Frontend:** Basic auth על כל דף ועל ה-proxy (`frontend/src/proxy.ts:34-45`). בלי סיסמה ב-production מוחזר 500 (fail closed) (`frontend/src/lib/basic-auth.ts:38-49`). ההשוואה ב-constant time.
- **CSRF:** כתיבה עוברת רק מאותו origin ועם `application/json` (`frontend/src/app/api/backend/[...path]/route.ts:28-54`).
- **הרשאה:** תפקיד אחד. אין בעלות על אובייקטים ואין tenants, כי זו מערכת למשתמש יחיד (`FUTURE_IMPROVEMENTS.md:174-175`).
- **CORS:** `allow_origins=["http://localhost:3000"]` עם credentials (`backend/app/main.py:62-68`). הדפדפן לא פונה ל-API ישירות, אלא דרך ה-proxy.

### 10.2 סודות

- כל הסודות ב-`.env` שבשורש (mode 600, נוצר על ידי `infra/deploy/init-env.sh`) ומחוץ ל-git (`.gitignore`, `docs/deploy.md:51-54`, `docs/deploy.md:148`).
- קיימים גם `backend/.env` ו-`frontend/.env.local` מקומיים. `Settings` קורא `.env` יחסית לתיקייה הנוכחית (`backend/app/core/config.py:15`), כך שהרצה מתוך `backend/` קוראת את `backend/.env`. לפי `.claude/dev-team.json` ה-`DATABASE_URL` בו מצביע על ה-DB של production.
- שמות המשתנים (בלי ערכים) נמצאים ב-`.env.example`. הסודות: `API_KEYS`, `BACKEND_API_KEY`, `DASHBOARD_PASSWORD`, `POSTGRES_PASSWORD`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `CEREBRAS_API_KEY`, `LLM_ALT_API_KEY`, `FMP_API_KEY`, `ALPHA_VANTAGE_KEY`, `OPENVIKING_API_KEY`.
- `BACKEND_API_KEY` נקרא רק בצד השרת (`import "server-only"`, `frontend/src/lib/server/env.ts:1-21`).
- `infra/openviking/ov.conf` מכיל מפתחות ונמצא ב-`.gitignore`.

### 10.3 Observability

- לוגים: טקסט בפיתוח, JSON ב-production (`LOG_FORMAT`). `ContextFilter` מוסיף `pipeline_run_id`, `run_id`, `agent`, `symbol` מ-contextvars. extras מצונזרים לפי מילה שלמה (`CLAUDE.md:142-143`, `backend/app/core/logging.py`).
- OpenTelemetry: traces, מטריקות ולוגים ב-OTLP רק עם `OTEL_ENABLED=true`. אחרת הכל no-op (`CLAUDE.md:145-146`, `backend/app/observability/telemetry.py`).
- דשבורד Grafana מוכן ב-`infra/grafana/dashboards`. מספרים מדויקים (tokens, עלות) נלקחים מה-DB ולא מ-Prometheus (`CLAUDE.md:146`).
- כלים: `scripts.token_report`, `scripts.agent_card`, `scripts.track_report`, `/health` (`CLAUDE.md:51-78`).
- אין מזהה בקשה (request/correlation id) בלוגים של HTTP (`backend/app/middleware/request_logging.py:31-37`).

### 10.4 בקרת עלות ומכסות

| מנגנון | מה הוא מגביל | מקור |
|---|---|---|
| `DailyCallBudget` + `provider_calls` | FMP: 250 קריאות ביום, אזהרה ב-80%, נשמר ב-DB | `backend/app/providers/fmp.py:6-10` |
| `ProviderQuota` | ספקי LLM חינמיים: RPM, TPM ומכסה יומית. 429 מעביר את הספק להמתנה | `backend/app/llm/quota.py:1-15` |
| `DailySpend` | קריאות LLM בתשלום: `LLM_DAILY_BUDGET_USD` (2$) ליום מסחר | `backend/app/llm/spend.py:1-10`, `backend/app/core/config.py:61` |
| `StoredReplies` | אותו פרומפט לא נשלח שוב עד 30 יום | `backend/app/llm/replies.py:1-7` |
| מדיניות רענון | סוכן שהתוצאה שלו עדיין טובה לא רץ (`reused`) | `backend/app/agents/refresh.py:1-17` |
| `PipelineLock` + `PipelineBusyError` | לחיצות חוזרות או ריצה ידנית בזמן ה-job היומי לא מכפילות עלות | `backend/app/pipeline/launcher.py:59-73` |
| Rate limits לכל domain | FMP 4/s, SEC 5/s, Yahoo 2/s | `backend/app/container.py:53-61` |

### 10.5 שער ה-compliance

- כלל דטרמיניסטי, בלי LLM: שפה מבטיחה ("guaranteed", "risk-free") נכשלת, שפה מוגזמת מסומנת, והמלצה שורית חייבת להזכיר סיכון (`backend/app/domain/compliance.py:1-60`).
- `AgentRunner` מפעיל את השער על כל תוצאה לפני שמירה (`backend/app/agents/compliance.py`, `backend/app/agents/runner.py:170`). `fail` מחליף את הנימוק בהודעה ניטרלית ושומר את המקור ב-`compliance.original_reasoning`.
- ההמלצה מריצה ביקורת מחמירה משלה ומצרפת `DISCLAIMER` לכל תוצאה (`backend/app/agents/recommendation.py:7-10`).
- תוצאות ישנות שנשמרו לפני השער: `scripts.review_compliance` (`CLAUDE.md:60-61`).

### 10.6 אידמפוטנטיות

- `agent_results` ייחודי ל-(`agent_type`, `symbol`, `run_date`). upsert, לא כפילויות (`backend/app/models/agent_result.py:1-21`).
- "היום" תמיד `market_today()` באזור הזמן של ניו יורק (`backend/app/core/clock.py:1-7`).
- `decision_outcomes`: שורה שנסגרה לא נוגעים בה שוב (`backend/app/pipeline/settlement.py:12-16`).
- worker שני בטעות מבזבז קריאות אבל לא משחית נתונים (`backend/app/worker.py:4-8`). ה-advisory lock מונע גם את הבזבוז.

### 10.7 טיפול בשגיאות

- agent שנכשל לא מפיל את ה-pipeline: `RunOutcome(status="failed")` ו-`agent_runs.error = str(exc)` (`backend/app/agents/runner.py:181-183`).
- המודל לא זמין: הסוכן חוזר לאות הכמותי שלו, וה-`needs_review` מקבל את הסיבה. אין HOLD שקט (`backend/app/agents/runner.py:270-280`).
- שדה חסר נשאר `None` ומוצג N/A, ולא 0 (`CLAUDE.md:116`).
- כישלון settlement נרשם ולא עוצר את ה-pipeline (`backend/app/agents/scheduler.py:82-86`).

### 10.8 ביצועים, rendering ו-i18n

- ריצה של 5 מניות: כ-70 קריאות LLM וכ-6 דקות עם המתנה למכסות (`backend/app/core/config.py:53-57`). 9 מניות: 126 ריצות סוכן ביום, רובן `reused` (יומן הייצוב ב-`docs/plans/stabilization.md`).
- cache בזיכרון של כל תהליך, TTL ברירת מחדל 6 שעות (`backend/app/core/config.py:107`).
- ה-proxy של הדשבורד `force-dynamic` ו-`cache: "no-store"` (`frontend/src/app/api/backend/[...path]/route.ts:15`, `70`). ה-caching בצד הלקוח הוא של TanStack Query.
- אין תקציב ביצועים מוגדר בקוד או במסמכים.
- ממשק המשתמש באנגלית בלבד. אין i18n. מסמכי עבודה חלקם בעברית (`docs/plans/stabilization.md`, `docs/agent-data-sources.md`).

---

## 11. סביבות ופריסה

| סביבה | איפה | DB | שירותי גיבוי | הערות | מקור |
|---|---|---|---|---|---|
| `dev` | ה-Mac: `uvicorn --reload`, `npm run dev`, בדיקות | SQLite בזיכרון לבדיקות. **`backend/.env` מצביע על ה-DB של production** | אין | אין DB נפרד לפיתוח | `.claude/dev-team.json` (`environments[0]`), `backend/tests/conftest.py:8-9` |
| `ci` | GitHub Actions (`ci.yml`) | `postgres:16-alpine` service ו-SQLite | stack מלא ב-compose ל-smoke test | jobs: `backend`, `frontend`, `docker` | `.github/workflows/ci.yml` |
| `production` | Docker Compose על ה-Mac של הבעלים | volume `postgres_data`, `127.0.0.1:5433` (`DB_PORT`) | פרופיל `backup` אופציונלי | המחשב צריך להיות ער ב-18:30 ניו יורק. `pmset` מעיר אותו | `.claude/dev-team.json` (`environments[1]`), `docs/plans/stabilization.md` |
| שרת (מתועד, לא פעיל) | שרת Linux עם Caddy, HTTPS וגיבוי | כמו production | `backup` | runbook מלא | `docs/deploy.md` |

**קונפיגורציית `environments` המוצעת:** הקיימת ב-`.claude/dev-team.json` נכונה ומתאימה למה שמצאתי. אני מציע להוסיף ל-`access_patterns` של production דפוס אחד: `scripts\.(backtest_weights|agent_card|track_report|token_report|schedules|preflight)\b` וגם `evals\.(run|capture)\b`. כשהם רצים מתוך `backend/` עם `backend/.env`, גם סקריפטים "לקריאה בלבד" מתחברים ל-DB של production, ו-`evals.run --yes` עולה כסף.

**שדרוג (מ-`docs/deploy.md:114`):** `git pull` ואז `up -d --build`. ה-migrations רצות קודם דרך `migrate`. אין workflow של release ואין images מפורסמים (`FUTURE_IMPROVEMENTS.md:32`).

---

## 12. פקודות (תואמות `commands.*` ב-`.claude/dev-team.json`)

| מטרה | פקודה |
|---|---|
| install | `(cd backend && .venv/bin/python -m pip install -r requirements-dev.txt) && (cd frontend && npm ci)` |
| lint | ruff + black (backend), `npm run lint`, actionlint, hadolint, shellcheck |
| typecheck | `cd frontend && npm run typecheck` (אין type check ל-backend) |
| test | pytest עם `DATABASE_URL=sqlite+aiosqlite:///:memory:` ואז `npm test` |
| e2e | `cd frontend && npm run test:e2e` |
| build | `cd frontend && npm run build` |
| security_scan | bandit, pip-audit, `npm audit`, zizmor |

**פקודות הפעלה, לא בבדיקות השער ופוגעות ב-production:** `docker compose up`, `alembic upgrade head`, `python -m scripts.run_pipeline`, `python -m app.worker` (`CLAUDE.md:13-81`).

---

## 13. מגבלות ידועות

1. **משתמש יחיד.** מפתח API אחד בלי scopes, Basic auth אחד, אין משתמשים או tenants (`FUTURE_IMPROVEMENTS.md:174-175`).
2. **Production על מחשב נייד.** ריצה יומית מוחמצת כשהמכסה סגור או כשהמחשב ישן יותר מ-16 שעות (`docs/plans/stabilization.md`: 2026-11-09, 2026-11-11).
3. **מתזמן יחיד בזיכרון.** ה-jobstore של APScheduler בזיכרון, ולכן retries מתוכננים נעלמים כשה-worker מופעל מחדש **[הסקה מ-`scheduler.py:208` בלי jobstore מוגדר]**.
4. **cache ומכסות LLM לכל תהליך.** ה-API וה-worker לא חולקים cache. רק מונה FMP וההוצאה היומית נשמרים ב-DB (`backend/app/providers/cache.py:10-12`, `FUTURE_IMPROVEMENTS.md:114`).
5. **ספקים חינמיים.** FMP חינמי: אין transcripts ואין institutional ownership. Yahoo חוסם crumb בענן (`CLAUDE.md:116`, `FUTURE_IMPROVEMENTS.md:41-58`).
6. **הנחת שעת סגירה 16:00 ET.** אין לוח חגים (`FUTURE_IMPROVEMENTS.md:85`).
7. **ריצה היסטורית.** snapshots חיים (`info`, הערכות) חסרים, כך ש-valuation ו-fundamentals חלשים בתאריכי עבר (`backend/app/providers/point_in_time.py:13-22`, `FUTURE_IMPROVEMENTS.md:97`).

---

## 14. Tech-debt candidates

| # | Item | Evidence | Impact | Priority |
|---|---|---|---|---|
| 1 | `main` is not protected; the only ruleset is disabled | `gh api .../branches/main/protection` → 404 "Branch not protected"; ruleset `adminn` `enforcement: disabled`; `FUTURE_IMPROVEMENTS.md:11` (HIGH) | A red CI or a direct push can reach the production branch, which is also the deploy source | P1 |
| 2 | No evidence of production DB backups from this checkout | `./backups/` does not exist although `backup` mounts it (`docker-compose.yml:141-142`); backups are opt-in (`docker-compose.yml:133`); off-host copy open (`FUTURE_IMPROVEMENTS.md:29`) | Loss of the Mac disk loses the portfolio ledger and the decision history that the track record needs; neither can be regenerated | P1 |
| 3 | (תוקן 2026-12-09: ההנחה הייתה שגויה; `localhost:5432` הוא Postgres מקומי של Homebrew, ו-production ב-5433. `backend/.env` מצביע עכשיו על `agentsforstocks_dev`, ו-T-1 הוסיף guard לפי שם ה-DB) Local `backend/.env` points at the production DB; no dev database | `.claude/dev-team.json` `environments[0].notes`; `backend/app/core/config.py:15` (`env_file=".env"`); `backend/alembic/env.py:19` | Any `alembic`, `scripts.*` or `uvicorn` started from `backend/` reads and writes live data | P1 |
| 4 | Laptop as production host: daily runs missed when asleep | `docs/plans/stabilization.md` log (2026-11-09, 2026-11-11); `backend/app/agents/scheduler.py:53` | Gaps in daily results and in the settled track record | P2 |
| 5 | Planned retries live only in APScheduler's in-memory jobstore | `backend/app/agents/scheduler.py:208` (no jobstore); `backend/app/pipeline/retry.py:68-76` | A worker restart between a failure and its retry loses the retry silently | P2 |
| 6 | Manual pipeline runs execute as an asyncio task inside the API process | `backend/app/pipeline/launcher.py:82`; `backend/app/container.py:91-92` (cancelled on shutdown) | An API restart or deploy cancels a running manual run; pipeline CPU work shares the HTTP event loop | P2 |
| 7 | App, Grafana and backup all use one DB user, `postgres` by default | `docker-compose.yml:26`, `40`, `156-160`; `FUTURE_IMPROVEMENTS.md:109` | No least privilege: the API and Grafana can run DDL; a Grafana compromise is full DB access | P2 |
| 8 | HTTP logs have no request or correlation id | `backend/app/middleware/request_logging.py:31-37` | An API error cannot be tied to its proxy request or to the pipeline run it started | P2 |
| 9 | Dashboard Basic auth has no rate limit or lockout | `frontend/src/proxy.ts:12-31`; `infra/caddy/Caddyfile` (no rate limit) | Password brute force is possible once the `https` profile exposes the dashboard | P2 |
| 10 | Unpinned OpenViking image and package | `docker-compose.yml:176`, `195` (`:main`); `backend/requirements-knowledge.txt` (`openviking>=0.5.3`); contradicts `CLAUDE.md:163` | Non-reproducible builds and supply-chain drift in the optional knowledge profile | P2 |
| 11 | No backend type check | `.claude/dev-team.json` `commands.typecheck` (frontend only); `FUTURE_IMPROVEMENTS.md:99` | The provider Protocol and other contracts are checked only by tests | P2 |
| 12 | CI does not run all the gate tools the config lists | `.github/workflows/ci.yml:48-66` (ruff, black, bandit, pip-audit) vs `commands.lint` / `commands.security_scan` (actionlint, hadolint, shellcheck, zizmor) | Workflow, Dockerfile and shell defects pass CI and surface only in local runs | P2 |
| 13 | Raw exception text stored and returned by the API | `backend/app/agents/runner.py:182-183`; `backend/app/schemas/api.py:148`, `178` | Internal details (URLs, provider messages) reach the dashboard; no stable public error codes | P3 |
| 14 | Settings defaults drift from the documented setup | `backend/app/core/config.py:35-36` (`claude-haiku-4-5`, `claude-sonnet-4-6`) vs `README.md:106` (Haiku 5.5); `config.py:41` (`anthropic`) vs `.env.example` (`chain`); `config.py:94` (`openviking_enabled=True`) while `openviking` is not in `requirements.txt` | A run without `.env` behaves differently from the documented one | P3 |
| 15 | Documentation drift | `FUTURE_IMPROVEMENTS.md:107` (misfire grace "1 hour") vs `scheduler.py:53` (16 h); `CLAUDE.md:237` lists 4 models of 11; `README.md:180` (Node 22) vs `frontend/Dockerfile` (`node:26-alpine`); untracked `AGENTS.md` duplicates `CLAUDE.md` | Agents and contributors act on stale facts; two rule files drift apart | P3 |
| 16 | Agent run keeps a DB transaction open across fetch and model calls | `backend/app/agents/runner.py:142-179` (one session from `stored_at` to `commit`) | Connections sit idle in transaction for the length of LLM calls (up to the 60 s quota wait plus timeouts) [inferred] | P3 |
| 17 | No foreign keys; relations are logical only | `backend/app/models/*.py` (no `ForeignKey`) | Orphans are possible (e.g. `llm_calls` after pruning, by design); integrity rests on code | P3 |
| 18 | CORS configured for a path the browser never uses | `backend/app/main.py:62-68` (`localhost:3000`, credentials, all methods) | Dead, misleading config; wrong if the API is ever exposed directly | P3 |
| 19 | Grafana runs with anonymous admin access | `docker-compose.yml:151`; `docs/deploy.md:141-142` | Safe only while bound to localhost; one port change exposes it | P3 |
| 20 | Provider cache and free-tier quota state are per process | `backend/app/providers/cache.py:10-12`; `FUTURE_IMPROVEMENTS.md:114` | API and worker duplicate fetches; quotas are re-seeded from the ledger instead of shared | P3 |

**סיכום:** 20 פריטים: 3 ב-P1, 9 ב-P2, 8 ב-P3.

</div>
