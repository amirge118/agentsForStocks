<div dir="rtl">

# Security baseline

ביקורת אבטחה בקריאה בלבד של security-reviewer באימוץ, 2026-12-08, על `feat/agents-health-fixes` (HEAD 0742bdd). אין בדוח ערכי סודות.

**פסק דין:** CHANGES REQUESTED, בלי חוסמים. 0 critical, 0 high, 6 medium, 9 low, 4 info (19 בסך הכל; נבדק מול הטבלה).

**עיקר הסיכון:** backend מקומי בלי auth מול ה-DB של production (SEC-01), התחברות לדשבורד בלי הגנה מ-brute force ובלי headers נגד framing (SEC-02, SEC-03), prompt injection מטקסט חיצוני שנשמר ומשמש שוב (SEC-04), והפרופילים האופציונליים של Grafana ו-OpenViking (SEC-05, SEC-06). סכומי ה-ledger לא מגיעים ל-prompts, ללוגים או לריפו.

**בקרות טובות שכבר קיימות:** השוואת מפתחות ב-constant time, ו-production מסרב לעלות בלי מפתחות של 32 תווים לפחות; כל `/api/v1` מאחורי dependency ברמת ה-router; ה-proxy של ה-frontend שומר את המפתח בצד השרת, מקבל רק path segments בטוחים ודורש same-origin ו-JSON בכתיבה; סמלים עוברים allowlist; hosts קבועים בלי redirects (אין SSRF); פענוח RSS ו-Form 4 ב-regex (אין XXE); לוגים מסוננים; SQL עם פרמטרים; containers כ-non-root; פורטים על `127.0.0.1` חוץ מ-Caddy; CI עם `contents: read` ובלי סודות.

## Findings

**תיקון 2026-12-09:** ב-SEC-01 ההנחה ש-`backend/.env` מצביע על ה-DB של production הייתה שגויה. `localhost:5432` הוא Postgres מקומי של Homebrew, ו-production מפורסם על `127.0.0.1:5433`. התיקון (PR #119) מוזג בכל זאת: auth נכשל סגור, ו-DB בשם `agentsforstocks` נדחה מחוץ ל-production.


| ID | Sev | Status | Title | Evidence | Recommendation |
|---|---|---|---|---|---|
| SEC-01 | medium | confirmed | Dev backend runs without auth against the production DB | `backend/.env` has `DATABASE_URL` but no `API_KEYS`/`ENVIRONMENT` (names only); `backend/app/core/config.py:143-149`; `backend/app/api/auth.py:43-44`; `frontend/src/lib/basic-auth.ts:43` | Fail closed unless an explicit dev opt-out; refuse a non-local DB in dev; point `backend/.env` at a dev DB |
| SEC-02 | medium | confirmed | Dashboard Basic auth has no brute-force protection or session controls | `frontend/src/proxy.ts:12-31`, `frontend/src/lib/basic-auth.ts:38-48`, `infra/caddy/Caddyfile:5-14` | Rate limit / lockout, log failures, enforce minimum password length |
| SEC-03 | medium | confirmed | No anti-framing header or CSP | `infra/caddy/Caddyfile:7-12`, `frontend/next.config.ts:3-8` | `frame-ancestors 'none'`, `X-Frame-Options: DENY`, baseline CSP in Caddy and Next |
| SEC-04 | medium | confirmed | Prompt injection from external text; output stored and reused | `backend/app/agents/sentiment.py:69-72`, `backend/app/agents/formatting.py:20-23`, `backend/app/providers/edgar.py:117,174` | Delimit untrusted text, instruct the model to treat it as data, strip and cap; injection eval case |
| SEC-05 | medium | confirmed (config) | Grafana with anonymous admin holds DB superuser credentials (observability profile) | `docker-compose.yml:151,156-163`, `infra/grafana/datasources.yaml:9-16` | Read-only role without portfolio tables; anonymous off or Viewer |
| SEC-06 | medium | confirmed | OpenViking: mutable `:main` tag, writable config mount, no auth by default (knowledge profile) | `docker-compose.yml:176,182,195,202`, `infra/openviking/ov.conf.example:7` | Pin by digest, mount `:ro`, require `root_api_key` |
| SEC-07 | low | confirmed | DB password falls back to `postgres`; app connects as superuser | `docker-compose.yml:26,41,137,159` | `${POSTGRES_PASSWORD:?}`; least-privilege app role |
| SEC-08 | low | confirmed | Actions pinned by tag; checkout persists credentials (zizmor rates high) | `.github/workflows/ci.yml:40,41,78,79,103,120,131` | Pin by SHA; `persist-credentials: false` |
| SEC-09 | low | confirmed | Base images pinned by tag, not digest | `backend/Dockerfile:10,20`, `frontend/Dockerfile:8,14,22`, `docker-compose.yml:37,106,132,153` | Pin by digest; Dependabot bumps |
| SEC-10 | low | confirmed (local) | Vulnerable Next.js installed locally (16.4.3 vs 16.4.5 locked) | `frontend/node_modules/next`, `frontend/package-lock.json:10066-10067` | `npm ci`; verify the running image with `trivy image` |
| SEC-11 | low | confirmed | Secret files world-readable | `backend/.env`, `infra/openviking/ov.conf` are 0644 | `chmod 600` |
| SEC-12 | low | confirmed | init-env prints the dashboard password | `infra/deploy/init-env.sh:35` | Print the `.env` path instead |
| SEC-13 | low | confirmed | Unbounded request lists and provider bodies | `backend/app/schemas/api.py:131,220`, `backend/app/providers/http.py:127`, `backend/app/providers/edgar.py:62-65` | `max_length`; byte cap on responses |
| SEC-14 | low | confirmed | Auth negative test covers a fixed list of 6 routes | `backend/tests/integration/test_auth.py:41-50` | Enumerate `app.routes` |
| SEC-15 | low | confirmed | Backups are unencrypted and include the ledger | `infra/backup/backup.sh:15`, `docker-compose.yml:142` | Encrypt (e.g. `age`), restrict permissions |
| SEC-16 | info | confirmed | Backend CORS broader than needed | `backend/app/main.py:62-68` | Remove or narrow |
| SEC-17 | info | confirmed | `/health`, `/docs`, `/openapi.json` without auth (bound to localhost) | `backend/app/main.py:60,76` | Disable docs in production |
| SEC-18 | info | confirmed | Full prompt/reply capture on by default (no portfolio data found in prompts) | `backend/app/core/config.py:84` | Test that agents/llm never import portfolio modules |
| SEC-19 | info | confirmed | gitleaks history: 13 hits, all false positives | `backend/data/snapshots/*/manifest.json`, test cache keys, CI-generated key | `.gitleaksignore` for these fingerprints |

## בדיקות שלא רצו
- **semgrep ו-trivy:** לא רצו, כי הם שולחים בקשות או מורידים bundle. לכן אין SAST מעבר ל-bandit ואין סריקת CVE ל-images.
- **בדיקות מבוססות docker:** אסורות בביקורת. ברירת המחדל anonymous-admin של Grafana ו-DNS rebinding לא אומתו.
- **`POSTGRES_PASSWORD`:** לא נבדק אם הוא מוגדר, כי ערכי `.env` לא נקראו.

## שאלות פתוחות
- האם פרופיל `https` פעיל, כלומר האם הדשבורד חשוף לאינטרנט?
- האם הפרופילים `observability` ו-`knowledge` רצים ב-production?

התשובות משנות את החומרה של SEC-02, SEC-03, SEC-05 ו-SEC-06.

</div>
