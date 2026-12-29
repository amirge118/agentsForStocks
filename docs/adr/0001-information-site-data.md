# ADR-0001: Data decisions for the information site

| Field | Value |
|---|---|
| Status | Proposed (T-33); accepted when merged |
| Date | 2026-12-27 |
| Unblocks | T-34, T-37, T-43, T-45, T-46, T-47 |
| Replaces | The proposed schema in `docs/plans/verification-lab.md` ("Assumption records") and its open questions 1-3 |
| Extended by | [ADR-0002](0002-home-and-sector-reads.md): section 3, a correction whose stock left the watchlist. No decision here changes |

## Context
One private user, one Docker Compose host, PostgreSQL in production and in-memory SQLite in most tests, a public repo. All new tables are
additive: no stored row changes, no new dependency, no new service. As everywhere here, there are no foreign keys, and the only access rule
is the API key on `/api/v1` (`docs/ARCHITECTURE.md` 7.3).

## 1. Assumption records

**Table `claims`** (migration with T-34)

| Column | Type | Meaning |
|---|---|---|
| `id` | string PK | uuid4 |
| `symbol`, `agent`, `run_date`, `run_id`, `signal` | string, string, date, string, string | The result behind the claim. `signal` is copied because a forced rerun replaces the result |
| `claim_type`, `rule_version` | string, int | `eps_vs_consensus`, `revenue_vs_consensus`, `revenue_growth`, `debt_to_equity`, `current_ratio`, `gross_margin`. A new threshold is a new version |
| `metric`, `direction`, `threshold` | string, string (`gte` `lt` `lte`), float | The test |
| `baseline_value`, `baseline_period`, `baseline_source` | float null, date null, string (`fmp` `yahoo`) | Last reported value, the period it belongs to, who supplied it |
| `due_event`, `due_by` | string (`quarterly_report` `annual_report`), date | |
| `recorded_at` | timestamptz | |
| `status`, `status_reason` | string default `open`, string null | `open` `held` `broken` `cannot_check` |
| `actual_value`, `actual_period`, `actual_source`, `resolved_at` | null until resolved | First reported value |

- **Key:** unique (`symbol`, `agent`, `claim_type`, `run_date`). It also serves the stock page and the "latest claim" lookup by prefix. No
  other index: the table stays at a few thousand rows.
- **Written once, resolved once.** The migration adds a Postgres `BEFORE UPDATE OR DELETE` row trigger. It allows one change only: from
  `open` to a final status, touching nothing but the last two rows of the table above. Everything else raises, deletes included, and a
  `BEFORE TRUNCATE` statement trigger refuses a truncate. The
  repository offers only `add` (`ON CONFLICT DO NOTHING`) and `resolve` (`UPDATE ... WHERE id = ? AND status = 'open'`; 0 rows means already
  resolved). SQLite tests cover the repository; a `TEST_POSTGRES_URL` test in CI covers the trigger (not tried yet; T-34 proves it). It
  guards against bugs, not against the DB owner.
- **Where it is written.** In `AgentRunner._execute`, after the result's `session.commit()` and outside its session block, in a new session
  with its own `try/except` (the `_record` pattern). An error is logged with symbol and run id and counted; the outcome stays `completed`.
  Agents declare claims as pure functions of `(data, result, consensus)`, beside their `invariants`.
- **Not written:** on `reused` or `skipped`; when `as_of` is set (a past date must never create a live claim); when the result has
  `needs_review`; when an input is missing, with the reason logged. An annual claim is also refused when the earnings rows hold an actual
  dated after the next fiscal year end and up to `run_date`, or when no earnings rows came back (a failed read returns none too):
  statements lag the announcement, and a claim can't be corrected.
- **Reruns.** The first claim of a day stands, also under `--force`. A claim equal to the latest open one (same symbol, agent, type,
  version, direction, threshold to 6 decimals, and `baseline_period`, null equal to null) is not repeated; without this the daily
  valuation agent would write about 250 identical rows a year per symbol. Why the period and not `due_by`: the same figure expected of the
  next report is a new claim, while a rescheduled report moves `due_by` and is not.
- **Consensus known that day.** EPS and revenue both come from one row of `FmpClient.get_earnings_surprises`: the nearest row with no
  actual, dated **after** `run_date`. A row dated today is refused, since the report may already be out. The reader is injected like
  `reported` in `container.py`; it is cached for 6 hours and the same pipeline run already uses it, so a normal run adds no call. Two
  corrections to the plan:
  - T-50's evidence can't supply it: `growth.evidence.estimates` is per **fiscal year**, and `earnings.evidence.quarters` holds only
    reported quarters.
  - Yahoo's stand-in rows have no revenue estimate, so symbols outside FMP's plan get an EPS claim and no revenue claim.
- **Like against like.** Yahoo's rows get a `source` key (in memory only). An actual from another source than `baseline_source` is
  `cannot_check`, because EPS bases differ. The two `risk` claims are written only when the figure came from the annual `ratios` row, not
  from Yahoo's `info`, which may be a quarter's.
- **Due date.** Quarterly: the date in the consensus row. Annual: end of the last fiscal year + 1 year + 90 days (`REPORTING_LAG`).
- **Resolution (T-46).** A separate `ClaimResolver` that `run_daily_pipeline` calls right after `settler.settle()`, in its own `try/except`.
  Quarterly: the first row with an actual dated after `run_date`. Annual: the first fiscal year after `baseline_period`. It asks for
  statements only for symbols with a claim that a new report can resolve; the agents read the same rows minutes later from the cache.
  `cannot_check` 45 days after `due_by`, or on a stock split in between. Claims of one type resolved by the same `actual_period` form one
  group: the first counts, the rest are revisions.

**Rejected:** claims inside `result_json` (a rerun overwrites them); the same transaction as the result, or a savepoint (a claim failure
could roll back the result); two tables, claim and resolution, both insert-only (needs a join everywhere, and still a trigger against
edits); a second trigger for SQLite (a copy that can drift from the real one).
**Reopen when:** the model proposes claims, or a second process writes them.

**Known gap.** `earnings`, `growth` and `moat` reuse a result for up to 90 days, so after T-34 ships they write nothing until they really
run. One forced run per symbol **after T-34 is deployed** and before the first January report is needed. The forced run already planned for
T-50 can serve both if it waits for T-34.

## 2. Saved layout of the regular stock page
- **Table `page_layouts`:** `page` string PK (`stock`), `blocks` JSON (ordered list of block ids), `updated_at`. No row means the default,
  which lives in code. Each block belongs to one question in the inventory (T-40), so one flat list gives the order inside every question.
- **API:** `GET /api/v1/layouts/stock` → `{blocks, is_default}`; `PUT` `{blocks}` replaces the whole list (last write wins); `DELETE` → 204,
  back to the default.
- **Block ids:** `<agent>.<name>` in snake case, e.g. `valuation.margin_of_safety`, defined once in the backend inventory. An id is never
  reused; a rename adds an old → new entry in code.
- **Unknown ids:** a write with an unknown, duplicate or not-stored block, or more than 100 ids, is a 422. On read an unknown id is skipped
  with a warning and stays in the row until the next save, so a rollback loses nothing.

**Rejected:** `localStorage` (T-43 needs it in another browser); a row per block (reordering rewrites them all anyway); a general settings
table (nothing else needs one). **Reopen when:** there is a second user or a layout per stock.

## 3. Sectors and niches
- **Table `symbol_classifications`:** `symbol` string(10) PK, `sector` string(32) null, `niche` string(40) null, `updated_at`. It holds the
  user's corrections only. Null sector means "the provider's".
- **Standard sectors:** the 11 names that Yahoo and FMP already share and that `_SECTOR_EV_EBITDA` uses, as snake-case keys
  (`financial_services`), with Hebrew labels in the backend. `fund` and `unclassified` are derived, never stored.
- **The provider's label** stays in the stored `broad_analysis` result and isn't copied. The API returns both: `{sector, niche,
  provider_sector, provider_industry, corrected}`.
- **API:** `GET /api/v1/classifications`; `PUT` and `DELETE /api/v1/symbols/{symbol}/classification`. `niche` is free text: trimmed, one
  line, no control characters, shown as plain text, never put in a prompt or a log.
- **Display only.** No agent, provider or `domain/valuation.py` code may read this table; a test checks that a correction leaves
  `cash_flow_dcf_fits` and the multiple unchanged. Reruns of a past date therefore stay reproducible. Sector pages apply today's
  classification to all history, and say so.
- **Privacy:** the mapping lives only in the DB. No seed in a migration, no file in the repo; tests use AAPL and JPM.

**Rejected:** a YAML file (publishes the user's list); overwriting the provider's label (a new run undoes it and the source is lost); GICS
names (they match neither provider); a niche table (one user, a rename is one statement).
**Reopen when:** an eval supports feeding corrections to the valuation. They then need a `valid_from` date.

## 4. A free source of quarterly statements
**Yes: SEC EDGAR `companyfacts`, at 0 FMP calls.** Not in F1: version 1 claims stay as planned, and quarterly growth, margin and debt claims
come with T-46 under new claim types, through the existing `EdgarClient` and `HttpClient`.

| Statement | Status |
|---|---|
| No key; covers 10-Q and 10-K; usually updated within a minute of a filing | Verified, [SEC API page](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) |
| At most 10 requests per second, with a declared User-Agent (we already do both) | Verified, [SEC webmaster FAQ](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| Each fact has `start`, `end`, `form`, `filed`, so "known on that day" can be answered | Verified on AAPL `GrossProfit` |
| No separate fourth quarter: Q4 = full year minus nine months. The `frame` label is a calendar quarter, not the fiscal one | Verified on AAPL |
| Not every company reports every concept: JPM has no `GrossProfit` (404) | Verified |
| FMP's free plan gives annual statements only | **Not verified:** FMP's own pages refused the request (403); search results say so |
| Response size, tag coverage for the watchlist, foreign filers | **Not checked.** Measure in T-46 before committing to claim types |

Budget: about 12 FMP calls per symbol allow 20 symbols a day; three quarterly endpoints would make it 15, so 16 symbols. EDGAR has no
consensus and its EPS is GAAP, so EPS and revenue against consensus always resolve from the earnings rows.

**Rejected:** FMP quarterly (likely paid, and costs budget); Yahoo quarterly statements (no filing date, refused on some hosts). **Reopen
when:** T-46 finds that EDGAR covers less than half of the metrics it needs.

## 5. Registrations and the locked holdout
- **Registration:** a file, `docs/experiments/NNNN-slug.json`, merged before any result exists: hypothesis, full configuration, horizon,
  metric, pass and fail rules, start and end dates. No symbols. Git gives the public timestamp.
- **Table `experiments`:** `id` (the file's slug) PK, `spec` JSON, `spec_sha256`, `registered_at`, `holdout_start`, `holdout_end`, `status`
  (`running` `passed` `failed` `not_enough_evidence`), `opened_at` null, `result` JSON null.
- **Opened once.** One command, one transaction: lock the row where `opened_at IS NULL` (`SELECT ... FOR UPDATE`), compute, write
  `opened_at`, `result` and `status` in one `UPDATE`, commit, and only then print. A second opening finds no row and is refused; the stored
  result can be read again. A crash rolls back and shows nothing. It also refuses before `holdout_end` and when the file's hash differs. The
  trigger pattern of section 1 forbids deletes and any other change.
- **While it runs,** the CLI and API return only the number of calls. `backtest_weights` leaves out decisions from `holdout_start` on. The
  system page must not show the paired comparison that a running registration tests; otherwise "rule against model" (T-46) would leak the
  first planned holdout day by day.
- **Daily results** are computed at opening from the stored agent results. A table for shadow calls is added only with the first
  registration of a prompt or model, whose output can't be recomputed later.

**Rejected:** DB only (no outside proof that the rule came first); files only (nothing stops a second look); encrypting the holdout (the
owner holds the key). A determined owner can still query the DB; this stops habit and agents.
**Reopen when:** a prompt or model experiment is registered.

## 6. Hebrew sentences are built in the backend
Pure functions in `backend/app/domain/explanations/` turn stored results into sentences **when read**, so old results get them and a wording
fix needs no rerun. They are never stored in `result_json` and never reach a prompt. The frontend keeps only interface labels and the
glossary (T-36). Contract for T-37 and T-38:

```
GET /api/v1/symbols/{symbol}/explanations      404: no analysis yet
{symbol, run_date, call: Sentence, disclaimer, questions: [{id, sentences: [Sentence]}]}      // always 7, in PRD order
Sentence {id: "business.gross_margin", agent: string|null, data_date: date|null, tone: "good"|"bad"|"neutral"|"no_data",
          text: "שיעור הרווח הגולמי הממוצע הוא {margin}, רמה גבוהה",
          figures: [{key: "margin", value: 0.46, display: "46.0%"}]}      // value: number, string or null
```

- `text` is plain text with `{key}` slots, each with exactly one figure. The frontend fills them in one pass and wraps each `display` in
  `<bdi dir="ltr">`; this keeps `-9.8%` and symbols in order without invisible marks. No HTML. A provider's text (company name, industry)
  enters only as a figure, already sanitized.
- A figure may carry `unit`, only when the unit is Hebrew words ("טריליון דולר"): `display` is then the number alone, and a figure shown
  outside its sentence puts `unit` after it, outside the `<bdi>`. `%` and `$` stay in `display`.
- Question ids: `company`, `business`, `growth`, `price`, `risk`, `now`, `change_mind`. T-39 returns the same `Sentence`.
- `/recommendation` keeps T-30's reason code. Its Hebrew text is a `Sentence` with a `call.` id, in the `call` field beside `questions`.

**Rejected:** frontend templates by code (thresholds and business logic in two places, against CLAUDE.md); storing the text with the result
(stale wording). **Reopen when:** a second language is needed, or T-48 adds model-written text.
