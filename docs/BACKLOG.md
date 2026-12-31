# Backlog

Local tracker. Created by the adoption on 2026-12-08 from `docs/STATUS.md` (baseline),
`docs/SECURITY_BASELINE.md` (SEC-*), `docs/TEST_PLAN.md` (G*) and `docs/ARCHITECTURE.md` (tech debt).
Nothing here is fixed yet. "confirmed by lead" = the lead read the cited lines or reproduced the result.

Context from the lead (2026-12-08, `docker ps`): the running production stack is db, api, worker and
frontend only. The `https`, `observability` and `knowledge` profiles are not running, so SEC-02,
SEC-03, SEC-05 and SEC-06 are not exposed today.

## Sprint 1 — protect the data, green gate (done 2026-12-09 except T-21)
T-1, T-2, T-3, T-4, T-5, T-10, T-20 done; T-21 in progress. Summary: `docs/sprints/sprint-1.md`.

## Sprint 2 — tests where SQLite hides production, prompt injection (done 2026-12-09)
T-6, T-7, T-8, T-9, T-11 done. Summary: `docs/sprints/sprint-2.md`.

## Later

### T-1 · Dev backend must not run without auth against the production DB
- type: bug
- status: done
- owner: agent-backend
- area: backend
- priority: P1
- links: SEC-01, ARCH #3
- evidence: `backend/app/core/config.py:143-149` (`auth_enabled` is false without keys outside production), `backend/app/api/auth.py:43-44` — confirmed by lead. Correction 2026-12-09: `backend/.env` pointed at `agentsforstocks` on the local Homebrew Postgres (localhost:5432), not at production (127.0.0.1:5433)
- acceptance:
  - [ ] Given no `API_KEYS` and no explicit dev opt-out, When Settings load, Then startup fails with a clear message
  - [ ] Given a development environment, When `DATABASE_URL` points at the production database, Then startup refuses unless explicitly allowed
  - [ ] A dev database is documented and `backend/.env.example` points at it
- log:
  - 2026-12-08 team-lead: created from adoption
  - 2026-12-09 team-lead: merged PR #119 (QA approve; security approve after fixes). backend/.env now has API_KEYS and points at agentsforstocks_dev (local), migrated to 0011
### T-2 · Local frontend install is stale and `next build` fails
- type: bug
- status: done
- owner: agent-frontend
- area: frontend
- priority: P1
- links: SEC-10, G22
- evidence: baseline `npm run build` → `SecurityFatalError: Your version of Next.js is affected by a known security vulnerability`; `node_modules/next` 16.4.3 vs `package-lock.json` 16.4.5 — confirmed by lead
- acceptance:
  - [x] `npm ci` from the lockfile (next 16.4.5)
  - [ ] Given Node 22.12+ locally, When `commands.build` runs, Then it passes
  - [ ] The running production image's Next.js version is verified (`trivy image` or `npm ls next` in the container, with approval)
- log:
  - 2026-12-08 team-lead: created; running `commands.install` needs the user's approval
  - 2026-12-08 team-lead: `npm ci` run with approval, next is 16.4.5. The build now fails with `require() of ES Module .../magic-string/dist/index.mjs not supported` because the local Node is 22.11.0 (require(esm) needs 22.12+; CI uses the latest 22, the Dockerfile node:26). Remaining: upgrade local Node (user's machine, needs approval)
  - 2026-12-09 team-lead: Node 22.23.5 installed (Homebrew node@22, PATH in ~/.zshrc); real cause of the build error was a stale frontend/.next cache; `commands.build` passes
### T-3 · actionlint fails on the CI workflow (SC2337)
- type: bug
- status: done
- owner: agent-devops
- area: ci
- priority: P1
- evidence: baseline `actionlint` → 3 × SC2337 in `.github/workflows/ci.yml:154` (grep -q inside a pipe under pipefail) — confirmed by lead
- acceptance:
  - [ ] `actionlint` exits 0
- log:
  - 2026-12-09 team-lead: merged PR #120
### T-4 · hadolint warnings in backend/Dockerfile
- type: bug
- status: done
- owner: agent-devops
- area: infra
- priority: P1
- evidence: baseline `hadolint` → `backend/Dockerfile:16` DL3045, `backend/Dockerfile:42` DL3025 (warnings); DL3066 info in both Dockerfiles — confirmed by lead
- acceptance:
  - [ ] `hadolint backend/Dockerfile frontend/Dockerfile` exits 0 (DL3066 may be ignored with a documented reason)
- log:
  - 2026-12-09 team-lead: merged PR #120
### T-5 · Pin GitHub Actions by SHA and stop persisting checkout credentials
- type: bug
- status: done
- owner: agent-devops
- area: ci
- priority: P1
- links: SEC-08
- evidence: baseline `zizmor --offline .github/workflows` → 7 high unpinned-uses, 3 low artipacked; `.github/workflows/ci.yml:40,41,78,79,103,120,131` — confirmed by lead
- acceptance:
  - [ ] `zizmor --offline .github/workflows` exits 0
  - [ ] Dependabot keeps the pinned SHAs updated
- log:
  - 2026-12-09 team-lead: merged PR #120 (5 actions pinned to verified SHAs)
### T-6 · Treat external text in prompts as untrusted data
- type: story
- status: done
- owner: agent-backend
- area: agents
- priority: P1
- links: SEC-04
- evidence: `backend/app/agents/sentiment.py:69-72`, `backend/app/agents/formatting.py:20-23`, `backend/app/providers/edgar.py:117,174` — unverified by lead
- acceptance:
  - [ ] News, filing text and knowledge memory are wrapped in delimiters and the prompts say to treat them as data
  - [ ] Control characters stripped and length capped per item
  - [ ] An eval case with an injected headline does not change the signal; prompt snapshots updated
  - [ ] Eval before/after per CLAUDE.md section 16
- log:
  - 2026-12-09 team-lead: merged PR #126 (security approved after two rounds). Live eval on the provider chain: the injected headline gave neutral both before and after T-6 (100% accuracy and stability, 0% fallback), so this attack does not separate the versions; T-6 is defense in depth
### T-7 · Pipeline lock: test the Postgres advisory-lock path
- type: task
- status: done
- owner: agent-qa
- area: tests
- priority: P1
- links: G3
- evidence: `backend/app/pipeline/lock.py:44-89` uncovered (59%) — unverified by lead
- acceptance:
  - [ ] On Postgres: two engines contend; lock released when the connection drops; `acquire(wait_seconds)` times out; unlock failure logs and closes
- log:
  - 2026-12-09 team-lead: merged PR #123; lock.py coverage 59% → 100%
### T-8 · Scheduler catch-up: test behavior, not configuration
- type: task
- status: done
- owner: agent-qa
- area: tests
- priority: P1
- links: G4
- evidence: `backend/tests/unit/test_scheduler.py:20-31` asserts only `misfire_grace_time` and `coalesce` — unverified by lead
- acceptance:
  - [ ] A job 3 h late runs; one 17 h late is dropped; three missed days coalesce into one run
- log:
  - 2026-12-09 team-lead: user's PR #113 (16 h grace, coalesce) merged after QA and a merge from main; tests merged as PR #127 (replaces #124)
### T-9 · Postgres round-trips for money columns and upserts
- type: task
- status: done
- owner: agent-qa
- area: tests
- priority: P1
- links: G2
- evidence: `backend/alembic/versions/0009_portfolio_transactions.py:21` (`Numeric(18,6)`); only 7 Postgres tests in `backend/tests/integration/test_postgres.py` — unverified by lead
- acceptance:
  - [ ] Ledger entries with fractional shares and fees round-trip as exact Decimals on Postgres
  - [ ] Re-settling outcomes and closes is idempotent on Postgres
- log:
  - 2026-12-09 team-lead: merged PR #122 (deterministic after QA round 2)
### T-10 · E2E must never reach the production API
- type: bug
- status: done
- owner: agent-frontend
- area: tests
- priority: P1
- links: G19
- evidence: `frontend/playwright.config.ts:25-34` does not pin `BACKEND_URL`/`BACKEND_API_KEY`; the build reads `frontend/.env.local` — unverified by lead
- acceptance:
  - [ ] The webServer env sets an unroutable `BACKEND_URL` and an empty key; the run fails if the proxy is reached
  - [ ] `commands.e2e` can then run locally and is added to the baseline
- log:
  - 2026-12-09 team-lead: merged PR #118
### T-11 · CI fails when the Postgres tests are skipped
- type: task
- status: done
- owner: agent-devops
- area: ci
- priority: P1
- links: G1
- evidence: `backend/tests/integration/test_postgres.py:27-30` module-level skip; `.github/workflows/ci.yml:30-31` — unverified by lead
- acceptance:
  - [ ] With `CI=true` and no `TEST_POSTGRES_URL` (or any skip in that module), the backend job fails
- log:
  - 2026-12-09 team-lead: merged PR #125; every Postgres test file now uses POSTGRES_SKIP_REASON from tests/ci_guard.py
### T-12 · Dashboard login hardening and anti-framing headers (before enabling `https`)
- type: story
- status: todo
- owner: agent-frontend
- area: frontend
- priority: P1
- links: SEC-02, SEC-03
- evidence: `frontend/src/proxy.ts:12-31`, `frontend/src/lib/basic-auth.ts:38-48`, `infra/caddy/Caddyfile:5-14`, `frontend/next.config.ts:3-8` — unverified by lead; not exposed while the `https` profile is off
- acceptance:
  - [ ] Failed logins are rate-limited and logged; a short dashboard password refuses to start
  - [ ] Responses carry `frame-ancestors 'none'` / `X-Frame-Options: DENY` and a baseline CSP

### T-13 · Grafana and OpenViking profiles: least privilege (before enabling them)
- type: story
- status: todo
- owner: agent-devops
- area: infra
- priority: P1
- links: SEC-05, SEC-06
- evidence: `docker-compose.yml:151,156-163,176,182,195,202`, `infra/grafana/datasources.yaml:9-16` — unverified by lead; profiles not running today
- acceptance:
  - [ ] Grafana uses a read-only role with no access to portfolio tables; anonymous access is off or Viewer
  - [ ] OpenViking image pinned by digest, `ov.conf` mounted read-only, `root_api_key` required

### T-14 · Run the full lint and security gate in CI
- type: task
- status: todo
- owner: agent-devops
- area: ci
- priority: P2
- links: G15
- acceptance:
  - [ ] CI runs actionlint, zizmor, hadolint and shellcheck (after T-3, T-4, T-5)

### T-15 · Infra hardening (low)
- type: task
- status: todo
- owner: agent-devops
- area: infra
- priority: P2
- links: SEC-07, SEC-09, SEC-11, SEC-12, SEC-15
- acceptance:
  - [ ] `${POSTGRES_PASSWORD:?}` and a least-privilege app role
  - [ ] Base images pinned by digest
  - [ ] `backend/.env` and `infra/openviking/ov.conf` are mode 600
  - [ ] `init-env.sh` no longer prints the password
  - [ ] Backups encrypted

### T-16 · Input and response size limits; auth test over all routes
- type: task
- status: todo
- owner: agent-backend
- area: backend
- priority: P2
- links: SEC-13, SEC-14, G9
- acceptance:
  - [ ] `max_length` on list fields; response bodies capped in `HttpClient`
  - [ ] A test enumerates `app.routes` under `/api/v1` and asserts 401 without a key

### T-17 · Test gaps (medium/low) from the test plan
- type: task
- status: todo
- owner: agent-qa
- area: tests
- priority: P2
- links: G5, G6, G7, G8, G10, G11, G12, G13, G14, G16, G17, G18, G20, G21
- acceptance:
  - [ ] Each gap is split into its own item when picked up; order per `docs/TEST_PLAN.md`
  - [ ] G8 waits for a product decision on `original_reasoning`

### T-18 · Toolchain gaps: SAST rules, image scan, local Postgres tests
- type: task
- status: todo
- owner: agent-devops
- area: tooling
- priority: P2
- acceptance:
  - [ ] semgrep with a fixed local ruleset proposed (no `--config auto`)
  - [ ] `trivy image` on the built images, on demand
  - [ ] A disposable local Postgres for `TEST_POSTGRES_URL`, separate from production

### T-19 · Housekeeping: untracked agent files and SEC-16..SEC-19
- type: task
- status: todo
- owner: agent-devops
- area: repo
- priority: P2
- links: SEC-16, SEC-17, SEC-18, SEC-19
- acceptance:
  - [ ] Decide with the user whether `.agents/`, `.codex/`, `AGENTS.md`, `frontend/AGENTS.md` are tracked or ignored
  - [ ] CORS narrowed, docs disabled in production, portfolio-import guard test, `.gitleaksignore`

### T-20 · Protect `main` (required CI, no direct push)
- type: task
- status: done
- owner: agent-devops
- area: repo
- priority: P1
- links: ARCH #1
- evidence: `gh api repos/amirge118/agentsForStocks/branches/main/protection` → 404 "Branch not protected"; ruleset `adminn` is `disabled` — confirmed by lead
- acceptance:
  - [ ] `main` requires the CI jobs to pass and a PR; force push and deletion blocked
  - [ ] The user approves the GitHub setting change before it is applied
- log:
  - 2026-12-09 team-lead: branch protection on main: the 3 CI jobs required, enforce_admins on, no force push or deletion, no required review (single maintainer)
### T-21 · Production database backups with an off-host copy
- type: task
- status: in-progress
- owner: agent-devops
- area: infra
- priority: P1
- links: ARCH #2, SEC-15
- evidence: `./backups/` does not exist; the `backup` service is an opt-in profile (`docker-compose.yml:133,141-142`) and is not in `docker ps` — confirmed by lead
- acceptance:
  - [ ] Daily encrypted dumps of the production DB, with an off-host copy
  - [ ] A restore into a scratch instance is tested once and documented in `docs/deploy.md`
  - [ ] Enabling the profile on production is approved by the user
- log:
  - 2026-12-09 team-lead: backup profile running (daily pg_dump, 14 days); first dump restored into a scratch Postgres with identical row counts (agent_results 1709, decision_outcomes 342, llm_calls 1081, portfolio_transactions 10, watchlist 9). Remaining: encryption and an off-host copy
### T-22 · Tech debt: runtime robustness (P2)
- type: task
- status: todo
- owner: agent-backend
- area: backend
- priority: P2
- links: ARCH #4, #5, #6, #7, #8, #13, #16
- acceptance:
  - [ ] Each row is split into its own item when picked up, with the evidence in `docs/ARCHITECTURE.md` (Tech-debt candidates)

### T-23 · Tech debt: supply chain, types and drift (P2)
- type: task
- status: todo
- owner: agent-devops
- area: repo
- priority: P2
- links: ARCH #10, #11, #14, #15, #17, #20
- acceptance:
  - [ ] Pin OpenViking; decide on mypy via ADR; fix the settings and documentation drift; review FK and shared-quota debt

### T-24 · Dev-only npm advisories
- type: task
- status: todo
- owner: agent-frontend
- area: frontend
- priority: P2
- evidence: `npm audit` (with dev) after `npm ci` → 28 vulnerabilities (26 moderate, 1 high `ws`, 1 critical `cross-spawn`, Windows-only); none direct; production audit is clean — confirmed by lead
- acceptance:
  - [ ] Transitive dev dependencies updated through their parents, or each remaining advisory documented as not applicable

### T-25 · Docker disk headroom for production
- type: task
- status: todo
- owner: agent-devops
- area: infra
- priority: P2
- evidence: 2026-12-08 the Docker VM disk was 100% full (0 bytes free for the production DB); freed to 68% by pruning build cache and 21 stopped containers — confirmed by lead
- acceptance:
  - [ ] A check (preflight or a scheduled job) warns when the db container's filesystem passes 85%
  - [ ] Documented cleanup routine in `docs/deploy.md`

### T-26 · Pipeline lock can stay held after a failed unlock
- type: bug
- status: done
- owner: agent-backend
- area: backend
- priority: P1
- evidence: `backend/app/pipeline/lock.py:46-47` closes the connection after a failed `pg_advisory_unlock`; with a pooled engine the connection returns to the pool still holding the session lock (QA reproduced on Postgres: after `close()` another engine is refused, after `invalidate()` it succeeds). Same gap in `acquire()` at `lock.py:81-83` — confirmed by QA on PR #123
- acceptance:
  - [ ] `invalidate()` before `close()` when the unlock failed, and in the `acquire()` exception path when the lock may have been taken
  - [ ] A Postgres test takes the lock for real, makes the unlock fail, and shows another engine can take it afterwards
- log:
  - 2026-12-28 team-lead: merged as #146

### T-27 · Concurrent daily-close saves return a 500
- type: bug
- status: done
- owner: agent-backend
- area: backend
- priority: P1
- evidence: `backend/app/repositories/daily_closes.py:20-31` reads then inserts with no ON CONFLICT; reached from `backend/app/api/v1/endpoints/portfolio.py:285-287`. Strict xfail in `backend/tests/integration/test_postgres_money.py` reproduces the `IntegrityError` — confirmed by QA on PR #122
- acceptance:
  - [ ] Insert with `ON CONFLICT DO NOTHING`; the strict xfail flips to XPASS and its marker is removed
- log:
  - 2026-12-28 team-lead: merged as #146

# Information site (planned 2026-12-26)

Plan: `docs/PRD.md`, `docs/ROADMAP.md`, `docs/plans/verification-lab.md`. Milestone order: M1, then F1 beside M2, then M3 to M7.
The repo is public: no item, test, log or screenshot names a held symbol or an amount. Examples use AAPL and JPM.

## M1 — a truthful site without money

### T-28 · Remove money from the site
- type: story
- status: done
- owner: agent-frontend
- area: frontend
- priority: P0
- points: 5
- milestone: M1
- blocks: T-36, T-38
- security-relevant: personal data (amounts must no longer reach the browser)
- goal: the user sees an information site with no personal amounts anywhere, while the ledger data stays safe in the DB
- acceptance:
  - [ ] Given any page, when it renders, then it shows no amounts held, share counts, cost, P/L, cash, transactions, sector targets or weights by money
  - [ ] Given a full click-through of the site, when requests are recorded, then none goes to `/api/v1/portfolio/*`
  - [ ] Stock prices, percent moves and company financials (revenue, market cap) still show
  - [ ] The home page `/` and the navigation work without the portfolio, and no link leads to a removed page
  - [ ] The ledger tables, endpoints and their backend tests are unchanged
- failure case: an old bookmark to a removed page or section → the home page or a normal 404, never a page with amounts or a crash
- out of scope: deleting ledger data or endpoints → not planned; the new home page → T-44; Hebrew → T-36
- verify by: an E2E test that visits every route and fails on a `/portfolio` request; desktop and 390px screenshots with mock data
- log:
  - 2026-12-26 agent-pm: added to the backlog; work started before this plan on branch feat/T-28-remove-money
  - 2026-12-27 team-lead: merged as #134

### T-29 · Plan the information site
- type: task
- status: done
- owner: agent-pm
- area: docs
- priority: P0
- points: 3
- milestone: M1
- goal: the team and the user share one plan for the information site
- acceptance:
  - [ ] PRD, roadmap, backlog items, verification plan and STATUS record the decisions of 2026-12-26
- failure case: a decision conflicts with an existing document → the conflict is named in STATUS, not overwritten silently
- out of scope: code changes → T-30 onwards
- verify by: review of the PR on branch docs/T-29-information-site-plan
- log:
  - 2026-12-27 team-lead: merged as #133

### T-30 · Explain every call that differs from the score rule
- type: story
- status: done
- owner: agent-backend
- area: agents, frontend
- priority: P0
- points: 5
- milestone: M1
- blocks: T-37, T-38, T-39
- evidence: `backend/app/domain/scoring.py` (±15), `backend/app/agents/recommendation.py` (the model's signal is final, except for the risk cap); seen: score 69 shown as HOLD, +9.75 shown as SELL
- goal: the user never sees a score and an action that disagree without one sentence that says why
- acceptance:
  - [ ] The recommendation API returns the action the score alone gives (above +15 BUY, below -15 SELL, otherwise HOLD, so exactly ±15 is HOLD) and one reason code, computed when read, so stored results get it too
  - [ ] Reason codes, first match wins: `thin_evidence` (fewer than 4 analysts reported); `rule` (final action equals the score's action); `risk_cap` (`risk_override_applied` and the final action is HOLD); `model` (anything else)
  - [ ] Given `risk_cap`, then the page says "The score alone says BUY (+69.0). The call is HOLD because the risk analyst is bearish with high confidence."
  - [ ] Given `model`, then the page says "The score alone says HOLD (+9.8). The model chose SELL; the reason it gave:" followed by its reasoning
  - [ ] Given a final SELL with a score above 0, or a final BUY with a score below 0, then the text also says the call goes against the direction of the score
  - [ ] The sentence shows on the stock page and in the story; the watchlist row carries a marker with the same text for every code except `rule`. Copy is English here, like today's UI; T-37 supplies the Hebrew
- failure case: a stored result without a score or with an unknown action → "No explanation available for this call", and the rest of the card still renders
- out of scope: changing what the model may decide, weights, thresholds or prompts → T-47; Hebrew text → T-37
- verify by: a table test over all four codes, both conflict directions and ±15.0; component tests; a mocked page with score 69 / HOLD and +9.75 / SELL
- log:
  - 2026-12-27 team-lead: branch feat/T-30-explain-call
  - 2026-12-28 team-lead: merged as #145

### T-31 · Don't show a margin of safety when the valuation model doesn't fit
- type: bug
- status: done
- owner: agent-frontend
- area: frontend
- priority: P0
- points: 3
- milestone: M1
- blocks: T-37, T-38
- evidence: `frontend/src/components/features/stocks/agent-panels/variants.tsx` (`Valuation`); `backend/app/agents/valuation.py` (`IMPLAUSIBLE_MARGIN_OF_SAFETY` = 100%, `cash_flow_dcf_fits`)
- goal: the user isn't told a stock is a bargain by a model the system itself doesn't trust
- acceptance (first match wins, in the panel and in the story):
  - [ ] Intrinsic value of 0 or less → "N/A: no intrinsic value could be calculated"; no margin, no scenario bars
  - [ ] Margin above +100% → "The valuation model doesn't fit this company, so it gives no signal"; no margin, intrinsic value or scenario bars; the raw figures sit behind a closed "Show the raw figures" control, without gain/loss colours
  - [ ] `cash_flow_dcf_fits` is false and the margin is +100% or less → the figures show without gain/loss colours, with "Weak fit: a cash-flow model suits lenders and insurers poorly"
  - [ ] Otherwise → as today; exactly +100% counts as otherwise
- failure case: a stored result without `cash_flow_dcf_fits` → treated as fitting, and the margin rules still apply
- out of scope: changing the valuation itself or its thresholds → `FUTURE_IMPROVEMENTS.md` section 3; Hebrew → T-37
- verify by: component tests at 0, +20%, +100%, +101% and +3153%, with the fit flag true, false and absent; screenshots
- log:
  - 2026-12-27 team-lead: merged as #138

### T-32 · Count independent calls; no percent without enough of them
- type: story
- status: done
- owner: agent-backend
- area: backend, frontend
- priority: P0
- points: 5
- milestone: M1
- blocks: T-46
- evidence: `backend/app/domain/outcomes.py` (`track_stats` counts every daily row); `frontend/src/components/features/stocks/track-record-card.tsx`; `.../outcomes/track-record-table.tsx`
- goal: the user sees how much evidence stands behind a hit rate before believing it
- acceptance:
  - [ ] Independent call, per symbol, agent and horizon, by date: the first call, then each next call whose decision date is on or after the exit date of the last counted one
  - [ ] Market period: consecutive blocks of `horizon` trading sessions starting 2026-11-03
  - [ ] A hit rate or an average alpha is returned and shown only with 30 or more independent calls over 8 or more market periods, and is computed on the independent calls only
  - [ ] Below that, the API returns no rate and the page shows "6 right of 9 independent calls (48 daily rows). Too few for a percentage."
  - [ ] The same rule holds for every group: per signal, per confidence bucket, per symbol, per agent
  - [ ] The list of past calls keeps every row and marks the ones that are counted
- failure case: no settled call → "No settled calls yet" with the pending count; never 0%
- out of scope: ranges and comparison with holding → T-46; the numbers inside the recommendation prompt (a prompt change needs an eval) → `FUTURE_IMPROVEMENTS.md`; `scripts.track_report` and `scripts.backtest_weights` → T-47
- verify by: unit tests: 60 identical daily rows at 20 sessions count as 3; 29 and 30 calls; 7 and 8 periods; a signal flip inside an open window is listed and not counted
- log:
  - 2026-12-27 team-lead: merged as #140. Left for T-46: say "none right" instead of "0 right of 0", the calibration table at 390px, a scroll area reachable by keyboard

### T-52 · Security advisories in npm packages block every PR
- type: bug
- status: done
- owner: team-lead
- area: frontend
- priority: P0
- log:
  - 2026-12-27 team-lead: merged as #136 (es-toolkit 1.54.0, semver 7.8.6); also stops Dependabot proposing a Python 3.15 image

### T-53 · Negative book value counts as a cheap valuation
- type: bug
- status: done
- owner: agent-backend
- area: backend
- priority: P1
- points: 2
- evidence: `score_valuation` in `backend/app/domain/fundamentals.py`: a negative price/book passes the "low" test
- goal: a company whose debts exceed its assets isn't scored as a bargain
- acceptance:
  - [ ] Given a price/book of 0 or less, when valuation is scored, then it gives no positive vote and counts as a missing figure
  - [ ] Every other ratio in the same function is checked for the same mistake (negative P/E, EV/EBITDA)
- failure case: all ratios are missing or negative → no valuation vote, never a neutral 0 presented as evidence
- out of scope: changing thresholds or weights → T-47
- verify by: table tests at negative, 0, low and high values; an eval report if any golden scenario moves
- log:
  - 2026-12-28 team-lead: merged as #147

### T-54 · A margin of safety of 0% when the market cap is unknown
- type: bug
- status: done
- owner: agent-backend
- area: backend
- priority: P1
- points: 2
- evidence: `backend/app/domain/valuation.py:226` returns 0.0 without a market cap
- goal: a missing figure isn't shown as "fairly priced"
- acceptance:
  - [ ] Given no market cap, then the margin is null, the page shows N/A and the signal isn't based on it
- failure case: a stored result that already holds 0.0 for this reason → shown as N/A when no market cap was stored
- out of scope: changing the valuation → `FUTURE_IMPROVEMENTS.md` section 3
- verify by: unit tests with and without a market cap; the API contract and the panel accept null
- log:
  - 2026-12-28 team-lead: merged as #147

## F1 — assumptions recorded before the reports (foundation, unblocks M6)

### T-33 · Architecture decisions for the information site
- type: task
- status: done
- owner: agent-architect
- area: architecture
- priority: P1
- points: 3
- milestone: F1
- blocks: T-34, T-43, T-45, T-46, T-47
- goal: developers get one recorded answer to each technical question the plan leaves open
- acceptance (one ADR, each answer with the option that was rejected):
  - [ ] Assumption records: final schema and how "written once, resolved once" is enforced (proposal in `docs/plans/verification-lab.md`)
  - [ ] Where the regular page's saved layout lives, and how a block id that no longer exists is handled
  - [ ] Where the sector and niche mapping lives, how the provider's label is kept beside it, and how reruns of a past date stay reproducible
  - [ ] Whether a free source of quarterly statements fits the 250 daily FMP calls
  - [ ] Where registrations and locked holdout results live
- failure case: a question has no good answer yet → the ADR says so, names the default in use and what would reopen it
- out of scope: code → T-34 onwards; M1 and M2 don't wait for this item
- verify by: the ADR merged under `docs/adr/`; `docs/ARCHITECTURE.md` links to it
- log:
  - 2026-12-27 agent-architect: `docs/adr/0001-information-site-data.md`; also decides where the Hebrew sentences are built, for T-37 and T-38
  - 2026-12-27 team-lead: merged as #137

### T-34 · Record testable assumptions with every new result
- type: story
- status: done
- owner: agent-backend
- area: agents
- priority: P1
- points: 5
- milestone: F1
- blocks: T-46
- design: `docs/adr/0001-information-site-data.md` section 1 (table, trigger, where it is written)
- goal: when a report comes out, the system can be checked against what it assumed before it, not after
- acceptance:
  - [ ] Given a fresh result, when it is stored, then the version 1 claims in `docs/plans/verification-lab.md` are written to the new `claims` table (additive migration) with metric, direction, threshold, baseline value, due event and expected date
  - [ ] Given a result copied by the refresh policy, a second run the same day (also with `--force`), or a claim equal to the latest open one, then no new claim is written
  - [ ] Given a stored claim, when anything tries to change its metric, threshold, direction or date, then it is refused: by a trigger on Postgres, and by a repository that has no such method
  - [ ] Given a run of a past date (`as_of`) or a result with `needs_review`, then no claim is written
  - [ ] EPS and revenue consensus come from the same earnings row, the nearest one without an actual and dated after the run date; a report dated the same day gives no claim. T-50's evidence doesn't hold this figure
  - [ ] Yahoo's stand-in rows carry their source; they have no revenue estimate, so the growth claim is skipped for them
  - [ ] Given a neutral signal or a missing consensus, then the claims that need them aren't written, and the reason is logged
  - [ ] No model call and no prompt change; a full pipeline run makes no extra provider call (the earnings rows are already cached)
- failure case: writing claims fails → the agent's result is already committed and stays `completed`, the failure is logged with symbol and run id and counted. The next fresh run may be up to 90 days away for `earnings`, `growth` and `moat`, so the lead may force one
- out of scope: resolving and showing claims → T-46; claims the model proposes → `FUTURE_IMPROVEMENTS.md`
- verify by: unit tests per claim type; a run through `AgentRunner` twice with the claim count unchanged; Postgres test of the write-once rule (edit, second resolution and delete all refused); a claim writer that raises, with the result still stored
- after merge (team-lead, needs the user): one forced run per symbol, after this item is deployed and before the first January report; without it the agents that reuse results write no claim in time. It can be the same run as T-50's
- log:
  - 2026-12-26 agent-pm: aim to have it running before mid-January, when the reporting season usually opens
  - 2026-12-27 team-lead: PR #141. A repeat now also has to be about the same reporting period (ADR-0001 amended there)
  - 2026-12-28 team-lead: merged as #141; claims are written only once it is deployed

## M2 — the regular stock page in Hebrew, end to end

### T-35 · Design the regular stock page, right to left
- type: task
- status: done
- owner: agent-designer
- area: design
- priority: P1
- points: 3
- milestone: M2
- goal: developers get one agreed layout for the seven questions, in Hebrew, on desktop and on a phone
- acceptance:
  - [ ] Screens at 1280px and 390px for: normal, missing data, valuation doesn't fit, call differs from the rule, no analysis yet, fund, stale data (older than one market day)
  - [ ] Order: header (name, symbol, call, score, date, the "why this call" sentence), then the seven questions in the order of `docs/PRD.md`
  - [ ] A Hebrew typeface that pairs with the Hallmark tokens, with its licence noted; numbers and symbols keep left-to-right order inside Hebrew text
  - [ ] Meaning never rests on colour alone; contrast meets WCAG 2.2 AA
  - [ ] `docs/DESIGN.md` records the decisions; Gate 2 stays open until the user has seen the prototype
- failure case: the user asks for changes at Gate 2 → they are listed here and become follow-ups of T-38
- out of scope: the extended page → T-41; home → T-44
- verify by: the user reviews the prototype; contrast check of the tokens used
- log:
  - 2026-12-27 team-lead: branch docs/T-35-design
  - 2026-12-28 team-lead: merged as #144; Gate 2 stays open until the user has seen the design

### T-36 · Hebrew, right-to-left shell
- type: story
- status: done
- owner: agent-frontend
- area: frontend
- priority: P1
- points: 5
- milestone: M2
- blocks: T-38
- evidence: `frontend/src/app/layout.tsx` (`lang="en"`, fonts with the `latin` subset only)
- goal: the user reads the whole site in Hebrew, in the right direction
- acceptance:
  - [ ] `<html lang="he" dir="rtl">`; navigation, buttons, table heads, empty, loading and error states of every page are in Hebrew
  - [ ] Professional terms show Hebrew first and English beside it, from one glossary file: margin of safety, moat, free cash flow, beta, current ratio, debt/equity, alpha, benchmark, confidence, CAGR
  - [ ] BUY / HOLD / SELL show as קנייה / החזקה / מכירה with the English word beside it
  - [ ] Symbols, prices, percents and dates keep left-to-right order inside Hebrew sentences; a minus sign stays on the left of its number
  - [ ] Price and score charts keep time running left to right
  - [ ] English text from a model or a provider is marked as original English and set left to right
  - [ ] Spacing and alignment follow the reading direction on every page at 1280px and 390px, with no sideways scroll of the page
- failure case: a text with no Hebrew version → the English text shows, never an empty label or a key name
- out of scope: a language switch → not planned; translating the agents' reasoning → T-48; analysis sentences → T-37
- verify by: E2E on every route checks `dir`, no serious or critical axe violation, and no horizontal overflow at 390px; screenshots
- log:
  - 2026-12-27 team-lead: branch feat/T-36-hebrew-shell
  - 2026-12-28 team-lead: merged as #148

### T-37 · Hebrew explanations from code, over the numbers
- type: story
- status: done
- owner: agent-backend
- area: backend
- priority: P1
- points: 5
- milestone: M2
- blocks: T-38, T-39
- goal: the user gets a clear sentence for each finding, always the same for the same numbers, at no cost
- acceptance:
  - [ ] The sentences are built in the backend and served by the API (the frontend holds no business logic, per CLAUDE.md); each carries its question, its agent, the figures used and a tone: good, bad, neutral or no data
  - [ ] Company: name, industry, sector and market cap in one sentence
  - [ ] Business: average gross margin high from 40%, medium from 20%, low below; yearly swing steady up to 2 points, moderate up to 5, unstable above; free cash flow growing, shrinking or not computable; how many of the four fundamental factors are positive
  - [ ] Growth: yearly revenue growth fast from 15%, moderate from 5%, slow from 0%, shrinking below 0; with 4 or more quarters, beats estimates usually from 75%, rarely up to 25%, mixed between; below 4 quarters "too few reports"
  - [ ] Price: margin of safety above +20% = below our estimate, from -20% to +20% = near it, below -20% = above it; growth priced in above the company's own growth is said in words; the cases of T-31 replace these sentences
  - [ ] Risk: debt/equity above 3 heavy, from 1 moderate, below 1 low; current ratio from 1.5 healthy, from 1.0 tight, below 1.0 stressed; beta above 1.3 swings more than the market, from 0.8 like it, below 0.8 less
  - [ ] Now: technical composite from +0.2 up, to -0.2 down, flat between; insider and news signals; price against its 20-day average; institutional direction; next report date
  - [ ] The four reason codes of T-30 and the disclaimer have Hebrew text
  - [ ] No sentence promises a result or tells the user to buy or sell
  - [ ] A figure exactly on a limit takes the higher band, except where the text above says "above" or "up to"
- failure case: a missing figure → "אין נתון" with the reason when `data_gaps` gives one; the sentence never uses 0 in its place
- out of scope: longer or model-written text → T-48; changing any signal, threshold or prompt; these limits are for wording only
- verify by: table tests on every limit from both sides and on every missing field; a test that all sentences start with a Hebrew letter and contain no direction marks; the user reads the output for AAPL and JPM
- log:
  - 2026-12-28 team-lead: merged as #149 after a security review; open: the user reads the output for AAPL and JPM

### T-38 · The regular stock page, organised by seven questions
- type: story
- status: done
- owner: agent-frontend
- area: frontend
- priority: P1
- points: 5
- milestone: M2
- blocks: T-41, T-44
- security-relevant: provider text shown in the page (company description)
- goal: the user opens a stock and understands in five minutes whether it is worth a deeper look
- acceptance:
  - [ ] The header shows the company name, symbol, call, score with its limits, confidence, data date and the "why this call" sentence of T-30
  - [ ] Seven sections in the order of `docs/PRD.md`; each opens with its sentences from T-37, then at most three figures, then which agents fed it
  - [ ] An agent with weight 0 is marked "לא משפיע על הציון"
  - [ ] "What does the company do" shows the stored company description as original English text under the Hebrew sentence (from T-50)
  - [ ] "What could go wrong" also lists every agent with a bearish signal, highest weight first
  - [ ] "What would change our mind" holds T-39 and the latest stored lesson of `outcome_review`, marked as original English
  - [ ] The price chart, a short correctness line by the rule of T-32, and links to the story and the agents' details stay reachable
  - [ ] The call appears within 2 seconds on the local stack, and only the price chart calls a provider while the page loads
- failure case: no analysis yet → an explanation and a "run analysis" button; one agent failed or is missing → its section says so and the other six still render; a fund → only "what is happening now", with why the rest doesn't apply
- out of scope: statement tables, headlines and holders → T-42; choosing blocks → T-43; correctness page → T-46
- verify by: component tests per state; E2E with mocks for AAPL, JPM and a fund at 1280px and 390px; axe; the user tries three stocks
- log:
  - 2026-12-26 agent-pm: can start before T-50 merges; the description shows "אין נתון" until it does. The layout may still change at Gate 2
  - 2026-12-28 team-lead: merged as #151 after QA and a security review; open: the user tries three stocks, and the 2-second timing on real data

### T-39 · "What would change our mind"
- type: story
- status: done
- owner: agent-backend
- area: backend, frontend
- priority: P1
- points: 3
- milestone: M2
- goal: the user knows what to watch, not only what the call is today
- acceptance:
  - [ ] Shows how many points the score is from the nearest limit that changes the rule's action (+15 or -15)
  - [ ] Lists each analyst that alone would change the rule's action by turning neutral, with the action that would follow; computed with the same scoring code, including the risk cap
  - [ ] When none would, says that no single analyst changes the call
  - [ ] Shows the next report date and the days left; when unknown, says so
  - [ ] When the call isn't the rule's (T-30), says first that the model or the risk cap decided, so the distance is for the rule only
- failure case: fewer than 4 analysts reported → only "too little data for a call", without distances
- out of scope: assumptions to be checked at the report → T-46 (recorded by T-34); alerts → `FUTURE_IMPROVEMENTS.md`
- verify by: unit tests: a score of +16 with one analyst at +2; -16; exactly +15; an active risk cap; three analysts; a component test for each message
- log:
  - 2026-12-28 team-lead: merged as #150; every analyst is listed, with no limit

## M3 — the extended page: everything there is, and what is missing

### T-50 · Store the evidence the agents fetch and drop
- type: story
- status: done
- owner: agent-backend
- area: agents
- priority: P1
- points: 5
- milestone: M3 (also feeds M2)
- blocks: T-40, T-42
- security-relevant: outside text (headlines, company description) and names of people (insiders, chief executive) become stored data
- goal: each agent's stored result (`result_json`) keeps the figures its prompt already shows, so the site can show what the call was based on
- acceptance:
  - [ ] Stored as optional typed fields: 5-year financials (income, balance, cash flow, ratios), forward estimates, quarterly surprises, headlines, insider trades, top holders, short ratio, company facts
  - [ ] No migration, no prompt change (prompt snapshots unchanged) and no extra provider calls
  - [ ] Results stored before this change still load and validate, in the backend and in the frontend schemas
  - [ ] A figure the provider didn't give is stored as missing, never as 0
- failure case: a provider returns nothing for one of them → the field stays empty, the result is stored, and `data_gaps` names the input as today
- out of scope: frontend and endpoints → T-40 to T-42; the one forced run that fills the new fields in production → the team-lead batches it after the merge
- verify by: agent tests through `AgentRunner` with full, partial and empty provider data; unchanged prompt snapshots; an old stored result as a fixture
- log:
  - 2026-12-26 agent-backend: in progress on branch feat/T-50-store-evidence
  - 2026-12-26 agent-pm: agents that run only after a report (up to 90 days) fill the new fields on their next real run, or on one forced run
  - 2026-12-27 team-lead: merged as #135

### T-40 · Data inventory with a visible status
- type: story
- status: done
- owner: agent-backend
- area: backend
- priority: P1
- points: 3
- milestone: M3
- blocks: T-41
- goal: the user can tell what information exists, what is hidden and what is missing
- acceptance:
  - [ ] One inventory lists every block with a stable id, Hebrew title, question, agent and figures; a test fails when an agent result has a field that no block names and no exclusion list explains
  - [ ] For a stock, each block has one status: shown (on the regular page), stored and not shown, fetched and not stored, missing
  - [ ] Missing carries a reason: the provider returned nothing, the plan doesn't include it, not relevant for this company, or not run yet since the field was added
  - [ ] Each block has the date of its data, which for a reused result is the date of the original run
  - [ ] Covers what is stored and not shown today: `company_name`, `risk_keywords`, `avg_1d_return`, `earnings_power_value`, `ev_ebitda_value`, `discount_rate`, `growth_source`, `cash_flow_dcf_fits`, institutional `direction`
- failure case: the reason isn't known → "missing, reason unknown"; never shown as present
- out of scope: finding new sources → `docs/plans/agent-data-quality.md`
- verify by: unit tests per status and reason; the coverage test above
- log:
  - 2026-12-28 team-lead: PR #153
  - 2026-12-28 team-lead: merged as #153

### T-41 · The extended stock page
- type: story
- status: done
- owner: agent-frontend
- area: frontend
- priority: P1
- points: 5
- milestone: M3
- blocks: T-42, T-43
- goal: the user reads everything the system knows about a stock in one place
- acceptance:
  - [ ] Reached from the regular page and back; same seven questions in the same order, with every inventory block under its question
  - [ ] Each block shows its status in words, its data date and its agent
  - [ ] A filter by status, and a count per status at the top
  - [ ] Each agent's signal, confidence, weight and original English reasoning are shown, with data gaps and rule violations
  - [ ] Blocks that are stored today and not shown get a figure and a one-line Hebrew explanation
- failure case: the inventory fails to load → an error with a retry, and a link back to the regular page
- out of scope: tables of the new evidence → T-42; moving blocks → T-43
- verify by: component tests per status; E2E with mocks at 1280px and 390px; axe
- log:
  - 2026-12-28 team-lead: branch feat/T-41-extended-page
  - 2026-12-29 team-lead: merged as #154. It replaces the page at `/details`, which now redirects to it

### T-42 · Show the stored evidence on the extended page
- type: story
- status: done
- owner: agent-frontend
- area: frontend
- priority: P1
- points: 5
- milestone: M3
- security-relevant: outside text and links shown in the page, names of insiders
- goal: the user checks a conclusion against the figures behind it
- acceptance:
  - [ ] Five years of revenue, gross profit, net income, free cash flow, debt and equity, and margins, each as a table and a small chart
  - [ ] Forward estimates with the number of analysts; quarterly results against estimates
  - [ ] Headlines, insider trades, top holders, short ratio and company facts, each with its date
  - [ ] Outside text is shown as plain text; a link opens only when it is `http` or `https`
  - [ ] A year or a cell without data shows "אין נתון" and the chart leaves a gap
- failure case: a result stored before T-50 → the block says the data will appear after the agent analyses the stock again, not that the company has none
- out of scope: new sources; comparing companies → T-45
- verify by: component tests with full, partial, empty and old results; a headline with HTML and a `javascript:` link renders as harmless text
- log:
  - 2026-12-27 team-lead: from the security review of T-50, required here: evidence is untrusted text, so render text nodes only; link only http/https, with `rel="noopener noreferrer"` and the host name visible; isolate it with `<bdi>`; show who said it; null means "not stored", never "none"; lists hold only the latest 10
  - 2026-12-30 team-lead: merged, PR #160 (c734647), QA and security approved. The reworded failure case is accepted

### T-43 · "Add to the regular page"
- type: story
- status: in-review
- owner: agent-frontend
- area: frontend, backend
- priority: P1
- points: 5
- milestone: M3
- security-relevant: a new write endpoint
- goal: the user shapes the regular page from what proved useful in the extended one
- acceptance:
  - [ ] Every stored block on the extended page has "הוסף לדף הרגיל", or "הסר" when it is already there
  - [ ] A block added joins its question on the regular page; the user can move it up and down within the question, by keyboard too
  - [ ] The layout holds for all stocks, survives a reload and another browser, and "חזרה לברירת המחדל" restores the default after a confirmation
  - [ ] The header and the seven question titles can't be removed
  - [ ] The server accepts only block ids from the inventory, each once
- failure case: saving fails → the block returns to its former state with a message; a saved block that no longer exists is skipped, and the page still loads
- out of scope: a layout per stock → `FUTURE_IMPROVEMENTS.md`; blocks with status fetched-not-stored or missing can't be added
- verify by: API tests for unknown and duplicate ids and for a missing API key; E2E: add, reload, move by keyboard, reset
- log:
  - 2026-12-28 agent-backend: PR #157, the backend part, is in review; the frontend part comes after T-41

## M4 — a home page that says what changed

### T-44 · M4: a home page that says what changed
- type: epic
- status: todo
- owner: agent-pm
- area: frontend, backend
- priority: P1
- milestone: M4
- goal: in one minute in the morning the user knows which stocks to open. The page shows calls that changed since the previous run with the reason, reports due in the next 14 days, stocks with weak or missing data, and one Hebrew line per watched stock with its call, score and daily percent move. A day without change says so, and a failed, partial or old run is marked at the top. No amounts and no mark of which stocks are held.
- items, in build order: T-55, T-62, T-72, T-73, T-74 → T-56, T-57 → T-58, T-59, T-60 → T-61. Items between two arrows can run in parallel
- log:
  - 2026-12-29 agent-pm: split into T-55 to T-62, 35 points; priority P1, since M4 is next after M3
  - 2026-12-29 agent-architect: the three questions are decided in ADR-0002. T-72, T-73 and T-74 added; 42 points

**What exists today** (read in the code at 3327ff0; nothing was run against real data)

| The page needs | Stored? | In the API? | Missing |
|---|---|---|---|
| Call, score, confidence, reason code | `recommendation` results, one per symbol and market date | `GET /symbols`, the latest for the whole list | One malformed stored row fails the whole list (`FUTURE_IMPROVEMENTS.md`, T-30 QA) |
| The previous call | The same table | Only per symbol: `GET /symbols/{symbol}/results?agent=recommendation&limit=2`. `/portfolio/exposure` compares calls, but for holdings, so it must not be used | A list-wide comparison and its reason |
| A run repeated on the same day | No: the second result replaces the first | No | "Previous" can only mean the previous market date with a result |
| Company name, next report, daily move | `broad_analysis.company_name`, `earnings.next_earnings`, `market_scanner.metrics.change_pct` | Only per symbol, in `/results` | A list-wide read |
| Whether a stock is a fund | `market_scanner.evidence.quote_type`, only in results stored since T-50 | Per symbol: `call.fund` in `/explanations`. `GET /symbols` returns `null` for a fund and for a new stock alike | A state per stock in the list |
| How the last run went | `job_runs` (scheduled jobs only), `agent_runs` (every agent run) | `/health` has the state without a date, outside `/api/v1`. `GET /runs` lists agent runs, at most 1,000, with no summary | A run summary. A manual run that crashes leaves no record of its own (T-73) |
| Weak or missing data | `agents_missing`, `agent_breakdown`, `data_gaps` | Per symbol: `/inventory`. `needs_review` is English text for a developer | A list-wide read with Hebrew reasons |
| Assumptions | `claims` table (T-34) | None: `ClaimRepository` only adds and resolves | A read. Production has no rows until F1 is deployed |

The next report date is read only when the `earnings` agent really runs, so a reused result can keep a moved or unknown date for up to 90 days. T-74 changes that. The page always says when the date was read.

No backend code reads the currency a company reports in, so the valuation of one that doesn't report in dollars compares two currencies (T-72).

**Rules for every item in M4 and M5**
- No amounts held, no share counts, no word or mark that a stock is held, and no request to `/portfolio/*`.
- New analysis sentences are built in the backend as `Sentence` (ADR-0001 section 6) and pass the forbidden-words test of T-37 (`test_explanation_page.py`). Nothing tells the user to buy or sell, or promises a result. A page that shows a call shows the disclaimer once.
- No model call, no prompt change and no provider call while a page loads.
- Provider text is untrusted: plain text, sanitised, in `<bdi>`. Internal error text (`agent_runs.error`, `job_runs.detail`) never reaches a page.
- Right to left, no sideways page scroll at 390px, no serious or critical axe violation, meaning never by colour alone. Screenshots at 1280px and 390px in the PR.
- Tests, fixtures and screenshots use only AAPL, MSFT, JPM and SPY, with invented figures.

**Decided** in [ADR-0002](adr/0002-home-and-sector-reads.md), which also holds the contracts
1. The home page's data is one new read, `GET /api/v1/home`. `GET /symbols` stays as it is until T-56 stops using it, and T-56 removes it (section 1).
2. A manual run gets a row in the existing `job_runs`, also when it crashes; no new table (section 2, T-73).
3. The next report date is refreshed whenever the `earnings` result is reused, from rows the runner already holds; no added call (section 3, T-74).

### T-55 · One read with the state of every watched stock
- type: story
- status: in-review
- owner: agent-backend
- area: backend
- priority: P1
- points: 5
- milestone: M4
- parent: T-44
- blocked by: none
- blocks: T-56, T-57, T-67
- security-relevant: outside text (company name) leaves through a new read
- design: `docs/adr/0002-home-and-sector-reads.md` section 1 (contract, isolation, queries)
- goal: the home page gets everything a row shows in one request, so it is quick and every row follows the same rules
- acceptance:
  - [ ] `GET /api/v1/home` exists with the contract of ADR-0002; a part that a later card adds isn't in it yet
  - [ ] For each watched stock, in the list's order: symbol, company name (null when it equals the symbol), state, call, score, confidence, reason code, data date, trading sessions since then, one Hebrew line, next report (date, days left, the day it was read), daily percent move with its date
  - [ ] State, first match wins: `no_analysis` (no stored result), `fund` (as `/explanations` decides it), `no_call` (results, but no recommendation), `company`
  - [ ] The line, first match wins: `no_analysis` → that it wasn't analysed yet; `fund` and `no_call` → the `call` sentence of `/explanations`; code `thin_evidence` or `risk_cap` → its `call` sentence; code `model` → what the score alone says and that the model chose otherwise, without the closing colon that expects the English reasoning; otherwise → the analyst that adds most to the score and the one that takes most off it, each only from 1.0 point; neither → that no analyst pulls clearly either way
  - [ ] Sessions since the data date come from the NYSE calendar (`domain/market_calendar.py`)
  - [ ] A report date that has passed or is `"Unknown"` is null with a reason; the day it was read is `next_earnings_read_on` when stored (T-74), otherwise the result's data date; a daily move the scan didn't store is null, never 0
  - [ ] The number of database queries is the same for 5 and for 50 stocks. The query, the state rule and the next report are shared code, since T-67 uses them
  - [ ] The pull request states the response time and the Postgres query plan with 50 stocks; an index is added only if the plan needs one
  - [ ] `GET /symbols` is unchanged
  - [ ] The response carries the Hebrew disclaimer; the OpenAPI contract and the frontend types are updated
- failure case: one stock has a malformed stored result → its row says that its data can't be read, and every other row is complete; one part of the response fails → it is null and the rest is returned; an empty list → an empty list, not an error
- out of scope: what changed → T-57; the state of the run → T-59; weak data → T-60
- verify by: API tests with AAPL (company), JPM (call differs from the rule), SPY (fund), a symbol with no result, and one malformed row; a query-count test at 5 and 50 stocks; a table test of the line's rules
- log:
  - 2026-12-30 agent-backend: branch feat/T-55-home-read, not pushed; 25 ms median with 50 stocks and a year of history on a throwaway Postgres, no index added

### T-56 · The list of stocks on the home page
- type: story
- status: todo
- owner: agent-frontend
- area: frontend, backend, infra
- priority: P1
- points: 5
- milestone: M4
- parent: T-44
- blocked by: T-55
- blocks: T-58, T-59, T-60, T-71
- security-relevant: provider text shown in the page (company name); an edit of the CI workflow (`.github/workflows/ci.yml`); an authentication test moves to another route
- design: `docs/DESIGN.md` 3.2 and `StockRow` in section 8
- goal: the user sees every watched stock in one line and opens the one that needs attention
- acceptance:
  - [ ] Each row shows name and symbol, the Hebrew line, call, score, next report and daily move, in that order; the name's link covers the row and is its only link; at 390px the row stacks in the same order
  - [ ] The call follows DESIGN decision 5: a word, an arrow and the English action, without gain or loss colour
  - [ ] Order "דורש תשומת לב": first a daily move of 5.0% or more in either direction; then a call that differs from the score rule; then the rest; inside each group the user's own order. The rule is written in a disclosure. T-58 adds changed calls as the first group. A stock without a usable valuation isn't raised, since that rarely changes from day to day; T-60 lists it. `docs/DESIGN.md` 3.2 is updated in the same PR
  - [ ] A fund says that it has no call and why; a new stock says "עוד לא נותחה" with a button that runs it alone
  - [ ] Adding, removing and reordering stay possible, by keyboard too, behind one button, "עריכת הרשימה"; while editing, the list is in the user's own order
  - [ ] The page makes one data request for the list, `GET /home`. Today's score line costs one more request per stock and is dropped (DESIGN 3.2)
  - [ ] `GET /symbols` has no user left and is removed with its schema, its generated types and its row in `docs/ARCHITECTURE.md` section 8. What still calls it moves to `GET /home` in the same PR:
    - the smoke test in `.github/workflows/ci.yml` (line 166 at 003b96d), which looks for `"AAPL"` through the proxy. No other line of the workflow changes
    - `frontend/e2e/dashboard.spec.ts`, including the check that the proxy refuses a visitor who isn't signed in, and the mocks in `routes.ts`, `call-explanation.spec.ts`, `hebrew-shell.spec.ts` and `watchlist-phone.spec.ts`
    - `backend/tests/integration/test_auth.py` and `test_api.py`: the authentication checks move, and none is dropped
  - [ ] The rows appear within 2 seconds with 50 stocks on the local stack
- failure case: the read fails → "הטעינה נכשלה" with a retry, and a refetch that fails keeps the rows on screen; an empty list → how to add the first stock
- out of scope: changes, the change in call on a row, and reports → T-58; order by sector → T-71; a 60-day price line → `FUTURE_IMPROVEMENTS.md`
- verify by: component tests per state and for the order; E2E with mocks at 1280px and 390px: open a stock, add, reorder by keyboard, remove; a test that counts requests; axe

### T-57 · What changed since the previous run, and why
- type: story
- status: todo
- owner: agent-backend
- area: backend
- priority: P1
- points: 5
- milestone: M4
- parent: T-44
- blocked by: T-55
- blocks: T-58
- security-relevant: no
- design: `docs/adr/0002-home-and-sector-reads.md` section 1 (`change`, `changes`)
- goal: the user reads what moved and what moved it, instead of comparing two days himself
- acceptance:
  - [ ] For each stock the latest recommendation is compared with the one of the previous market date that has one, and both dates are returned
  - [ ] A stock counts as changed when its call differs, or its score moved by 5.0 points or more, or its confidence by 10 points or more, measured on the figures as shown (one decimal, whole percent). Below that it is "no change". The limits sit beside the other wording limits and change no call
  - [ ] Only a stock whose latest recommendation is at most one trading session old can be changed; an older one is "not updated"
  - [ ] The reason is built from the two stored breakdowns, as sentences in this order: analysts with a weight that reported in only one of the two runs; up to three analysts whose part of the score moved by 1.0 point or more, largest first, with their signal before and after; who decided, when the new reason code isn't `rule` or isn't the previous one
  - [ ] The two results of every stock are read in one query
  - [ ] None of these holds → "הסוכנים כמעט לא השתנו", and for a changed call also that the model chose differently this time
  - [ ] The response also counts: calls changed, other changes, unchanged, not updated, first analysis, no comparison possible, and funds (they have no call). A stock without a call and one whose data can't be read count as no comparison possible. The counts add up to the list
- failure case: one of the two results has no score, no known call or a breakdown that doesn't add up to its score → the change shows without a reason and says that the detail is missing; a first analysis → "ניתוח ראשון", never "changed"
- out of scope: a comparison inside one day (the first result isn't kept) → not planned; assumptions → T-61; an alert → `FUTURE_IMPROVEMENTS.md`; changing weights or limits → T-47
- verify by: table tests: a changed call; 4.9 and 5.0 points; 9 and 10 points of confidence; an analyst missing in one run; a call that changed by the model alone; a gap of several days; a holiday between the runs; two runs on one day; a fund

### T-58 · The home page opens with what changed and what is due
- type: story
- status: todo
- owner: agent-frontend
- area: frontend
- priority: P1
- points: 5
- milestone: M4
- parent: T-44
- blocked by: T-56, T-57
- blocks: T-61
- security-relevant: provider text shown in the page (company name)
- goal: in one minute the user knows whether anything needs him today
- acceptance:
  - [ ] The title says how many calls changed since the previous run. With none: "מאז הריצה הקודמת אף קריאה לא השתנתה", and nothing on the page suggests that something is missing
  - [ ] "מה השתנה": changed calls first, then changes of score or confidence. Each shows before and after, both dates and the reason sentences, and links to the stock
  - [ ] "דוחות ב-14 הימים הקרובים": calendar days from today through day 14, nearest first, with the date, the days left and the day the date was read
  - [ ] Stocks whose report date is unknown or has passed are named in one line under that list; funds are left out
  - [ ] Each row of the list also shows the change in call (DESIGN 3.2, item 4), between the score and the next report: the call before and after in words when it changed, "ללא שינוי" when it didn't, and nothing for a fund, a first analysis or a stock that can't be compared or wasn't updated. At 390px it stacks in the same place
  - [ ] Changed calls become the first group of the order "דורש תשומת לב"
  - [ ] No "stronger" or "weaker" verdict and no gain or loss colour on a changed call
- failure case: the newest results are more than one trading session old → the title gives their date and doesn't claim that today is without change; only first analyses → "עוד אין ריצה קודמת להשוות אליה"
- out of scope: assumptions → T-61; sector summary → T-71 and M5
- verify by: component tests: a changed call, in its section and in its row, an unchanged row and a row that can't be compared, only a score move, no change, first run, old results, a report today, on day 14 and on day 15, an unknown date; E2E with mocks at both widths; axe

### T-59 · Say when the last run failed, was partial or is old
- type: story
- status: todo
- owner: agent-backend
- area: backend, frontend
- priority: P1
- points: 5
- milestone: M4
- parent: T-44
- blocked by: T-56, T-62, T-73
- security-relevant: internal error text must not reach the page
- design: `docs/adr/0002-home-and-sector-reads.md` sections 1 (`run`) and 2
- goal: the user never takes yesterday's picture for today's
- acceptance:
  - [ ] One state for the whole list, first match wins:
    1. `never`: no watched stock has a result
    2. `failed`: every agent run on the newest run date failed; or one of these happened, and no agent run ended as completed or reused since that run started or was due: the scheduler is on and the latest due daily run failed or never started; the latest manual run failed or was interrupted (its row says `running` for over 4 hours)
    3. `old`: the newest result across all watched stocks is more than one trading session old
    4. `partial`: on the newest run date the last run of at least one agent on one watched stock failed. A failure that a retry repaired doesn't count. Or the latest recorded run, daily or manual, ended as failed or interrupted after some of its agents finished
    5. `ok`: anything else
  - [ ] Any state but `ok` shows a `Notice` as the first thing on the page: what happened, the date of the data shown, and for `partial` how many stocks are affected, when that is known
  - [ ] `ok` shows nothing at the top
  - [ ] `old` and `failed` offer the "הרצת ניתוח" button; a run already in progress (409) says so
- failure case: the state can't be read → the page says that the state of the last run is unknown, and the list still shows; the scheduler is off → only results and agent runs decide, and nothing says that a run was missed
- out of scope: which agent failed on which stock → T-60; showing a run in progress → `FUTURE_IMPROVEMENTS.md`; alerts → `FUTURE_IMPROVEMENTS.md`
- verify by: backend tests per state and for the order between them: a daily failure followed by a good manual run, a manual run that crashed before and after its first agent, a run that is still going, a repaired retry, a holiday, a weekend, a scheduler that is off; a test that no internal error text is in the response; component tests per state

### T-60 · Name the stocks with weak or missing data
- type: story
- status: todo
- owner: agent-backend
- area: backend, frontend
- priority: P1
- points: 3
- milestone: M4
- parent: T-44
- blocked by: T-56, T-72
- security-relevant: no
- design: `docs/adr/0002-home-and-sector-reads.md` section 1 (`weak`)
- goal: the user knows which calls to trust less, and why
- acceptance:
  - [ ] A stock is listed for each of these that holds, with a Hebrew reason, in this order: never analysed; no company call although it isn't a fund; an agent's last run on the stock's newest run date failed (agents named); fewer than 4 analysts reported; analysts without a result or with nothing to judge hold 20% or more of the weight (named; the limit the recommendation already uses); the model was unavailable for an analyst with a weight (named); no usable valuation (no value could be calculated, no market cap, a margin above +100%, or reports in another currency than the market cap, T-72); its data is more than one trading session old while other stocks are newer
  - [ ] Each entry links to the stock's extended page, where every block has its status (T-40, T-41)
  - [ ] A gap that is so by design is no reason on its own: a source outside the data plan, a company agent on a fund, or a weak valuation fit of a lender such as JPM
  - [ ] The section comes after the list; without any stock it says that no stock has weak data
- failure case: the check fails for one stock → that stock is listed as "לא ניתן לבדוק את הנתונים", and the others are unaffected
- out of scope: a count of missing blocks per stock (the inventory reads one stock at a time) → not planned; new sources → `docs/plans/agent-data-quality.md`
- verify by: a table test per reason and per exclusion, with 19% and 20% of the weight; component tests with none, one and several reasons

### T-61 · Show the assumptions the last run recorded
- type: story
- status: todo
- owner: agent-backend
- area: backend, frontend
- priority: P2
- points: 5
- milestone: M4
- parent: T-44
- blocked by: T-58
- security-relevant: no
- design: `docs/adr/0002-home-and-sector-reads.md` section 1 (`new_claims`, `claims_due`); `docs/adr/0001-information-site-data.md` section 1
- goal: the user sees what the system expects from the next report before it comes out
- acceptance:
  - [ ] "הנחות חדשות" lists the claims recorded on a stock's newest run date, when that is at most one trading session ago: one Hebrew sentence per claim with the metric, the threshold, the direction and which report decides it. All six claim types and the three directions of T-34 have a sentence
  - [ ] When an earlier open claim of the same stock, agent and type had another threshold or direction, the sentence also gives the earlier one
  - [ ] In the list of reports due, a stock shows how many of its open claims its next quarterly report decides
  - [ ] The wording is "המערכת מניחה", never that it will happen, and a claim isn't called right or wrong here
  - [ ] Claims are only read: nothing on this path writes or resolves one
  - [ ] No new claim on a day → the section is left out
- failure case: the claims can't be read → a line says so and the rest of the page is complete; a claim past its date and still open → "עוד לא נבדקה"
- out of scope: checking a claim and showing how it ended → T-46
- verify by: a test per claim type and direction; first claim, changed claim, same claim not repeated; a component test; the write-once tests of T-34 unchanged
- log:
  - 2026-12-29 agent-pm: production has no claims until F1 is deployed and the agents have really run

### T-62 · Count trading days the same way on every page
- type: bug
- status: todo
- owner: agent-backend
- area: backend, frontend
- priority: P1
- points: 2
- milestone: M4
- parent: T-44
- blocked by: none
- blocks: T-59
- security-relevant: no
- evidence: `isStale` and `marketDaysBetween` in `frontend/src/lib/charts.ts` skip weekends only; the backend knows the exchange's holidays (`domain/market_calendar.py`)
- goal: the stock page and the home page never disagree on whether data is old
- acceptance:
  - [ ] `/explanations` returns the trading sessions since its run date, from the NYSE calendar; more than one is old, as today
  - [ ] Given data of 2026-12-24 opened on Monday 2026-12-28, then no page calls it old (one session: the 25th is a holiday); on 2026-12-29 before that day's run every page does (two sessions)
  - [ ] Every use of the weekday count is replaced, and the frontend's own count is removed
- failure case: the field is missing in the response → no old-data notice and no crash; a date in the future counts as 0
- out of scope: one-off closures and early closes → `FUTURE_IMPROVEMENTS.md`
- verify by: unit tests over a weekend, Christmas and New Year's Day; component tests at 1 and 2 sessions

### T-72 · Don't value a company whose reports are in another currency
- type: bug
- status: todo
- owner: agent-backend
- area: backend, agents
- priority: P1
- points: 3
- milestone: M4
- parent: T-44
- blocked by: none
- blocks: T-60, T-75
- security-relevant: no
- design: `docs/adr/0002-home-and-sector-reads.md` section 7
- evidence: `summarize` in `backend/app/domain/valuation.py` compares a value built from statements with the market cap, and no backend code reads `financialCurrency` or `reportedCurrency`. Checked on 2026-12-29: for a company listed in dollars that reports in euros the margin came out -20.6% and bearish, about -7% and neutral after a rough conversion, and nothing flags it
- goal: a company that reports in another currency never gets a valuation that looks normal and is wrong
- acceptance:
  - [ ] The check compares the currency of the statements (`financialCurrency` of `info`, and `reportedCurrency` of each FMP row that was used) with the currency of the market cap (`currency` of `info`, else of FMP's profile)
  - [ ] Given that they differ, then no value computed from statements is stored, in the shape an empty valuation has today: `dcf` bear, base and bull 0.0, `avg_intrinsic_value` 0.0, and `ev_ebitda_value`, `earnings_power_value`, `margin_of_safety` and `implied_growth` null. The signal and the rule's signal are neutral at 0%, the reasoning names both currencies, no model is called and no claim is written
  - [ ] What stays: `market_cap`, in its own currency; the growth and discount rates, which have no currency; and `evidence.cash_flow` with its source, which is in the one currency that `statement_currency` names
  - [ ] Given statement sources that name two different currencies, then `cash_flow` and `statement_currency` are null too
  - [ ] "האם היא יקרה?" then says with `price.model_unfit` that the company's reports are in another currency than its market cap. No figure and no wording of a bargain
  - [ ] The `fundamentals` agent treats P/B and P/S of such a company as missing, in its vote, its prompt and its stored result
  - [ ] Given a currency that isn't known on one side, then the valuation runs as today, the evidence holds null for that side, and a warning in the log says which side is missing
  - [ ] Given statements from the Yahoo fallback, whose rows carry no currency, then `financialCurrency` of `info` stands for them; when `info` has none either (it came back with a quote only), the statement currency isn't known and the line above holds. A foreign filer can still get a wrong valuation there: a known gap, visible in the log and in the null evidence
  - [ ] Given AAPL, MSFT and JPM, which report in dollars, then every figure, signal and prompt is unchanged: the calibration tests and the prompt snapshots pass without an update
  - [ ] `ValuationEvidence` holds `statement_currency` and `market_currency`, both optional, and the inventory accounts for them
  - [ ] FMP's fill of missing fundamentals (`to_info_fields`) carries both currencies
  - [ ] The extended page needs no change: with T-42 (#160) its statement and valuation figures carry no sign and the card says "במטבע הדוחות של החברה", which stays true, and an empty value shows as "אין נתון". The line in `docs/DESIGN.md` 3.1 that the backend stores no reporting currency is updated
  - [ ] No added request to a provider
- failure case: a currency that isn't text, or is empty → not known; pence and pounds (`GBp`, `GBP`) → different
- out of scope: converting → `FUTURE_IMPROVEMENTS.md`, needs the owner's approval of a source of rates; naming the currency on the extended page → `FUTURE_IMPROVEMENTS.md`; correcting stored results → the next run replaces them
- rollout: `fundamentals` results are reused for up to 7 days (`backend/app/agents/refresh.py`), so P/B and P/S computed from two currencies can be copied forward after the deployment. After deploying, run `fundamentals` once, forced, for each affected stock (those whose new valuation has `evidence.currencies_differ`): `python -m scripts.run_pipeline <SYMBOL> --agents fundamentals --force`. The refresh policy doesn't change
- verify by: table tests of the check: same, different, each side missing, each source, two statement sources that disagree; an agent test with an invented EUR filer that asserts every field of the stored result and its evidence, those that are empty and those that stay, and that no model was called; the same filer with statements from the Yahoo fallback, with and without `financialCurrency`, asserting the warning; tests of the fundamentals result and of the sentence
- log:
  - 2026-12-29 agent-architect: created. Whether a watched stock is such a company isn't known, since production wasn't read. No eval report: no prompt changes and dollar filers keep their figures
  - 2026-12-30 agent-architect: after QA of #161: every value computed from statements is emptied, not only the average and the margin; the Yahoo fallback without a currency is spelled out

### T-73 · Record manual pipeline runs, also the ones that crash
- type: tech
- status: in-review
- owner: agent-backend
- area: backend
- priority: P1
- points: 2
- milestone: M4
- parent: T-44
- blocked by: none
- blocks: T-59
- security-relevant: no
- design: `docs/adr/0002-home-and-sector-reads.md` section 2
- evidence: `PipelineLauncher._finished` only logs a crash, and `scripts/run_pipeline.py` and `scripts/verify.py` record nothing; only the scheduler uses `JobRecorder`
- goal: the system can tell a run that crashed from one that never started
- acceptance:
  - [ ] Given a run started with `POST /pipeline/runs`, `scripts.run_pipeline` or `scripts.verify`, then `job_runs` has a row with `job_id` `manual_pipeline`, its start and end, and `completed`, `partial` or `failed`
  - [ ] Given a run that raises before its first agent, then its row is `failed`
  - [ ] Given a run cancelled because the API shuts down, or stopped with Ctrl-C, then its row is `failed` and the cancellation still takes effect; the row is written before the database connections close
  - [ ] One function says whether a row is still going, ended, or was interrupted (`running` for more than 4 hours), for T-59
  - [ ] A run refused with 409 or 422, and a run of a past date (`--date`), add no row
  - [ ] `/health` returns what it returned before, for scheduled jobs too
  - [ ] No migration
- failure case: the row can't be written → a warning in the log, and the run goes on
- out of scope: showing it → T-59; showing a run in progress, and the pipeline lock for the command line → `FUTURE_IMPROVEMENTS.md`
- verify by: tests of the launcher and the scripts: completed, partial, crashed, cancelled, refused, past date, and a database that fails on the first write; the scheduler and `/health` tests unchanged
- log:
  - 2026-12-30 agent-backend: built on `feat/T-73-manual-runs`, ready for review; no migration

### T-74 · Keep the next report date fresh
- type: story
- status: in-review
- owner: agent-backend
- area: backend, agents
- priority: P1
- points: 2
- milestone: M4
- parent: T-44
- blocked by: none
- security-relevant: no
- design: `docs/adr/0002-home-and-sector-reads.md` section 3
- evidence: `AgentRunner._reuse` copies the `earnings` result for up to 90 days with its old `next_earnings`, right after `_new_report_since` read the rows that hold the new date
- goal: a report that was moved or announced shows with its right date on the next run
- acceptance:
  - [ ] Given a reused `earnings` result and rows with an upcoming report, then the copy holds that date, and the run date as `next_earnings_read_on`
  - [ ] Only these two fields differ from today's copy: signal, confidence, reasoning and `reused_from` are the same, no model is called and no claim is written
  - [ ] Given rows without an upcoming report, or a read that fails, then the date and its read day stay as they were
  - [ ] `now.next_report` and `change_mind.report` carry the read day as their date, or the result's data date when there is none
  - [ ] No other agent's reuse changes, and a run of a past date doesn't reach this step
  - [ ] No added FMP request in a normal run, proved by a test that counts requests
  - [ ] The inventory accounts for the new field
- failure case: a row with a malformed date → the row is skipped; the step raises → the result is reused as before, with a warning in the log
- out of scope: a calendar of all reports → not planned; refreshing between runs → not planned
- verify by: runner tests: a moved date, a date that became known, no upcoming row, a failed read, a past-date run; sentence tests with and without a read day
- log:
  - 2026-12-30 agent-backend: branch feat/T-74-report-date, PR #166

### T-76 · A scheduled job starts late by as long as the computer slept
- type: bug
- status: in-review
- owner: agent-backend
- area: backend, scheduler
- priority: P1
- points: 1
- milestone: M4
- parent: T-44
- blocked by: none
- security-relevant: no
- evidence: measured on the live worker on 2026-12-30. It started at 13:38:50 UTC and registered `daily_pipeline` for 16:30 ET (21:30 UTC); at 21:52 UTC the job had not started and nothing was logged. By the wall clock the worker was 8.228 hours old, by `CLOCK_MONOTONIC` 7.758 hours: a lag of 28.2 minutes (`CLOCK_BOOTTIME` did not show the gap either). Docker Desktop's VM pauses while the Mac sleeps, and `AsyncIOScheduler` waits for the next run with one `loop.call_later`, which counts monotonic time
- goal: a due job starts within about a minute of the wall clock reaching its time, or of the host waking
- acceptance:
  - [ ] Given the wall clock passes a job's time while the loop's clock stands still, then the job runs within a minute of loop time, once
  - [ ] The same holds for a retry added while the scheduler runs, in the worker and in the API with `RUN_SCHEDULER=true`
  - [ ] Coalescing, `max_instances=1`, the 16 hour grace and `/health` don't change; no log line per check at the default level
  - [ ] A check that raises doesn't stop later checks; shutdown leaves no timer or task, and nothing runs with `SCHEDULER_ENABLED=false`
- failure case: the check raises → APScheduler logs it and checks again
- out of scope: other waits on the monotonic clock (provider cache, cooldowns, the backup loop) → `FUTURE_IMPROVEMENTS.md`
- verify by: tests that move the wall clock and the loop's clock separately, without real waiting
- log:
  - 2026-12-30 agent-backend: built on `fix/T-76-scheduler-after-sleep`, ready for review; no migration

## M5 — sectors, niches and comparison

### T-45 · M5: sectors, niches and comparison
- type: epic
- status: todo
- owner: agent-pm
- area: frontend, backend
- priority: P2
- milestone: M5
- security-relevant: a new write endpoint
- goal: the user judges a stock against its like, in a classification he controls. A sector list (the 11 standard sectors, plus funds and unclassified) with a free niche below each. The provider's label stays visible beside the user's correction, and the correction survives new runs. A sector page shows its companies by niche, the spread of calls as counts, medians of key figures from three companies up, upcoming reports, and who is highest on the questions that have a comparable figure. Comparison puts 2 to 4 companies side by side with the same figures and explanations. The provider's sector also feeds the valuation (`_SECTOR_EV_EBITDA`, `cash_flow_dcf_fits`); the correction changes display only, since feeding it to the valuation needs an eval report.
- items, in build order: T-63, T-67, T-75 → T-64, T-66, T-68 → T-65, T-69 → T-70, T-71. Items between two arrows can run in parallel
- log:
  - 2026-12-29 agent-pm: split into T-63 to T-71, 36 points. "Who is strongest on each of the seven questions" became "who is highest or lowest on four figures" (T-68): three of the questions have no figure on which more is better
  - 2026-12-29 agent-architect: the three questions are decided in ADR-0002. T-75 added, T-67 is smaller because it builds on T-55; 35 points

The rules under T-44 hold here too.

**What exists today** (read in the code at 3327ff0)

| Subject | State |
|---|---|
| Sector and industry of a stock | In the stored `broad_analysis` result (`sector`, `industry`): FMP's profile first, Yahoo second, `"Unknown"` when both are silent. Renewed on a new report or after 30 days. No column, no table |
| A second label | `market_scanner.evidence.sector`, Yahoo's own, stored since T-50 |
| What the valuation reads | `info["sector"]` and `info["industry"]` at run time, usually Yahoo's. So the label on the page can differ from the one that chose the multiple. The valuation stores `cash_flow_dcf_fits`, but not the label or the multiple (T-75) |
| Funds | No sector is stored: `broad_analysis` doesn't run for them. The kind is in `market_scanner.evidence.quote_type` |
| The user's correction | Doesn't exist. **It is stored in the new table `symbol_classifications`, decided in [ADR-0001 section 3](adr/0001-information-site-data.md#3-sectors-and-niches)**, with its three endpoints and the display-only rule |
| The watchlist | Symbol, position and date only (`models/watchlist.py`). It doesn't hold a sector and doesn't get one |
| Comparing stocks | Nothing: `/explanations` reads one stock at a time |
| `sector_targets` | Belongs to the hidden portfolio pages. Not used here |

**Decided** in [ADR-0002](adr/0002-home-and-sector-reads.md), which also holds the contracts
1. The cells of T-67 come from `GET /api/v1/comparison?symbols=...`, for up to 50 watched stocks. The summary of T-68 is `GET /api/v1/sectors/{sector}` (section 4).
2. A correction stays when its stock leaves the watchlist, isn't served meanwhile, and applies again when the stock returns (section 5).
3. The valuation stores the sector label, the industry and the multiple it used, as evidence that changes no figure (section 6, T-75).

### T-63 · A sector for every stock, with a correction the user owns
- type: story
- status: todo
- owner: agent-backend
- area: backend
- priority: P2
- points: 5
- milestone: M5
- parent: T-45
- blocked by: none (migration `0013` is on main, #157)
- blocks: T-64, T-66, T-68, T-71
- security-relevant: a new write endpoint, and free text that is stored and shown
- design: `docs/adr/0001-information-site-data.md` section 3 (table, endpoints, privacy); `docs/adr/0002-home-and-sector-reads.md` section 5 (migration, leaving the list)
- goal: every stock has one place in the site's order, and a wrong label can be put right for good
- acceptance:
  - [ ] The table and the endpoints of ADR-0001 section 3 exist, with an additive migration that also downgrades: `0014`, after `0013`
  - [ ] The effective sector, first match wins: `fund` when the stock is stored as a fund; the user's sector; the provider's, when it is one of the 11 names below without regard to case; `unclassified`
  - [ ] The provider's sector and industry are always returned as they came, beside the correction and a flag that says whether there is one. A name outside the 11 is `unclassified` and stays visible
  - [ ] Given a correction, when the agents run again, also with `--force`, then the correction holds and the provider's label is the new one
  - [ ] Given a correction, then `cash_flow_dcf_fits`, the multiple and every agent's result are unchanged, and a test fails if an agent, a provider or `domain/valuation.py` reads the table
  - [ ] A correction can hold a sector, a niche or both. A fund takes a niche only. Removing it returns to the provider's label
  - [ ] Given a corrected stock that leaves the watchlist, then its row stays, `GET /classifications` leaves it out, and the correction applies again once the stock is back
  - [ ] No symbol, sector or niche of the user is in a migration, a seed, a log line or the repo
- the 11 sectors (key, name from the provider, Hebrew):

| Key | Provider | Hebrew |
|---|---|---|
| `technology` | Technology | טכנולוגיה |
| `healthcare` | Healthcare | בריאות |
| `financial_services` | Financial Services | שירותים פיננסיים |
| `consumer_cyclical` | Consumer Cyclical | צריכה מחזורית |
| `consumer_defensive` | Consumer Defensive | צריכה בסיסית |
| `communication_services` | Communication Services | תקשורת |
| `industrials` | Industrials | תעשייה |
| `energy` | Energy | אנרגיה |
| `utilities` | Utilities | חשמל, גז ומים |
| `real_estate` | Real Estate | נדל"ן |
| `basic_materials` | Basic Materials | חומרי גלם |
| `fund` (derived) | | קרנות |
| `unclassified` (derived) | | ללא סיווג |

- failure case: an unknown sector, a sector for a fund, an empty correction, or a niche over 40 characters, with a line break or a control character → 422 and nothing changes; a stock that isn't watched → 404; removing a correction that doesn't exist → 204
- out of scope: feeding the correction to the valuation → `FUTURE_IMPROVEMENTS.md` (needs an eval report); several niches for one stock → not planned
- verify by: API tests for every rule and refusal and for a missing API key; a table test of the 11 names, `"Unknown"` and an unfamiliar name; a pipeline run with a correction in place; the Postgres migration test up and down

### T-64 · The list of sectors
- type: story
- status: todo
- owner: agent-frontend
- area: frontend
- priority: P2
- points: 3
- milestone: M5
- parent: T-45
- blocked by: T-63
- blocks: T-65, T-69
- security-relevant: provider text and the user's free text shown in the page
- goal: the user sees how his list is spread over sectors and niches
- acceptance:
  - [ ] `/sectors` is in the top bar as "סקטורים" and lists each sector that has a watched stock: Hebrew name, number of stocks, and its niches with their stocks. Order: most stocks first, then by Hebrew name; funds and unclassified come last
  - [ ] A stock's niche is the user's when he gave one; otherwise the provider's industry, marked "לפי ספק הנתונים"; with neither, "בלי נישה". Two niches are the same when they differ only in case or in spaces
  - [ ] Sectors without a stock are named in one line below the list
  - [ ] A corrected stock carries a mark, in words, with the provider's label beside it
  - [ ] Counts are of stocks, never a percent, and never a weight by money
- failure case: the read fails → an error with a retry; an empty watchlist → an explanation and a link to the home page; a stock not analysed yet is under "ללא סיווג" with "עוד לא נותחה"
- out of scope: correcting → T-65; the sector's own page → T-69 (until then the sector's name isn't a link)
- verify by: component tests with one sector, several, funds, unclassified, a corrected stock and an empty list; E2E at 1280px and 390px; axe

### T-65 · Correct a sector and name a niche
- type: story
- status: todo
- owner: agent-frontend
- area: frontend
- priority: P2
- points: 5
- milestone: M5
- parent: T-45
- blocked by: T-64
- security-relevant: uses the new write endpoint; free text shown in the page
- goal: the user puts a wrong label right in a few seconds, and always sees what the source said
- acceptance:
  - [ ] "תיקון סיווג" on each stock of the list opens a dialog with a sector select (the 11, or "לפי ספק הנתונים") and a niche text field of up to 40 characters that suggests the niches already in use
  - [ ] The dialog shows the provider's sector and industry, and says that the correction changes the order on the site only, not the valuation or the call
  - [ ] After saving, the stock moves at once and a live region says where to; it is the same after a reload, in another browser and after a new run
  - [ ] A table of corrections under the list shows company, what the provider says, what we use, and "חזרה לסיווג המקורי"
  - [ ] For a fund only the niche can be set
  - [ ] All of it works by keyboard; focus returns to the button that opened the dialog, or to the stock's new place if it moved
- failure case: saving fails → the dialog stays open with what was typed and a message, and the list doesn't change; a niche with markup shows as plain text
- out of scope: renaming a niche for many stocks at once → not planned; correcting from the stock page → not planned (it links here, T-66)
- verify by: component tests for save, refuse, remove and fund; E2E: correct, reload, remove, by keyboard; a niche `<b>x</b>` as text; axe with the dialog open

### T-66 · The stock page names the same sector as the sector pages
- type: story
- status: todo
- owner: agent-backend
- area: backend, frontend
- priority: P2
- points: 3
- milestone: M5
- parent: T-45
- blocked by: T-63
- security-relevant: provider text and the user's free text shown in the page
- design: `docs/adr/0002-home-and-sector-reads.md` section 4
- evidence: `_profile` in `backend/app/domain/explanations/questions.py` prints the provider's English sector
- goal: what the site says about a stock doesn't depend on the page the user is on
- acceptance:
  - [ ] "מה החברה עושה?" gives the effective sector by its Hebrew name, and the user's niche when there is one
  - [ ] Given a correction, then the sentence also gives the provider's label and says that the user corrected it
  - [ ] Given a provider's name outside the 11, then the sentence shows it as the provider wrote it and says that it isn't classified
  - [ ] The endpoint passes the classification to the sentences; the code in `domain/explanations/` reads no table. Every read that builds these sentences passes it, so the cell of T-67 stays equal to the stock page, with one query for all stocks
  - [ ] The extended page's profile block still shows the provider's label unchanged
  - [ ] No prompt, stored result or inventory status changes
- failure case: the correction can't be read → the provider's label shows and the page still loads
- out of scope: a Hebrew name for the industry → not planned
- verify by: table tests: no correction, a corrected sector, only a niche, an unfamiliar name, `"Unknown"`; the regular and the extended page's contract tests

### T-67 · The same questions for a group of stocks
- type: story
- status: todo
- owner: agent-backend
- area: backend
- priority: P2
- points: 3
- milestone: M5
- parent: T-45
- blocked by: T-55 (its list-wide query, state rule and next report)
- blocks: T-68, T-70
- security-relevant: a new read that takes a list of symbols, and outside text (company names)
- design: `docs/adr/0002-home-and-sector-reads.md` section 4 (contract)
- goal: stocks can be put side by side on the same sentences and figures as their own pages
- acceptance:
  - [ ] `GET /api/v1/comparison?symbols=...` returns, for a list of watched stocks in the order asked, per stock: name, state (the rule of T-55), call, score, data date, next report, and one cell per question
  - [ ] A cell is the question's lead sentence with its tone, its main figure and its data date. The lead sentences: `company.profile` (market cap), `business.gross_margin`, `growth.latest_revenue`, `price.margin` or `price.model_unfit`, `risk.debt`, `now.price_vs_average`, `change_mind.distance`
  - [ ] Given the same stock, then a cell's sentence and figure equal those of `/explanations`; the same code builds both
  - [ ] No stand-in: when the lead figure is missing, the cell is "אין נתון" with the reason, never another figure under the same label
  - [ ] A fund has a cell only for "מה קורה עכשיו?"; the others say that the question doesn't apply
  - [ ] The number of database queries is the same for 2 and for 50 stocks
- failure case: a symbol that isn't watched or isn't valid → named in the response, and the others are returned; an empty list, more than 50, or a value over 20 characters → 422; the same symbol twice → once; one malformed stored result → that stock's cells say so
- out of scope: sector counts and medians → T-68; new figures or a grade per question → not planned
- verify by: a test that compares every cell with `/explanations` for AAPL, JPM and SPY; API tests for limits, unknown symbols and a missing API key; a query-count test
- log:
  - 2026-12-29 agent-architect: 5 → 3 points: the query and the state rule come from T-55, and a cell is picked from the sentences of `/explanations`

### T-68 · A sector in numbers: calls, medians and who is highest
- type: story
- status: todo
- owner: agent-backend
- area: backend
- priority: P2
- points: 3
- milestone: M5
- parent: T-45
- blocked by: T-63, T-67
- blocks: T-69
- security-relevant: no
- design: `docs/adr/0002-home-and-sector-reads.md` section 4 (contract)
- goal: the user knows what is usual in a sector before judging one company in it
- acceptance:
  - [ ] `GET /api/v1/sectors/{sector}` takes one of the 13 keys of T-63 and finds the sector's watched stocks with the same rule
  - [ ] Calls as counts: buy, hold, sell and without a call. No percent
  - [ ] A median, with the number of companies behind it, only from three companies that have the figure: gross margin, revenue growth in the last year, margin of safety, debt to equity, current ratio, beta. With an even number it is the mean of the middle two
  - [ ] Left out of a figure, and named: a margin of safety when the model doesn't fit or fits weakly; a debt to equity that is negative or belongs to a lender or an insurer; every missing figure
  - [ ] Who stands out, under the same minimum of three: the highest gross margin, the highest revenue growth (with its year), the highest margin of safety, the lowest debt to equity. The sentence names the figure ("הרווח הגולמי הגבוה בסקטור"), never "the best" or "the strongest company"; a tie names all of them
  - [ ] The questions "מה החברה עושה?", "מה קורה עכשיו?" and "מה ישנה את דעתנו?" have no such line, since no figure there is better when it is higher
  - [ ] Reports due, nearest first, with the days left; an unknown date comes last as "אין נתון"
- failure case: fewer than three companies with a figure → no median and nobody stands out, and the response says how many there are; one company → that there is nothing to compare it with; a sector without stocks → empty, not an error; an unknown key → 404
- out of scope: a sector's past results → T-46; averages against the whole market → not planned
- verify by: table tests at 2, 3 and 4 companies; a sector of lenders (JPM and invented ones), where debt and margin of safety have no median; a tie; a company moved by a correction

### T-69 · The sector page
- type: story
- status: todo
- owner: agent-frontend
- area: frontend
- priority: P2
- points: 5
- milestone: M5
- parent: T-45
- blocked by: T-64, T-68
- blocks: T-70
- security-relevant: provider text and the user's free text shown in the page
- design: `docs/adr/0002-home-and-sector-reads.md` section 4. The page reads `/classifications`, then `/comparison` for the table and `/sectors/{sector}` for the summary
- goal: the user sees a company beside its like and knows which one to open
- acceptance:
  - [ ] `/sectors/[sector]`, reached from the list; above the table the calls in words, the reports due, the medians and who stands out, each with the number of companies behind it
  - [ ] A table with the seven questions as rows and the companies as columns: tone icon, the figure with its label, and the cell's sentence in a disclosure. The header row and the question column stay visible while scrolling, inside the table's own region
  - [ ] `docs/DESIGN.md` 3.3 is updated in the same PR: the sentence stands in a disclosure (the design has the text in the cell), and the list form starts below 1024px, which closes its open point
  - [ ] Below 1024px the table becomes a list per question with one line per company, without sideways scroll
  - [ ] The niche is a filter. The medians stay those of the whole sector, and the page says so
  - [ ] The sector's data can be of different days: each company shows its data date
  - [ ] Funds have their own page with one question; unclassified has the same page as a sector
- failure case: an unknown sector in the address → the normal 404; one company → it shows alone, with a sentence that there is nothing to compare it with; the summary fails → the table still shows, with a retry for the summary
- out of scope: choosing companies to compare → T-70; correctness of a sector → T-46
- verify by: component tests with 1, 2, 3 and 12 companies, a fund, a filter and a failed summary; E2E at 1280px, 1024px, 768px and 390px; axe

### T-70 · Compare 2 to 4 stocks
- type: story
- status: todo
- owner: agent-frontend
- area: frontend
- priority: P2
- points: 5
- milestone: M5
- parent: T-45
- blocked by: T-67, T-69
- security-relevant: symbols from the address, and provider text shown in the page
- design: `docs/adr/0002-home-and-sector-reads.md` section 4 (`/comparison`)
- goal: the user weighs a few candidates on the same questions, without opening a tab for each
- acceptance:
  - [ ] Checkboxes on the sector page and a "השוואה" button that is off below two and says why; after four the other boxes are off and say why
  - [ ] `/sectors/compare?symbols=AAPL,JPM` shows them side by side, in the order of the address, from any mix of sectors, with each cell's sentence and figure. The address can be kept and opened again
  - [ ] Each column shows the call, the score and the data date; a stock can be added from the watched ones and removed
  - [ ] Given two stocks of different sectors, then the page says that some figures aren't comparable, and a figure that doesn't fit a company says so in its own cell
  - [ ] No column is marked as the winner, and there is no total
  - [ ] Below 1024px it is a list per question with one line per stock
- failure case: an unknown symbol in the address → named in a message, and the others show; fewer than two left → an explanation and a link to the sectors; more than four → the first four and a message; the same symbol twice → once
- out of scope: saving a comparison → not planned; stocks that aren't watched → T-49
- verify by: component tests with 2, 3 and 4 stocks, mixed sectors, a fund, and each bad address; E2E from the checkboxes to the comparison and back, by keyboard; axe

### T-71 · The home page's list by sector
- type: story
- status: todo
- owner: agent-frontend
- area: frontend
- priority: P2
- points: 2
- milestone: M5
- parent: T-45
- blocked by: T-56, T-63
- security-relevant: no
- design: reads `GET /classifications` beside `GET /home`, only when "לפי סקטור" is chosen
- goal: the user can read the daily list in the same order as the sectors
- acceptance:
  - [ ] The home page's list has two orders, "דורש תשומת לב" (default) and "לפי סקטור", as a pressed-button group
  - [ ] "לפי סקטור" groups the rows under the sector's Hebrew name with the number of stocks, in the order of the sector list, and inside a group in the order of "דורש תשומת לב"
  - [ ] The choice stays in the address, so back and reload keep it
- failure case: the classification can't be read → "לפי סקטור" is off and says why; the default order works
- out of scope: niches on the home page → not planned
- verify by: component tests of both orders with a fund and an unclassified stock; E2E: switch, open a stock, go back; axe

### T-75 · The valuation keeps the sector label and the multiple it used
- type: tech
- status: todo
- owner: agent-backend
- area: backend, agents
- priority: P2
- points: 1
- milestone: M5
- parent: T-45
- blocked by: T-72 (both change the evidence of the valuation)
- security-relevant: no
- design: `docs/adr/0002-home-and-sector-reads.md` section 6
- evidence: `ev_ebitda_value` picks the multiple by `info["sector"]` at run time, and the result keeps neither. The page may show FMP's label instead
- goal: it can always be told which label and which multiple stood behind a stored valuation
- acceptance:
  - [ ] `ValuationEvidence` holds `sector` and `industry` as the agent read them, and `ev_ebitda_multiple`; all optional, null for older results
  - [ ] The multiple is the one the calculation used, from the same code, and null when that method didn't run
  - [ ] No figure, signal, prompt or migration changes: the calibration tests and the prompt snapshots pass without an update
  - [ ] The inventory accounts for the new fields
- failure case: no sector → null label, and the multiple that the calculation falls back to, if it used one
- out of scope: telling the user that the two labels differ, and feeding the user's correction to the valuation → `FUTURE_IMPROVEMENTS.md`
- verify by: agent tests with AAPL and JPM, an unknown sector and a missing EBITDA
- log:
  - 2026-12-29 agent-architect: created from question 3 of T-45. Can be done any time after T-72; every run before it is lost to this question

## M6 and M7 — epics, detailed when their milestone starts

### T-46 · M6: correctness pages for stock, sector and system
- type: epic
- status: todo
- owner: agent-pm
- area: frontend, backend
- priority: P2
- milestone: M6
- goal: the user sees what the system said, what it assumed, and whether each turned out right. First step: price outcomes for a stock, a sector and the whole system, with the counting rule of T-32, ranges, and comparison with holding the stock and the index. Second step: the assumptions of T-34 are resolved by code as held, broken, open or can't be checked, and shown against the price result, so "right for the reason given" is separate from "lucky". Replaces `/track-record` and the track record card. Details: `docs/plans/verification-lab.md`.

### T-47 · M7: verification lab with rules fixed in advance
- type: epic
- status: todo
- owner: agent-pm
- area: backend
- priority: P2
- milestone: M7
- goal: a change to weights, limits, prompts or the model's right to override is registered before it is tested, measured once on decisions made after the registration, and ends as passed, failed or not enough evidence. `scripts.backtest_weights` stops showing its test part on every run, leaves a gap between fit and test, and counts independent calls. The first registration to consider: the score rule alone against the model's final call. Takes the method of stratgen-skill, not the tool. Details: `docs/plans/verification-lab.md`.

## Information site — later

### T-48 · Longer Hebrew explanations written by the model
- type: story
- status: todo
- owner: agent-backend
- area: agents
- priority: P2
- points: 8
- goal: the user gets a fuller explanation where the code sentences of T-37 aren't enough
- acceptance:
  - [ ] An eval report compares the current and the new prompts (CLAUDE.md section 16): label accuracy and stability don't fall, faithfulness is at least the current value, and the token cost is stated
  - [ ] The compliance gate covers Hebrew first: `backend/app/domain/compliance.py` matches English phrases only, so Hebrew text would pass unchecked today
  - [ ] Every figure in the text exists in the agent's stored result
- failure case: the text fails compliance or quotes a figure that isn't stored → the sentences of T-37 show instead
- out of scope: replacing the code sentences; any change to a signal
- verify by: `evals.compare` report; compliance tests with Hebrew promises and hype

### T-49 · Ideas tool for new candidates
- type: epic
- status: todo
- owner: agent-pm
- area: frontend, backend
- priority: P2
- goal: the user finds companies worth analysing that aren't on the list yet, for example by sector or niche, and sends one to analysis. Starts only after M6, when it is known where the system tends to be right. Needs a source for candidates within the free provider limits.
