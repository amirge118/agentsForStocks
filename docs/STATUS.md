<div dir="rtl">

# Project status: agentsForStocks

| Field | Value |
|-------|-------|
| Current stage | ספרינט 2 הושלם; הבא: ספרינט 3 (T-26, T-27) |
| Mode | lite |
| Tracker | local · docs/BACKLOG.md |
| Repo | https://github.com/amirge118/agentsForStocks |
| Design | אין קובץ עיצוב; מערכת Hallmark ב-`.claude/skills/hallmark` |
| Staging | אין |
| Production | Docker Compose על המק (db, api, worker, frontend, backup); ה-DB על `127.0.0.1:5433` |

## Gates
- [x] Gate 0 — adoption (אושר 2026-12-08) (config, toolchain, baseline, reviews, backlog)
- [ ] Gate 1 — plan
- [ ] Gate 2 — design
- [ ] Gate 3 — production release

## User decisions
- 2026-12-08: אימוץ צוות הפיתוח. tracker מקומי, מצב lite, docs בעברית, ה-Docker במק הוא production.
- 2026-12-08: אישורי git קבועים לפרויקט: commit ו-push של feature branches, פתיחת PR, ומיזוג ל-main של PR מאושר על ידי ה-team-lead. ההחרגה מהכלל הגלובלי ניתנה במודע.
- 2026-12-08: הותקנו actionlint, hadolint ו-zizmor דרך brew.
- 2026-12-09: ספרינט 2 הושלם: PRs #113, #122, #123, #125, #126, #127. סיכום אחרי כל ספרינט נשמר ב-`docs/sprints/`, לבקשת המשתמש.
- 2026-12-09: ספרינט 1 אושר והושלם: PRs #118, #119, #120 מוזגו; הגנה על main; גיבוי יומי פעיל; Node 22.23 הותקן; נמחקו 21 containers עצורים (בלי volumes) באישור המשתמש.
- 2026-12-08: Gate 0 אושר. הקבצים `.agents/`, `.codex/`, `AGENTS.md` ו-`frontend/AGENTS.md` נכנסים לריפו. הורץ `npm ci` ב-frontend.

## Open questions
- לעדכן את Node המקומי ל-22.12 ומעלה (או 26, כמו ב-Dockerfile), כדי ש-`next build` יעבוד מקומית? (addressed to: user)

## Risks
| Risk | Impact | Owner | Mitigation |
|------|--------|-------|------------|
| הגיבויים לא מוצפנים ונמצאים רק על המק | אובדן המק מאבד גם את הגיבויים | devops | T-21: הצפנה ועותק מחוץ למק |
| דיסק ה-Docker מתמלא | ה-DB של production מפסיק לכתוב | devops | T-25: התראה ב-85% |
| main הוא גם production והמיזוגים מאושרים מראש | שינוי שגוי מגיע ישר ל-main | team-lead | מיזוג רק עם CI ירוק ואישור QA; בלי force push |

## Baseline (2026-12-08)
נבדק על `feat/agents-health-fixes` (HEAD 0742bdd). `git status` זהה לפני ואחרי, מלבד קבצי האימוץ.

| Command | Result | Notes |
|---|---|---|
| `commands.lint` — ruff | pass | |
| `commands.lint` — black | pass | |
| `commands.lint` — eslint | pass | |
| `commands.lint` — actionlint | fail | 3 אזהרות SC2337 בשלב run ב-`.github/workflows/ci.yml:154` (grep -q בתוך pipe) |
| `commands.lint` — hadolint | fail | 2 warnings: `backend/Dockerfile:16` DL3045, `backend/Dockerfile:42` DL3025; 2 info DL3066 |
| `commands.lint` — shellcheck | pass | |
| `commands.typecheck` — tsc | pass | |
| `commands.test` — pytest | pass | 821 passed, 7 skipped, coverage 96.19%; בדיקות Postgres דולגו (אין `TEST_POSTGRES_URL`) |
| `commands.test` — jest | pass | 19 suites, 169 tests |
| `commands.e2e` — playwright | not-run | ה-build משתמש ב-`NEXT_PUBLIC_API_URL` מ-`frontend/.env.local`, שמצביע על ה-API של production; CI מריץ אותו |
| `commands.build` — next build | fail | ריצה 1: `SecurityFatalError` (next 16.4.3 מותקן מול 16.4.5 נעול). אחרי `npm ci`: `require() of ES Module .../magic-string/dist/index.mjs not supported`; Node המקומי 22.11.0, CI משתמש ב-22 העדכני וה-Dockerfile ב-node:26 |
| `commands.security_scan` — bandit | pass | |
| `commands.security_scan` — pip-audit | pass | No known vulnerabilities found |
| `commands.security_scan` — npm audit | pass | 0 vulnerabilities ב-production. כולל dev: 28 (1 critical ב-cross-spawn, Windows בלבד; 1 high ב-ws), כולם לא ישירים |
| `commands.security_scan` — zizmor | fail | 7 high (unpinned-uses), 3 low (artipacked) |
| CI (GitHub) | partial | הריצה האחרונה על main הצליחה; PR #116 של dependabot נכשל |

## Handoff log
<!-- newest first -->

### 2026-12-09 · team-lead · sprint 2
**Summary:** Sprint 2 done. Merged #126 (T-6 untrusted text, two security rounds), #123 (T-7), #122 (T-9, two QA rounds), #125 (T-11), the user's #113 after QA and a merge from main, and #127 (T-8, replaces #124). Live eval of T-6 on the provider chain: neutral before and after on the injected headline, 0% fallback; the first attempt had 100% fallback because the LLM env was loaded wrongly and was discarded. All Postgres test files now use the shared skip reason.
**Tracker:** T-6, T-7, T-8, T-9, T-11 → done; T-26 and T-27 created (bugs found by the tests).
**Checks run:** CI green on every merged PR; QA approved all; security approved #126; lead probes of the sanitizer.
**Next:** sprint 3 — T-26, T-27; T-21 waits for the backup destination.

### 2026-12-09 · team-lead · sprint 1
**Summary:** Sprint 1 done except T-21. Merged #118 (e2e isolated from production), #120 (actionlint, hadolint, zizmor green; actions pinned by SHA), #119 (auth fails closed; production DB name refused outside production; secrets hidden in startup errors). Protected main. Started daily backups and verified a restore. Fixed local build (stale .next cache; Node 22.23). Corrected the adoption claim: localhost:5432 is a local Homebrew Postgres, production is 127.0.0.1:5433.
**Tracker:** T-1, T-2, T-3, T-4, T-5, T-10, T-20 → done; T-21 → in-progress; T-25 created.
**Checks run:** CI green on all three PRs; QA approved all; security approved #120 and #119 (after one round of changes); restore test row counts identical; `next build` passes locally.
**Decisions:** dev DB `agentsforstocks_dev` on the local Homebrew Postgres; production guard patterns narrowed to the Docker stack and port 5433.
**Blockers / questions:** user: off-host destination for encrypted backups.
**Next:** sprint 2 — T-6, T-7, T-8, T-9, T-11.

### 2026-12-08 · team-lead · adoption
**Summary:** Adoption of agentsForStocks: config, toolchain (actionlint, hadolint, zizmor installed), baseline, three read-only reviews and a backlog of 23 items. No application code changed.
**Tracker:** local; T-1..T-23 created in docs/BACKLOG.md (P1: T-1..T-13, T-20, T-21; P2: T-14..T-19, T-22, T-23).
**Deliverables:** .claude/dev-team.json, docs/STATUS.md, docs/TOOLING.md, docs/LESSONS.md, docs/TEST_PLAN.md, docs/SECURITY_BASELINE.md, docs/ARCHITECTURE.md, docs/adr/0000-existing-stack.md, docs/BACKLOG.md.
**Checks run:** see Baseline. e2e not run (would reach the production API).
**Counts:** security 0 critical, 0 high, 6 medium, 9 low, 4 info; test gaps 22 (3 high, 15 medium, 4 low); tech debt 20 (3 P1, 9 P2, 8 P3). Counts match each report's table.
**Decisions:** production = the Docker stack on the Mac; guard patterns extended to every backend script that reads `backend/.env`.
**Assumptions:** the running containers (db, api, worker, frontend) mean the https, observability, knowledge and backup profiles are off.
**Blockers / questions:** user: npm ci for the stale frontend install; tracked or ignored agent files; branch protection; backups.
**Next:** team-lite — first sprint after the user confirms Gate 0.

### 2026-12-08 · software-architect · adoption
**Summary:** As-is architecture and ADR-0000 (14 inherited decisions). 11 migrations (0001-0011).
**Counts:** tech debt 20: 3 P1, 9 P2, 8 P3.
**Next:** devops — branch protection, backups, dev DB isolation, CI tool parity.

### 2026-12-08 · security-reviewer · adoption
**Summary:** Baseline audit, verdict CHANGES REQUESTED, no blockers. Report in docs/SECURITY_BASELINE.md.
**Counts:** 0 critical, 0 high, 6 medium, 9 low, 4 info.
**Checks run:** gitleaks history (13 false positives); semgrep and trivy not run.

### 2026-12-08 · qa-engineer · adoption
**Summary:** Test-gap review; report in docs/TEST_PLAN.md. No serious false greens found (not mutation-verified).
**Counts:** 22 gaps: 3 high, 15 medium, 4 low; 7 skipped tests, all Postgres.

</div>
