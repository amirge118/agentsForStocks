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
- status: todo
- owner: agent-backend
- area: backend
- priority: P1
- evidence: `backend/app/pipeline/lock.py:46-47` closes the connection after a failed `pg_advisory_unlock`; with a pooled engine the connection returns to the pool still holding the session lock (QA reproduced on Postgres: after `close()` another engine is refused, after `invalidate()` it succeeds). Same gap in `acquire()` at `lock.py:81-83` — confirmed by QA on PR #123
- acceptance:
  - [ ] `invalidate()` before `close()` when the unlock failed, and in the `acquire()` exception path when the lock may have been taken
  - [ ] A Postgres test takes the lock for real, makes the unlock fail, and shows another engine can take it afterwards

### T-27 · Concurrent daily-close saves return a 500
- type: bug
- status: todo
- owner: agent-backend
- area: backend
- priority: P1
- evidence: `backend/app/repositories/daily_closes.py:20-31` reads then inserts with no ON CONFLICT; reached from `backend/app/api/v1/endpoints/portfolio.py:285-287`. Strict xfail in `backend/tests/integration/test_postgres_money.py` reproduces the `IntegrityError` — confirmed by QA on PR #122
- acceptance:
  - [ ] Insert with `ON CONFLICT DO NOTHING`; the strict xfail flips to XPASS and its marker is removed
