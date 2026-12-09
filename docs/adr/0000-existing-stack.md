<div dir="rtl">

# ADR-0000: הטכנולוגיות שירשנו

| שדה | ערך |
|---|---|
| סטטוס | Accepted (מתעד מצב קיים) |
| תאריך | 2026-12-08 |
| הקשר | אימוץ הפרויקט על ידי צוות הסוכנים. HEAD `0742bdd` |
| מסמך קשור | `docs/ARCHITECTURE.md` |

**סימון הנימוקים:** כשהסיבה כתובה בפרויקט, מצוין איפה. כשהיא לא כתובה בשום מקום ונגזרה מהקוד או מההקשר, מסומן **[inferred]**.

---

## הקשר

המערכת נבנתה לפני שהיה תיעוד החלטות. אין ADR קודם. המסמך הזה רושם את הבחירות שקיימות כבר, כדי שכל שינוי עתידי בהן יהיה ADR חדש שמחליף אותן במפורש, ולא סטייה שקטה. הוא לא בוחן חלופות מחדש: הבחירות כאן מתקבלות כקו בסיס.

---

## ההחלטות

### 1. Backend ב-Python 3.13 עם FastAPI

- **מה:** FastAPI 0.162, Starlette 1.10, Uvicorn, Pydantic ו-pydantic-settings (`backend/requirements.txt`, `README.md:101-111`).
- **למה:** האקוסיסטם הפיננסי (yfinance, pandas, NumPy) וה-SDK של Anthropic הם ב-Python **[inferred]**. Starlette מוצמד בנפרד כי גרסאות לפני 1.3.1 פגיעות (`backend/requirements.txt`, ההערה מעל `starlette`). Pydantic נותן structured outputs מאומתים (`backend/app/llm/client.py:1-6`).

### 2. PostgreSQL 16 עם SQLAlchemy 2 async ו-Alembic

- **מה:** asyncpg, SQLAlchemy 2.1 async, Alembic, 11 migrations (`backend/requirements.txt`, `backend/alembic/versions/`).
- **למה:** advisory locks בין תהליכים ל-`PipelineLock` (`backend/app/pipeline/lock.py:1-11`). מונים שנשמרים אחרי restart (`provider_calls`, `backend/app/models/provider_call.py:1-5`). SQLite בזיכרון לבדיקות מהירות (`CLAUDE.md:106`). הבחירה ב-Postgres עצמו **[inferred]**.
- **השלכה:** אין foreign keys והקשרים לוגיים בלבד (`backend/app/models/*.py`). `result_json` נשמר כ-`JSON` ולא `JSONB` (`backend/alembic/versions/0001_create_agent_results.py:27`).

### 3. סוכנים כמודולים רשומים, עם runner משותף ו-DAG

- **מה:** `@register_agent` לכל סוכן. `AgentRunner` אחד מחיל אידמפוטנטיות, חוזים, compliance, שמירה ו-audit. `PipelineOrchestrator` מריץ רמות מתוך גרף התלויות.
- **למה:** "Agents only describe *what* to analyse. The cross-cutting rules ... live once in `AgentRunner`" (`README.md:149-151`). הוספת סוכן היא קובץ אחד, בלי לגעת במתזמן (`backend/app/agents/registry.py:1-6`). semaphores במקום חלונות cron כדי לשמור על מגבלות FMP, SEC ו-Yahoo (`backend/app/pipeline/orchestrator.py:6-8`).

### 4. אידמפוטנטיות לפי (סוכן, מניה, יום מסחר בניו יורק)

- **מה:** unique constraint ו-upsert. `market_today()` בכל מקום (`backend/app/models/agent_result.py:1-21`, `backend/app/core/clock.py:1-7`).
- **למה:** כתוב כחובה ב-`CLAUDE.md:108-109`. ריצה חוזרת, worker כפול או job מאוחר לא משחיתים נתונים (`backend/app/worker.py:4-8`). ריצה בשעה 21:00 ET על שרת UTC היא עדיין "היום" של השוק (`backend/app/core/clock.py:4-6`).

### 5. APScheduler בתהליך worker יחיד

- **מה:** APScheduler 3.11 עם `AsyncIOScheduler`. ה-API רץ עם `RUN_SCHEDULER=false`, ו-`python -m app.worker` אחד מריץ את ה-jobs (`docker-compose.yml:21-25`, `70-85`).
- **למה:** תהליך API כפול לא יריץ את ה-job פעמיים (`backend/app/worker.py:4-8`). כבוי כברירת מחדל כי ריצה עולה מכסות FMP ו-LLM (`CLAUDE.md:173-174`). תור משימות (Celery/ARQ) נדחה "if APScheduler proves insufficient" (`FUTURE_IMPROVEMENTS.md:189`).
- **השלכה:** ה-jobstore בזיכרון. retries מתוכננים לא שורדים restart **[inferred מ-`backend/app/agents/scheduler.py:208`]**.

### 6. שרשרת LLM: חינמי קודם, Claude בסוף

- **מה:** `LLM_PROVIDER=chain` עם `LLM_CHAIN=gemini,groq,cerebras,anthropic:claude-haiku-5-5`. מכסות בצד הלקוח לכל ספק חינמי, ותקרה יומית בדולרים לקריאות בתשלום (`backend/app/llm/chain.py:1-19`, `backend/app/llm/quota.py`, `backend/app/llm/spend.py`).
- **למה:** "Free Tiers First, Through the Chain" (`CLAUDE.md:157-158`). "a loop, a retry storm or a misconfigured chain would only show on the invoice" (`backend/app/llm/spend.py:3-5`). Claude דרך structured outputs כדי שסוכנים יקבלו אובייקטים מוקלדים (`backend/app/llm/client.py:3-6`).
- **השלכה:** כל קריאה נרשמת ב-`llm_calls`, כולל הטקסט המלא כברירת מחדל (`CLAUDE.md:139-140`, `backend/app/core/config.py:84`).

### 7. ספקי נתונים: yfinance, FMP ו-SEC EDGAR דרך שכבת providers אחת

- **מה:** כל קריאה חיצונית עוברת דרך `app/providers/`: retry רק על שגיאות זמניות, rate limit לכל domain, TTL cache, ותקציב FMP יומי ב-DB (`CLAUDE.md:111-116`).
- **למה:** התוכנית החינמית של FMP (250 קריאות ביום) והמגבלות של SEC ושל Yahoo (`backend/app/container.py:53-61`, `backend/app/providers/fmp.py:6-10`). fallback ל-chart endpoint כי Yahoo חוסם את ה-crumb ב-hosts בענן (`CLAUDE.md:116`). ספקים בתשלום (Daloopa, S&P, Morningstar) נדחו לשלב MCP (`FUTURE_IMPROVEMENTS.md:158-162`).

### 8. שער compliance דטרמיניסטי

- **מה:** regex על נימוקים: שפה מבטיחה נכשלת, שפה מוגזמת מסומנת, disclaimer על כל המלצה (`backend/app/domain/compliance.py:1-14`).
- **למה:** "Deterministic on purpose: no LLM call, so re-runs give identical results" (`backend/app/domain/compliance.py:13`). הכללים מבוססים על SEC Marketing Rule (`backend/app/domain/compliance.py:4-5`). השער לכל סוכן, כדי שאף נימוק לא יגיע ל-API או ל-knowledge base בלי בדיקה (`backend/app/agents/compliance.py`).

### 9. Frontend ב-Next.js 16 עם TanStack Query, Zod וטיפוסים מ-OpenAPI

- **מה:** App Router, React 19, TypeScript 6 strict, Tailwind 4, shadcn/Radix. טיפוסים נוצרים מ-`openapi.json` ונבדקים מול סכמות Zod (`frontend/package.json`, `README.md:113-119`).
- **למה:** בטיחות טיפוסים מקצה לקצה: "`npm run typecheck` fails while a Zod schema ... no longer matches the generated types" (`CLAUDE.md:131-132`). לפרונט אין לוגיקה עסקית ואין גישה ל-DB (`CLAUDE.md:95`).

### 10. אימות: מפתח API לשרת, Basic auth לדשבורד, proxy בצד השרת

- **מה:** `X-API-Key` על כל `/api/v1`. Basic auth ב-`src/proxy.ts`. ה-proxy `/api/backend` מוסיף את המפתח בצד השרת (`CLAUDE.md:134-137`).
- **למה:** הדפדפן לעולם לא רואה את המפתח (`frontend/src/app/api/backend/[...path]/route.ts:4-5`). fail closed ב-production (`backend/app/core/config.py:17`, `frontend/src/lib/basic-auth.ts:34-37`). Basic auth מספיק למשתמש יחיד. OIDC נדחה "once there is more than one user" (`FUTURE_IMPROVEMENTS.md:174`).

### 11. Docker Compose עם פרופילים, על host אחד

- **מה:** `db`, `migrate`, `api`, `worker`, `frontend` כברירת מחדל. `https` (Caddy), `backup`, `observability`, `knowledge` כאופציה. כל הפורטים מלבד Caddy על `127.0.0.1` (`docker-compose.yml:1-13`).
- **למה:** שרת אחד מריץ הכל, "About 30 minutes" (`docs/deploy.md:3-5`). migrations לפני כל תהליך (`docker-compose.yml:53-60`). כרגע ה-host הוא ה-Mac של הבעלים, כי הוא נותן רשת אמיתית (Yahoo לא חסום) ונתונים שנשמרים (`docs/plans/stabilization.md`, "איפה מריצים").

### 12. OpenTelemetry אופציונלי, והמספרים המדויקים מה-DB

- **מה:** traces, מטריקות ולוגים ב-OTLP רק עם `OTEL_ENABLED=true`. Grafana LGTM בקונטיינר אחד (`docker-compose.yml:148-172`).
- **למה:** בבדיקות אין צורך בשום דבר, כי הכל no-op (`CLAUDE.md:145-146`). "Exact figures (tokens, cost, run counts) come from the DB ledger, not from Prometheus: `increase()` drops a series' first sample" (`CLAUDE.md:146`).

### 13. Evals לפני שינוי פרומפט, מודל או skill

- **מה:** `backend/evals/` (scenarios, outcomes), snapshots של פרומפטים ב-`tests/snapshots/prompts/` (`CLAUDE.md:148-155`).
- **למה:** "A prompt, model or skill change ships with an eval report" (`CLAUDE.md:155`). ה-CI מריץ את ה-harness במצב offline בלבד כי ריצה חיה עולה כסף (`CLAUDE.md:155`).

### 14. גרסאות מוצמדות בדיוק, ועדכונים דרך Dependabot

- **מה:** `==` ב-pip, בלי `^` ב-npm, Dependabot שבועי (`CLAUDE.md:160-165`, `.github/dependabot.yml`).
- **למה:** "Model training data lags the registries" (`CLAUDE.md:161`). החזקת גרסה היא החלטה מתועדת, למשל `aiosqlite==0.20.0` שנתקע ב-teardown (`backend/requirements-dev.txt`, ההערה מעל `aiosqlite`).
- **חריגים קיימים:** `openviking>=0.5.3` (`backend/requirements-knowledge.txt`) והתמונה `ghcr.io/volcengine/openviking:main` (`docker-compose.yml:176`, `195`). הם סותרים את הכלל ומופיעים כ-tech debt ב-`docs/ARCHITECTURE.md`.

---

## השלכות

**חיוביות**
- כללי ריצה (אידמפוטנטיות, audit, compliance, חוזים) כתובים פעם אחת ונבדקים בבדיקות.
- העלות צפויה: התוכנית החינמית של FMP ו-LLM חינמי מכסים ריצה יומית ב-$0 (`docs/plans/stabilization.md`, יומן הייצוב).
- חוזה ה-API נבדק בזמן build משני הצדדים.

**שליליות וסיכונים**
- הכל על host אחד, ומחשב נייד: אין זמינות גבוהה, ו-job מוחמץ כשהמחשב ישן.
- משתמש יחיד בכל שכבה: מפתח אחד, סיסמה אחת, משתמש DB אחד.
- cache ומכסות LLM בזיכרון של כל תהליך. ריבוי replicas ידרוש שכבה משותפת (`backend/app/providers/cache.py:10-12`).
- jobstore בזיכרון ו-pipeline ידני בתוך תהליך ה-API.

**מה ידרוש ADR חדש**
- החלפת המתזמן או מעבר לתור משימות.
- מעבר מ-Basic auth ל-OIDC או למשתמשים מרובים.
- מעבר מ-host יחיד לשרת או לענן, או פרסום images.
- הוספת ספק נתונים או ספק LLM שמחייב תשלום.
- כל טכנולוגיה חדשה. ה-ADR שמוסיף אותה גם מעדכן את `stack.layers` ואת `docs/TOOLING.md`.

</div>
