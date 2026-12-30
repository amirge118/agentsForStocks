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
- status: in-review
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

### T-41 · The extended stock page
- type: story
- status: in-progress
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

### T-42 · Show the stored evidence on the extended page
- type: story
- status: todo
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
  - 2026-12-30 agent-frontend: frontend part on `feat/T-43-arrange-page`, not pushed yet: the regular page follows the saved layout (`features/stock-page/arrange.ts`), add and remove on the extended page, arranging and reset on the regular page, optimistic saving (`lib/hooks/layout.ts`). Points left open by review are recorded in `docs/DESIGN.md` 3.1.1. Not checked with a screen reader

## M4 to M7 — epics, detailed when their milestone starts

### T-44 · M4: a home page that says what changed
- type: epic
- status: todo
- owner: agent-pm
- area: frontend, backend
- priority: P2
- milestone: M4
- goal: in one minute in the morning the user knows which stocks to open. The page shows calls that changed since the previous run with the reason, reports due in the next 14 days, stocks with weak or missing data, and one Hebrew line per watched stock with its call, score and daily percent move. A day without change says so, and a failed, partial or old run is marked at the top. No amounts and no mark of which stocks are held.

### T-45 · M5: sectors, niches and comparison
- type: epic
- status: todo
- owner: agent-pm
- area: frontend, backend
- priority: P2
- milestone: M5
- security-relevant: a new write endpoint
- goal: the user judges a stock against its like, in a classification he controls. A sector list (the 11 standard sectors, plus funds and unclassified) with a free niche below each. The provider's label stays visible beside the user's correction, and the correction survives new runs. A sector page shows its companies by niche, the spread of calls as counts, medians of key figures from three companies up, upcoming reports, and who is strongest on each of the seven questions. Comparison puts 2 to 4 companies side by side with the same figures and explanations. The provider's sector also feeds the valuation (`_SECTOR_EV_EBITDA`, `cash_flow_dcf_fits`); the correction changes display only, since feeding it to the valuation needs an eval report.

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
