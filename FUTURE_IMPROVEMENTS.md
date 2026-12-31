# Future Improvements

Add ideas and "nice to haves" discovered during implementation here.
Format: `- [ ] Description [PRIORITY: HIGH / MED / LOW]`

**Current focus: reliability and improving what exists, not new features.** Sections 1–4 are
in order of work; within a section, top first. New capabilities wait in section 6 until the
current pipeline is trustworthy and measured. A new idea goes in the section it belongs to.

## 1. Reliability now — the pipeline must not lie or break silently
- [ ] Protect `main` in GitHub settings: require the CI checks to pass before merging, no direct pushes (a setting, not code) [PRIORITY: HIGH]
- [x] No silent HOLD: a result built on a fallback (model unavailable or its reply unreadable) carries `needs_review` with the reason, and so does a recommendation that held for lack of analysts or built on an analyst that fell back; shown on the verdict, the breakdown, the panels and the watchlist
- [x] Audit for "missing field = 0": risk (D/E, current ratio, beta, short ratio), institutional (ownership, flows → `unknown`), broad_analysis (market cap) now say N/A; EV/EBITDA needs reported debt; owner earnings assume maintenance ≈ D&A when capex is missing; the liquidity trend and yearly growth skip a missing figure
- [x] Tests read the real environment: five tests (`test_llm_router.py`, `test_preflight.py`, `test_api.py::test_agents_show_their_effective_profile`) fail when `GEMINI_API_KEY` / `GROQ_API_KEY` / `LLM_PROVIDER` are set in the shell — isolated: conftest drops every Settings variable from the environment and ignores `.env`
- [x] CI: `timeout-minutes` on the Playwright install (it hung twice before any test ran) and the browser cached per Playwright version
- [x] FMP call counter in the DB (`provider_calls`, one atomic upsert per call): a restart or a second process no longer resets it; the in-process count stands in while the DB is down
- [x] Every scheduled job run is recorded (`job_runs`); `/health` reports each job's latest due run (`ok`, `running`, `partial`, `failed`, `missed`) and logs a miss or failure once a day (metric `scheduled.job.problems`)
- [x] Daily LLM budget (`LLM_DAILY_BUDGET_USD`, default $2): paid calls are refused once the market day's spend (seeded from the ledger) reaches it — the chain moves on or the agent falls back and is marked needs_review; a warning at 80%, an error once spent
- [x] Failed agent runs of the daily job are retried later the same day (`PIPELINE_RETRY_ATTEMPTS` × `PIPELINE_RETRY_DELAY_MINUTES`, default 2 × 30), with everything downstream of them forced
- [x] A ticker is checked against Yahoo's chart when added to the watchlist: unknown (404) → 422; when Yahoo can't be asked, the well-formed symbol is accepted
- [x] One pipeline run at a time across processes: a Postgres advisory lock (`PipelineLock`) held by the daily job, its retries and manual runs (a manual run during the daily job gets 409; the daily job waits for a manual run)
- [ ] The provider cache expires by `time.monotonic()` (`app/providers/cache.py`), which stops while the host sleeps (T-76): a run after a night's sleep can read quotes, prices and news cached the day before as if they were less than 6 hours old. Expire by the wall clock [PRIORITY: HIGH]
- [ ] A free provider's 429 cooldown (`app/llm/quota.py`, `cool_down`) counts monotonic time, so a long `retry-after` keeps the provider skipped for the time slept too; the minute window has the same property, harmlessly [PRIORITY: LOW]
- [ ] `PipelineLock.acquire` counts its 2 hour wait in monotonic time, so time asleep isn't part of it; decide whether it should be [PRIORITY: LOW]
- [ ] A retry of failed agent runs is dropped when the host wakes more than an hour after its time (`misfire_grace_time=3600` in `app/pipeline/retry.py`), and no further attempt is planned [PRIORITY: LOW]
- [ ] A stored recommendation without `compliance` fails validation, so `GET /symbols` answers 500 for the whole watchlist; serve such a row without it, as a missing score or action is (T-30 QA) [PRIORITY: LOW]

## 2. Go live and verify on real data
- [x] Deployment ready in the repo: `docs/deploy.md` (server, firewall, DNS, keys, checks, upgrades, restore), `infra/deploy/init-env.sh` (a production `.env` with fresh secrets), profile `https` (Caddy + Let's Encrypt, the only service on the internet; every other port on 127.0.0.1), profile `backup` (a daily `pg_dump`, kept 14 days) — CI checks the Caddyfile, that no port binds 0.0.0.0, and that a backup is written and readable
- [x] Full Docker stack checked end to end (2026-10-28, `docker compose up` exactly as `docs/deploy.md`): preflight READY, a 5-symbol run from the dashboard 70/70 completed. It found two defects, fixed: the free tiers' per-minute limits made 47 of 70 judgements fall back with `LLM_QUOTA_MAX_WAIT_SECONDS=5` (0 with 60, the run takes ~6 minutes), and `/health` called runs due before the first install `missed`
- [x] Stabilisation check: `python -m scripts.verify` on the 5-symbol watchlist (AAPL MSFT NVDA GOOGL AMZN) → PASS, or every WARN explained in this file; then the same from the Docker stack (`sh infra/deploy/verify.sh`). Save `--json` reports to compare later runs. Docker, 2026-11-03: PASS, 70 of 70 agent runs, 0 fallbacks (`docs/evaluation/verify-2026-11-03.json`); the one explained gap is `institutional`, see section 3
- [x] A few days of runs in a row (manual, or `SCHEDULER_ENABLED=true` on a test install) with `/health` green, no `missed` / `failed` job, and each `agent_card` free of failures and fallbacks — only then resume section 4. The plan, exit criteria, daily check and log for the 9-symbol watchlist: `docs/plans/stabilization.md`. Passed 2026-11-15: five scheduled runs of 126 agent runs, 0 failed, 0 fallbacks, $0, FMP ≤ 46 a day; two nights missed because the laptop slept, not because of the app. Next: `docs/plans/improvement-2026-11.md`
- [ ] Go live (the person's side): a server, a domain pointed at it, the provider keys; then `docs/deploy.md` steps 2–5 [PRIORITY: HIGH]
- [ ] Copy the backups off the server (rsync / object storage / provider snapshots) — a dump on the same disk doesn't survive the disk [PRIORITY: MED]
- [ ] First run with `ANTHROPIC_API_KEY`: preflight confirms a live request on SDK 2.x / API version 2026-10-21, and one `run_pipeline` exercises the chain's last step (Claude Haiku 5.5) and the reasoning model [PRIORITY: HIGH]
- [ ] Smoke-test yfinance against live Yahoo from production (yfinance 1.x fetches through curl_cffi; Yahoo isn't reachable from CI / the dev sandbox) [PRIORITY: MED]
- [ ] Publish images to GHCR and add a deploy workflow [PRIORITY: MED]

## 3. Data quality — close the gaps the agents run with today
- [ ] Attribute and measure usable evidence per agent run, then prioritize source and processing fixes from the report ([draft work plan](docs/plans/agent-data-quality.md)) [PRIORITY: HIGH]
- [x] Keep uncomputable financial-history CAGR and unreported institutional share changes explicit through calculation, prompt and display ([phase 2](docs/plans/agent-data-quality.md#2-verify-and-fix-processing-in-two-more-agents)). Done 2026-11-30: a CAGR that can't be computed is `None` / N/A from `cagr()` to the panel; holders or 13F rows without a figure show N/A, and holders that report no change give an `unknown` flow, not `flat`
- [x] Analyst estimates for the symbols FMP's free plan refuses (8 of 13 on 2026-11-13): Yahoo's consensus for this fiscal year and the next, through the same FMP → Yahoo fallback as statements and holders (`estimate_rows`). Withheld in point-in-time runs, like FMP's
- [ ] Measure the effect of the estimates fallback on `growth`: it was bullish 53 of 59 times and the worst 5-day track record (22% hit, −6.5% alpha, 2026-11-30); compare its signal spread and `track_report` once results with estimates settle, then decide on its weight [PRIORITY: HIGH]
- [x] `valuation` returned "bullish" on margins of safety of +188% to +3153% (OSCR, PGY, EOSE): above +100% the model is taken not to fit, the result is neutral and the model isn't asked
- [x] `scripts.verify` / `infra/deploy/verify.sh`: preflight + every agent on a few symbols + a report (signals matrix, missing inputs, needs review, violations; PASS / WARN / FAIL; `--json` to compare runs). First run (AAPL NVDA JPM XOM JNJ) found the earnings release missing for NVDA and XOM: its file name follows no rule, so it is now found by its type (EX-99.1) in the filing's index headers — growth went from 3/5 to 5/5 symbols with management commentary
- [ ] XOM has no 10-K text: SEC's ticker map now points XOM to "ExxonMobil Holdings Corp" (CIK 2115436, a new holding company with no 10-K yet; FMP agrees), so moat / broad_analysis / risk run without it until its first 10-K (~Feb 2027). If it recurs: fall back to the predecessor's CIK [PRIORITY: LOW]
- [ ] `earnings_dates` is listed as missing for every symbol although the next date is filled from FMP's earnings rows: move that fallback into `fetch()` so the gap reflects what the agent really lacked [PRIORITY: LOW]
- [x] Insider trades from Yahoo were never counted: yfinance 1.7 leaves `Transaction` empty and puts the type in `Text` ("Sale at price ..."), so `score_insider_trades` found 0 trades; it now reads `Text` too
- [x] Insider buy rate counted Form 4 price tranches as separate trades (AAPL: one sale by one person = 4 rows); it now counts one decision per person, day and direction. Yahoo and the SEC can still differ: the SEC path reads only the latest Form 4 filings, and Yahoo's rows lagged by a week on 2026-11-03
- [x] Yahoo news failing from a home connection (`Ticker.news` on yfinance 1.7.0 raised "YAHOO! FINANCE IS CURRENTLY DOWN" while other Yahoo data worked, 2026-11-03): news now falls back to Yahoo's public RSS feed, read with regexes rather than an XML parser
- [x] Preflight said OpenViking was `reachable` when it wasn't, because `recall` swallows the failure; it now uses `ping`, which raises (still not required for readiness)
- [x] `format.test.ts` failed outside UTC (`formatDateTime` uses the machine's time zone): Jest now runs in UTC
- [x] `scripts.verify` names results with no evidence (neutral at 0% with empty inputs) on their own lines and in the PASS text; the verdict stays PASS because some gaps are expected on free plans
- [x] Insider trades and earnings dates when Yahoo is blocked: open-market purchases / sales from the SEC's Form 4 filings (`EdgarClient.get_insider_transactions`), the next report date from FMP's `earnings` rows — checked live (AAPL: 24 Form 4 sales, next report 2026-11-02)
- [ ] News headlines when Yahoo's RSS feed is blocked too: FMP's news endpoints are not in the free plan (402); from a home connection on 2026-11-03 Google News answered 503 and Nasdaq reset the connection, and all three RSS feeds are refused by the cloud environment's proxy — check the feed from production [PRIORITY: MED]
- [x] Growth without FMP transcripts: the latest SEC earnings release (8-K Item 2.02, Exhibit 99.1) takes their place — live: AAPL growth went from no commentary to bullish on the Q3 release
- [x] FMP's free plan covers only some symbols (2026-11-04: MSFT yes; GOOG, OSCR, EOSE refused with 402 on every statement endpoint), and one refusal blocked that endpoint for every symbol until a restart. A refused symbol is now remembered on its own, and statements, ratios and earnings come from Yahoo in FMP's shape (`app/providers/yahoo_statements.py`); on MSFT all compared figures match except `totalDebt` (Yahoo $56.8B, FMP $128.8B, which also counts more leases; GOOGL and AMZN match exactly)
- [ ] Analyst estimates and earnings-call transcripts have no fallback yet for symbols FMP refuses: `growth` runs without them (`estimates` gap) [PRIORITY: MED]
- [x] A recommendation built on many no-evidence analysts isn't marked `needs_review`: on 2026-11-04, eight of nine symbols got a HOLD or SELL with financial_history and earnings at neutral 0% and nothing said so on the verdict. Now `needs_review` names them when analysts with nothing to judge (neutral at 0% with data gaps) or missing hold 20% of the weight or more (`NO_EVIDENCE_REVIEW_SHARE`). A guard: replayed on every stored recommendation (2026-11-03 to 11-13) it flags none: the 11-04 results were stored again after the data fixes; the 20% is a judgement
- [x] Institutional ownership on the FMP free plan (402): Yahoo's ten largest holders and their last-quarter change in shares fill it in; a holder not reported for over a year is left out
- [ ] `ownership_trend` (13F by quarter) still has no free source, so `institutional` sees one quarter only [PRIORITY: LOW]
- [x] Valuation read Yahoo's computed `freeCashflow`, which can be far off (2026-11: MSFT $3B against $67B reported, HIMS $849M against $60M): the reported figure now replaces it, and a margin of safety above +100% is recorded as a contract violation
- [ ] Valuation assumes up to 25% growth for five years from past revenue, which gives small, young companies very wide margins (2026-11: PGY +310%, OSCR +77%, both insurers or lenders where a cash-flow DCF fits poorly). Test a lower cap, or a financials-specific method, on settled outcomes [PRIORITY: HIGH]
- [x] FMP budget: one request per statement endpoint and symbol whatever `limit` an agent asks (`FMP_STATEMENT_ROWS`), and an endpoint outside the plan is not asked again — 12 calls per symbol, measured live (was ~22)
- [x] More invariants: risk (bullish with D/E > 3 and current ratio < 1), earnings (beat rate ≥ 75% and a positive reaction yet bearish, and the reverse, over ≥ 4 quarters), institutional (a signal against the net flow); D/E in one unit (`risk.debt_to_equity_ratio`)
- [x] Show data gaps, contract violations and `needs_review` per agent on the symbol page, so a weak result is visible as weak
- [x] FMP earnings history: `FMP_EARNINGS_LIMIT` (5 on the free plan; 9 on a paid one gives the full 8-quarter window)
- [x] Re-review results stored before the per-agent compliance gate existed: `python -m scripts.review_compliance [--dry-run]` (idempotent)
- [ ] A valuation that doesn't fit can still be quoted in words: the stored reasoning and rule check repeat a margin above +100%, and a result stored before the fit rules can keep a bullish or bearish signal above the panel's "gives no signal" [PRIORITY: MEDIUM]
- [ ] `domain/stats.cagr` (and `margin_profile`) pass a NaN row through to the result's top-level figures, which Postgres would reject; no provider sends NaN today (yahoo_statements filters it), so treat non-finite as missing there [PRIORITY: LOW]
- [ ] Point-in-time runs keep today's `ceo`, `employees` and `description` from the company profile (`LIVE_PROFILE_FIELDS` doesn't list them); the prompt already carried them and `broad_analysis.evidence` now stores them under the past date. Withhold them, or mark them as current [PRIORITY: LOW]
- [ ] Risk agent: a negative D/E (negative equity) reaches its prompt and `_bullish_needs_a_sound_balance_sheet` as a figure, so it never counts as high leverage; say "negative equity" instead (the fundamentals vote already treats it as missing) [PRIORITY: MED]
- [ ] A stored `result_json` that isn't an object still breaks `/symbols/{symbol}/results`, `/recommendation` and `GET /symbols`; read it as empty, as `/explanations` does. Only a row changed outside the pipeline can look like that [PRIORITY: LOW]
- [ ] `daily_closes.py`: insert in chunks; one statement holds at most 10,922 rows on Postgres [PRIORITY: LOW]

## 4. Measure, then improve what exists (needs settled outcomes)
- [ ] The recommendation was frozen from 2026-11-13 to 11-27 (identical score per symbol): its only daily weighted input is `valuation`; `technicals`, `sentiment` and `market_scanner` change daily but weigh 0, the rest are reused until a report. Decide whether something daily should carry weight (`technicals` had the 2nd-best 5-day record, 58%) once the 20-session outcomes settle; meanwhile `track_report` shows `decisions` (signal changes) next to calls [PRIORITY: HIGH]
- [ ] The track record in the recommendation's prompt counts every daily row as a call, so the model sees overlapping repeats as evidence; use the independent count of T-32, with an eval report [PRIORITY: HIGH]
- [ ] Feed the user's corrected sector (T-45) to the valuation too: the provider's label picks the EV/EBITDA multiple and decides whether a cash-flow DCF fits, so a wrong label distorts it. With an eval report [PRIORITY: MED]
- [ ] Say on the stock page when the valuation used another sector label than the one shown: it reads Yahoo's, the page FMP's first. T-75 stores the label and the multiple [PRIORITY: MED]
- [ ] Convert the statements of a company that doesn't report in dollars, instead of giving no valuation (T-72). Needs the owner's approval of a source of exchange rates, a rule for which day's rate fits a yearly figure, and an eval report (ADR-0002 section 7) [PRIORITY: LOW]
- [ ] Extended page: name the currency a company reports in beside its statement figures. T-42 shows them without a sign, and T-72 stores the currency [PRIORITY: LOW]
- [ ] Skip the recommendation's model call when every input is unchanged since the last run (reuse the reply) [PRIORITY: LOW]
Change a prompt, model, weight or skill only on evidence: an eval report or an out-of-sample backtest win.
- [ ] Quality vs price — watch it in the settled outcomes: on 2026-11-02 four of five symbols were BUY although valuation was bearish on three of them (AAPL 90%, NVDA 75%, JNJ 85%). The quality agents (financial_history 20, moat 15, broad_analysis 10, growth 10 = 55 of the 100 weight points) favour great companies whatever their price, against valuation's 20. Once ~20 sessions have settled, check with `track_report` and backtest A whether the overvalued BUYs underperform; if they do, test a valuation cap like the risk cap [PRIORITY: HIGH]
- [x] Agent improvement loop: `scripts.agent_card` (runs, data gaps, violations, model calls, track record, eval coverage, where to start), `docs/agent-improvement-loop.md`, `docs/agent-journal.md`
- [x] First logged round: `recommendation_v2` vs the current prompt — rejected (faithfulness 1/6 vs 2/6 = noise, +16% tokens); both prompts make up a "main risk" when no analyst reports one (`docs/agent-journal.md`)
- [x] Round 2: `recommendation_v3` (name only a reported risk) — rejected: faithfulness 50% → 50%, and it now attributes the invented risk to the risk analyst; the prompt carries no analyst reasoning at all
- [ ] This week's movers value the move for the shares held now: shares bought or sold mid-week make the dollar figure approximate (the percent is exact) [PRIORITY: LOW]
- [ ] A held symbol Yahoo has no history for (delisted, renamed) is asked for again every 6 hours by the performance view; remember "no data" per symbol and day [PRIORITY: LOW]
- [ ] E2E "a row can be dragged into place with the keyboard" failed once under a fully parallel local run on Chrome (passes 3/3 alone): watch it in CI [PRIORITY: LOW]
- [x] Dropped, the portfolio UI was removed on 2026-12-26 (T-28): Portfolio sectors: a fund counts as one "Fund" sector; split an ETF by its own sector weights (yfinance `funds_data.sector_weightings`) [PRIORITY: LOW]
- [x] Dropped, the portfolio UI was removed on 2026-12-26 (T-28): Portfolio risk: "moving together" reads pairs only; group three or more (clusters) once the portfolio has enough names to need it [PRIORITY: LOW]
- [x] Dropped, the portfolio UI was removed on 2026-12-26 (T-28): Edit a transaction from the portfolio page (the API has `PUT /portfolio/transactions/{id}`; the page can only delete and re-record one today) [PRIORITY: LOW]
- [x] Dropped, the portfolio UI was removed on 2026-12-26 (T-28): Portfolio page: a ledger of transactions with cash (USD, average cost); a summary (total assets, P/L, today and this week), this week's movers, positions with the agents' view, sector weights with optional targets, time-weighted return vs SPY, risk; amounts never in a prompt, a log or the repository — `docs/plans/portfolio.md` (replaces the weights-only idea of `docs/plans/improvement-2026-11.md` step 2) [PRIORITY: HIGH]
- [x] Round 3 (done 2026-11-15: faithfulness 50% → 90%, accuracy and stability unchanged, +33% input tokens; `docs/agent-journal.md`): give the recommendation prompt each analyst's short reasoning (data before prompt), and realistic reasoning in the consensus eval case — planned in `docs/agent-journal.md` [PRIORITY: HIGH]
- [ ] More labelled `recommendation` eval cases (only 2 today: consensus, risk_override) — e.g. mixed signals, missing analysts, bearish consensus [PRIORITY: MED]
- [x] Don't pay twice for the same judgement: the same prompt reuses the model's stored reply for `LLM_REUSE_MAX_DAYS` (default 30, `app/llm/replies.py`); `--force` always asks, fallbacks are never stored, and `/runs` marks a run `reused`
- [x] Agents don't run while their result is still good: `app/agents/refresh.py` sets per agent how long (`AGENT_REFRESH` overrides, shown on `/agents`); the stored result is copied to today with no data fetched and no model call, marked `reused` on `/runs` and with its real date on the symbol page
- [x] A run before the market closes no longer costs that day's close: the first run after the close replaces a daily agent's earlier result (`awaits_the_close`)
- [ ] `market_close` assumes 16:00 ET: on an early close or a holiday a run after the real close may repeat the daily agents once; use a market calendar if it matters [PRIORITY: LOW]
- [x] Confidence on partial data: ceilings in code (`confidence_limits`): growth without estimates 60%, institutional without the ownership trend 50%, valuation at 50% with a margin above +100% or on a lender/insurer and 25% with no intrinsic value. Replayed on 2026-11-04's nine symbols: no action changes
- [ ] Check the confidence ceilings (60 / 50 / 25) against the first settled outcomes with `scripts.track_report` and `scripts.backtest_weights`: they are a judgement, no outcome has settled yet [PRIORITY: HIGH]
- [ ] Institutional: top holders are largely index funds, whose shares rise with inflows, which may be why 7 of 9 read bullish. Exclude passive holders from the net change, or say so in the prompt (with an eval report) [PRIORITY: MED]
- [ ] Show why a confidence was lowered on the symbol page in plain words, not only among the contract violations [PRIORITY: LOW]
- [ ] Valuation: the model's confidence can exceed the rule's by far (GOOG, 2026-11-04: +21% margin, rule 42%, model 85%). Measure it on settled outcomes before limiting it [PRIORITY: MED]
- [ ] Agent card on the dashboard (`/agents/<name>`), from the same `build_card` [PRIORITY: LOW]
- [ ] Run the outcome eval suite live once a few weeks of recommendations have settled — the baseline for every later prompt / model change [PRIORITY: HIGH]
- [ ] The recommendation prompt and the outcome review still count every daily row ("right N of M"): count independent calls there too (T-32 did the API and the pages; a prompt change needs an eval report) [PRIORITY: MED]
- [ ] Market periods use the NYSE holiday rules (`domain/market_calendar.py`), which don't know one-off closures; take the sessions from stored benchmark prices if a period boundary ever matters [PRIORITY: LOW]
- [ ] Run backtest A once a few weeks have settled; change weights only on a clear out-of-sample win. Includes the weight-0 agents (fundamentals / technicals / sentiment / market_scanner) [PRIORITY: HIGH]
- [ ] One live model baseline (needs `ANTHROPIC_API_KEY`): the free chain and free_gemini presets vs claude-haiku-5-5 / claude-sonnet-5-5, `--repeats 3 --judge`; then decide the default provider and models [PRIORITY: HIGH]
- [ ] Decide on the ready experiments with that eval, and make the winners defaults: prompts_v2, haiku55, rule_based_quant (−2 calls per symbol), skills per agent, cheap_alt_news [PRIORITY: MED]
- [ ] Valuation calibration: re-check against settled outcomes (the live pin is AAPL vs MSFT, 2026-10-26); tie growth to reinvestment (g ≈ ROIC × reinvestment rate) so growth capex isn't both excluded from cash flow and credited with the growth [PRIORITY: MED]
- [ ] Historical market cap for point-in-time runs: close on `as_of` × shares outstanding from the last filed statement, so valuation / fundamentals / market_scanner work in historical runs instead of answering 0% on the withheld `info` [PRIORITY: MED]
- [ ] Backtest B: re-run the pipeline over a grid of past dates into a separate database, settle it, then the same reports as A — `docs/plans/backtest.md`. After the historical market cap [PRIORITY: MED]
- [ ] Type-check the backend with mypy in CI (strict for `app/llm`) — the provider Protocol is only checked by tests today [PRIORITY: MED]
- [ ] Backtest A on more than one agent at a time (pairs, or a coordinate search) once there are enough cases that it won't just fit noise [PRIORITY: LOW]
- [ ] Track record over time: hit rate per month per agent on `/track-record`, to see whether a change helped — needs a few months of settled calls [PRIORITY: LOW]

## 5. Operations hygiene
- [ ] `Figure.value` is typed `float | str | None`, but `whole()` stores an int, so serialising some sentences (/explanations, /home) logs a Pydantic `UserWarning`; widen the type and regenerate the contract [LOW]
- [x] `TTLCache` never dropped an expired entry and had no size cap: now it drops expired entries, then the soonest to expire, past `max_entries` (5,000)
- [x] Every provider result was cached for 6 hours: a call can now ask for its own TTL; portfolio quotes live 60 s while the market is open, 30 min while it is closed
- [ ] `yf.download` prints a failed symbol to stdout instead of logging it ("1 Failed download"): harmless, but noise in the API's output. Silence it, or log it through `logging` [PRIORITY: LOW]
- [x] A run delayed past `misfire_grace_time` was lost on a laptop that sleeps: the grace is 16 hours, and since T-76 the scheduler reads the wall clock every minute, so a due job starts when the host wakes
- [ ] The backup loop (`infra/backup/backup.sh`) waits with `sleep 86400`, which likely doesn't count time the Docker VM is paused (not measured), so backups drift to more than a day apart; compare the wall clock in shorter sleeps [PRIORITY: MED]
- [ ] Grafana alerts: failed runs, fallbacks, daily LLM cost above a threshold, FMP budget at 80%, a free tier past 90% of its daily limit [PRIORITY: MED]
- [ ] Give Grafana a read-only Postgres role instead of the app's credentials [PRIORITY: LOW]
- [ ] Send the observability data to a hosted backend (Grafana Cloud / Honeycomb) for a deployed instance — only OTEL_EXPORTER_OTLP_ENDPOINT/HEADERS change [PRIORITY: LOW]
- [ ] Make uvicorn's own access/startup logs use the JSON formatter too (`--log-config`) [PRIORITY: LOW]
- [ ] Pin GitHub Actions by commit SHA and Docker base images by digest (Dependabot keeps them updated) [PRIORITY: LOW]
- [ ] Re-read the free-tier limits each quarter: they change often (Gemini cut Pro to ~50/day, Groq dropped Llama from its free tier) [PRIORITY: LOW]
- [ ] Move the provider cache and the free-tier quota state to Redis — only once there are several API replicas [PRIORITY: LOW]
- [ ] Add OpenViking connectivity to /health (only when OPENVIKING_ENABLED) [PRIORITY: LOW]
- [ ] Re-sync the hand-written shadcn primitives in `src/components/ui` with `npx shadcn add` when the CLI is reachable [PRIORITY: LOW]
- [ ] Running `tests/unit/domain` before `tests/unit/agents` in one pytest call fails three tests (`test_market_scanner_records_volume_spike_pattern` and the recommendation and market_scanner prompt snapshots): an order dependence the default order hides [PRIORITY: LOW]
- [ ] `latest_report` (app/agents/refresh.py) raises on an earnings row with a malformed date, so that symbol's new-report check is skipped with a warning; skip the row instead, as `scheduled_report` does [PRIORITY: LOW]

### Dependencies to watch
- [ ] yfinance (1.7.0) calls `DataFrame.rename(..., inplace=True)`, which pandas 3.1 deprecates — check before a pandas 4 upgrade [PRIORITY: LOW]
- [ ] yfinance 1.x `earnings_dates` gives `Surprise(%)` in percent (4.52), 0.2.50 gave a fraction — nothing reads it today; scale it if an agent starts using it [PRIORITY: LOW]
- [ ] Python 3.14+ for the backend: held at 3.13 because CI tests on 3.13 while Dependabot only moves the Docker image (#107, closed); upgrade `backend/Dockerfile` and `python-version` in `ci.yml` together, then drop the `python` ignore in `.github/dependabot.yml` [PRIORITY: LOW]
- [ ] TypeScript 7 (native Go compiler): typescript-eslint (`<6.1`) and Next's build type-check need the classic compiler API — upgrade once both support TS 7, and drop its `ignore` in `.github/dependabot.yml` [PRIORITY: LOW]
- [ ] openapi-typescript 7.13 declares `typescript ^5`; an npm `overrides` entry gives it TS 6 (output verified identical) — drop the override when it supports TS 6 [PRIORITY: LOW]
- [ ] ESLint 10: eslint-plugin-react / -import / -jsx-a11y (inside eslint-config-next 16) still declare `eslint ≤9` peers, so `npm ci` prints ERESOLVE warnings; their rules were checked to fire under 10 [PRIORITY: LOW]
- [ ] Unpin aiosqlite (held at 0.20.0, test-only): with SQLAlchemy 2.1.6, 0.22.1 hangs the event loop at teardown after a session is cancelled mid-query. Retry when either library fixes it — check with `pytest tests/integration/test_api.py`, and SQLAlchemy 2.1.10 fixed a cancel path in its aiosqlite dialect, so it is worth a retry now; drop its `ignore` in `.github/dependabot.yml` [PRIORITY: LOW]
- [ ] Dependabot `cooldown` (≥7 days before a new release gets a PR), then consider auto-merging patch updates of dev dependencies once CI is green [PRIORITY: LOW]
- [ ] Watchlist table at 390px is about 13px wider than its card, so it scrolls sideways slightly (seen before T-30's marker, which adds no width) [LOW]
- [ ] Hebrew shell follow-ups (T-36): in the story, text fading in on scroll is below WCAG contrast until it settles (the axe check runs with reduced motion); at 390px a negative value in the contribution chart sits on the zero line; DESIGN.md section 7 terms beyond the required ten have no English beside them [LOW]
- [ ] Saved page layout (T-43): a block that later gets its own sentence or drawing joins the default layout, but not a layout already saved, so its sentence stays hidden there until added or reset [PRIORITY: MED]
- [ ] A layout per stock or per asset kind (T-43: one layout serves every symbol) [PRIORITY: LOW]
- [ ] Parallel worktrees collide on the e2e port 3100 (hard-coded in `frontend/playwright.config.ts`); read it from an `E2E_PORT` env variable [LOW]

## 6. Parked — new capabilities (not now)
Revisit once sections 1–4 are done. Priorities are relative within this section.

### Agents
- [ ] `/api/v1/portfolio*` has had no screen since T-28 but still answers, also through the dashboard proxy (`/api/backend/portfolio`): decide whether the proxy should refuse it or the API should go [PRIORITY: MED]
- [ ] The home page card is still titled "Watchlist" under a nav entry named "My stocks": use one name when the site moves to Hebrew [PRIORITY: LOW]
- [ ] PortfolioHealthAgent — portfolio-level risk scoring and rebalancing signals [PRIORITY: MED]
- [ ] PortfolioManagerAgent — aggregates all agent signals → buy/sell/hold decisions (adapted from ai-hedge-fund portfolio_manager.py) [PRIORITY: MED]
- [ ] Bull/bear debate as a `recommendation` prompt variant — plan in `docs/plans/bull-bear-debate.md`; ship only if the scenario and outcome evals beat the current prompt, it triples the recommendation's calls [PRIORITY: MED]
- [ ] Macro regime input for risk / recommendation from FRED (fed funds, 2y/10y, curve, CPI, unemployment, VIX), via a FRED provider (`app/providers/fred.py`, free key, vintage-aware) [PRIORITY: MED]
- [ ] SectorTrendAgent — sector rotation detection using ETF relative strength (see skills/sector_rotation.md) [PRIORITY: LOW]
- [ ] CompsAgent — comparable company analysis (see skills/comparable_companies.md) [PRIORITY: LOW]
- [ ] Fund-specific agents: holdings concentration, expense ratio, tracking error, flows — then a fund recommendation [PRIORITY: LOW]
- [ ] Personality agents (Warren Buffett, Charlie Munger style) using ai-hedge-fund patterns [PRIORITY: LOW]
- [ ] Testable assumptions proposed by the model from a fixed list of metrics, beside the ones code writes (T-34), with an eval report [PRIORITY: LOW]
- [ ] Hit rate per analyst agent in its own prompt ("your bullish calls on this symbol were right 3/7 times") — measure with the outcome suite first [PRIORITY: LOW]
- [ ] Valuation: analyst forward estimates next to the revenue history; risk-free rate from the 10-year Treasury instead of a constant [PRIORITY: LOW]

### Data
- [ ] A free source of quarterly statements, so growth, margin and debt assumptions (T-34) resolve every quarter and not once a year; the architect checks it in T-33 [PRIORITY: MED]
- [ ] Alpha Vantage as a fallback source when yfinance is unavailable [PRIORITY: MED]
- [ ] Sector-ETF benchmark (XLK, XLV, ...) as a second alpha in `decision_outcomes`, to separate stock picking from sector beta [PRIORITY: LOW]
- [ ] Per-market benchmark for alpha by ticker suffix (SPY, `.TA` → TA-35, `.L` → FTSE, ...) [PRIORITY: LOW]
- [ ] EDGAR: parse iXBRL/HTML structure instead of regex for unusual 10-K layouts [PRIORITY: LOW]
- [ ] Analyst estimate revisions as a scheduled data feed [PRIORITY: LOW]
- [ ] StockTwits / Reddit posts for the sentiment agent, screened by a cheap model [PRIORITY: LOW]
- [ ] Polymarket implied probabilities (Fed decision, recession) as macro context [PRIORITY: LOW]

### Knowledge layer (OpenViking)
- [ ] Enable OpenViking: copy ov.conf.example → ov.conf, add ANTHROPIC_API_KEY, run `docker compose up openviking openviking-mcp`, then `python infra/openviking/seed.py`. Set OPENVIKING_ENABLED=true in .env [PRIORITY: LOW]
- [ ] Point-in-time knowledge recall: store each learning with its run date and recall only older ones, instead of skipping the knowledge base on historical runs [PRIORITY: LOW]
- [ ] Auto-detect and store "anomaly" patterns when a result deviates >2σ from history [PRIORITY: LOW]
- [ ] Knowledge quality scoring — which recalled patterns improved accuracy [PRIORITY: LOW]
- [ ] Dashboard to browse the knowledge base; periodic pruning of cases older than 2 years [PRIORITY: LOW]

### MCP data sources (Claude for Financial Advisors plugin)
- [ ] Wire `mcp_servers` into FundamentalsAgent with one licensed provider (Daloopa or S&P Global/Kensho); token via settings/env [PRIORITY: MED]
- [ ] Persist the MCP tool calls Claude made (server, tool, input) on the agent result — required before any MCP source goes live [PRIORITY: MED]
- [ ] Per-provider rate limiting / call budget for MCP tools (Claude decides when to call them, bypassing app/providers) [PRIORITY: MED]
- [ ] Morningstar MCP (fair value, moat rating) as a cross-check in MoatAgent / ValuationAgent [PRIORITY: LOW]

### LLM
- [ ] Message Batches API (−50%) for the scheduled daily run, one batch per dependency level — once the daily cost is meaningful [PRIORITY: LOW]
- [ ] Prompt caching — only pays once a system prompt (+ skills) exceeds the model's minimum cacheable prefix; today's prompts are 60–250 tokens [PRIORITY: LOW]
- [ ] Skills with data hooks (e.g. comparable_companies fetching peers) instead of text-only guidance [PRIORITY: LOW]
- [ ] More chain steps: OpenRouter `:free` models, Mistral's free tier (trains on inputs), a local Ollama [PRIORITY: LOW]
- [ ] Load model prices from config instead of `app/llm/pricing.py` [PRIORITY: LOW]
- [ ] Optional weekly eval in GitHub Actions with a key secret, posting the report as an artifact [PRIORITY: LOW]
- [ ] Optional LLM second-pass compliance review for subtler issues (cherry-picking, unbalanced framing) [PRIORITY: LOW]

### API & frontend
- [ ] `npm audit` still reports dev-only findings with no Dependabot alert (`parse5` through jsdom, `semver` 6, `ws` 8): check for a lockfile-only update [LOW]
- [ ] Hebrew explanations (T-37): store optional flags so "no data" isn't read from a detail string — `ComponentView.has_data` (insider, news) and `FactorView.has_data` [LOW]
- [ ] Hebrew explanations (T-37): sector and industry are the provider's English; use the Hebrew sector names once T-45 adds them [LOW]
- [ ] Links and summaries under 24px high outside the stock page (axe target size) [PRIORITY: LOW]
- [ ] Make the "story keeps a running score" E2E test independent of timing: it fails now and then on a loaded machine [PRIORITY: LOW]
- [ ] A saved layout of the regular stock page per stock or per sector, not one for all (T-43) [PRIORITY: LOW]
- [ ] Stock page: "who said it" reads the last 200 stored results, so an agent whose newest row is older drops out [PRIORITY: LOW]
- [ ] Stock page: "who said it" shows the placeholder words of an agent that had no data at all. The stored result holds only the empty inputs (`data_gaps`), not the full list, so the backend should say "no data" (a flag on the result, or the inventory view status) before the page can show "לא היו נתונים" [PRIORITY: MED]
- [ ] Price chart: the library's logo link is a small touch target [PRIORITY: LOW]
- [ ] Stock page: show filing news for a stock that was never analysed [PRIORITY: LOW]
- [ ] An alert when a call changes or an assumption breaks (T-39, T-46), instead of opening the site to find out [PRIORITY: LOW]
- [ ] Home page: show that a run is in progress; `job_runs` holds it for manual runs too after T-73 [PRIORITY: LOW]
- [ ] `scripts.run_pipeline` and `scripts.verify` start a run without taking the pipeline lock, so they can overlap the daily run [PRIORITY: MED]
- [ ] A command-line run stopped by `SIGTERM` (not Ctrl-C) records no end: its `manual_pipeline` row stays `running` and reads as interrupted after 4 hours [PRIORITY: LOW]
- [ ] Home page: a 60-day price line per stock, from a stored series and not from the provider (DESIGN 3.2, T-56) [PRIORITY: LOW]
- [ ] Try stratgen-skill in an isolated throwaway project, for timing rules on long-history symbols only: `docs/plans/verification-lab.md` [PRIORITY: LOW]
- [ ] Real login (OIDC / NextAuth) instead of Basic auth once there is more than one user [PRIORITY: MED]
- [ ] Scoped API keys (read-only vs. can trigger runs) and per-key rate limiting [PRIORITY: LOW]
- [ ] Endpoint / report listing recommendations that were flagged or failed compliance [PRIORITY: LOW]
- [ ] Show the scheduled jobs and their next runs on the dashboard (`GET /api/v1/schedules`) [PRIORITY: LOW]
- [ ] Agents page from GET /api/v1/agents (dependency graph + weights) [PRIORITY: LOW]
- [ ] Expose the BUY / SELL thresholds through the API instead of mirroring them in `frontend/src/lib/scoring.ts` [PRIORITY: LOW]
- [ ] Panels for the remaining agents' own metrics (moat, institutional, financial history, market scanner) [PRIORITY: LOW]
- [ ] Cursor pagination for /runs and /symbols/{symbol}/results [PRIORITY: LOW]
- [ ] Watchlist groups / tags and per-group runs [PRIORITY: LOW]
- [ ] Story: name the analysts not weighted in the score in the opening [PRIORITY: LOW]
- [ ] Price chart: weekly bars over 1Y, intraday for 1D/5D [PRIORITY: LOW]
- [ ] Light mode: Console's "paper" colourway behind `prefers-color-scheme` [PRIORITY: LOW]
- [ ] Mobile: stack the `/track-record` calibration table per agent (scrolls sideways at 390px); popover instead of tooltip for the compliance marker on touch [PRIORITY: LOW]
- [ ] Move the watchlist and recommendation card onto the shared query states [PRIORITY: LOW]
- [ ] Run Hallmark's rendered sloplint (`--render --url`) in CI (needs puppeteer-core + Chrome) [PRIORITY: LOW]
- [ ] Redis task queue (Celery or ARQ) if APScheduler proves insufficient [PRIORITY: LOW]
- [ ] Stock page: the employees figure of DESIGN 2.3, once `/explanations` returns it [PRIORITY: LOW]
- [ ] Draw the call without gain/loss colour outside the stock page too: watchlist badge, the extended page's recommendation card, story (DESIGN decision 5) [PRIORITY: LOW]
- [ ] Extended page charts: a bar's year and figure show only on mouse hover (native `title`); a readout that also works by touch and keyboard would spare opening the table [PRIORITY: LOW]
- [ ] Price chart: `role="img"` with first and last value, and the prices as a table in a disclosure (DESIGN 8); a lighter chart without volume and RSI on the stock page [PRIORITY: LOW]
- [ ] Inventory: record at run time why an input came back empty (HTTP 402 or no data); "not in the plan" is now inferred from the configured FMP limits and only for 13F ownership [PRIORITY: LOW]
- [ ] Valuation: with statements from the Yahoo fallback and a quote-only `info`, the statement currency isn't known, so a foreign filer can still get a wrong value (a warning and null evidence show it) [MEDIUM]
- [ ] Recommendation: it isn't marked for review when the valuation (20% of the weight) has no value, for example for reports in another currency (T-72), because the valuation's `data_gaps` is empty [MEDIUM]
- [ ] Valuation: a listing quoted in minor units with statements in the major unit (GBp and GBP, ILA and ILS) gets no value under the exact currency match; a fixed factor of 100 would value it [MEDIUM]
- [ ] Data inventory: the empty valuation blocks of a company that reports in another currency read "reason unknown" [LOW]
- [ ] Data inventory: give reasons for "nothing to review yet" (outcome_review) and "the model was unavailable" (market scan); both now read "reason unknown" [LOW]
- [ ] Data inventory: the status of `recommendation.*` is judged by the analysts' latest rows, not by the ones the recommendation used [LOW]
- [ ] Data inventory: a 0 in `moat.intangibles` from a Yahoo balance row without a goodwill figure counts as present [LOW]
- [ ] Frontend: remove the npm `overrides` for `glob` and `test-exclude > minimatch` once jest and test-exclude move [LOW]
- [ ] Frontend: validate the `symbol` route parameter on the three stock pages, with `notFound()` otherwise [LOW]
- [ ] Sentiment: serve the insider / news weights (30% / 70%) with the result, so the extended page can show them as the old details page did; they are not in the frontend because it holds no business figures [LOW]

## Done
- [x] Alembic migrations; Dockerfiles (API / worker / migrations / Next standalone), full Compose stack + CI smoke test
- [x] CI (GitHub Actions): lint, format, bandit, pip-audit / npm audit, pytest on SQLite + PostgreSQL, migration check, Jest, Playwright; Dependabot weekly
- [x] OpenTelemetry traces, metrics and logs; `observability` compose profile with Grafana + dashboard; structured JSON logging with secret scrubbing
- [x] `/health` with DB connectivity + scheduler state; scheduler in a dedicated worker; scheduled jobs off by default (`SCHEDULER_ENABLED`), one jobs table
- [x] Preflight and manual run CLI; first real pipeline runs (AAPL, MSFT, free chain, $0) — the latest 2026-10-27: 14/14 agents, 0 fallbacks, BUY 70%
- [x] Authentication: X-API-Key (fail-closed in production), dashboard Basic auth, server-side key proxy with CSRF checks; one manual run at a time (409)
- [x] Providers: TTL cache, FMP daily budget, FMP `/stable/`, Yahoo chart fallback (history, quote, adjusted closes for settlement), FMP fill of `info` fundamentals, EDGAR entity decoding
- [x] Funds (ETFs) run only the market agents (`company_only=True`, `isEtf` / `quoteType`)
- [x] Agent contracts: data gaps, no-data confidence cap, invariants, prompt snapshots, golden scenarios; risk cap enforced in code (non-bearish → HOLD ≤55%)
- [x] Compliance review on every agent's reasoning, markers and tooltips in the frontend
- [x] Valuation from the company's own numbers: revenue-history growth, CAPM discount rate, owner earnings, no double haircut, reverse DCF
- [x] Outcome settlement (phases 1–4): `decision_outcomes`, the outcome_review lessons, track record API / page / card, outcome evals
- [x] Backtest A (`scripts.backtest_weights`) and the point-in-time guard for historical runs (`run_pipeline --date`)
- [x] LLM: profiles, skills, OpenAI-compatible providers, free-tier chain with quotas, provider visibility, the `llm_calls` ledger, eval harness, 10-K excerpts (−31% input tokens), `anthropic` SDK 2.3.0
- [x] Frontend: Next.js 16 dashboard with OpenAPI-checked Zod types, watchlist management (drag-to-reorder, mobile menu), symbol detail, analysis story, Hallmark "Console" design system
- [x] Dependencies: split requirements, fastapi 0.162 / starlette 1.10, yfinance 1.7, SQLAlchemy 2.1.6, pandas 3.1, Jest 30, Tailwind 4, TypeScript 6, ESLint 10
