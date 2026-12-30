# ADR-0002: Reads and records for the home page and the sectors

| Field | Value |
|---|---|
| Status | Proposed (T-44, T-45); accepted when merged |
| Date | 2026-12-29 |
| Unblocks | T-55 to T-75 |
| Extends | [ADR-0001](0001-information-site-data.md). Section 5 answers what its section 3 left open. Nothing in ADR-0001 is replaced |

## Context
Same frame as ADR-0001: one user, one Docker Compose host, PostgreSQL in production and in-memory SQLite in most tests, a public repo. At
most 50 watched stocks and 12 agents, so a list-wide read touches at most 600 result rows. No new dependency or service, no extra model
call, no amount and no mark of a holding. Code was read at `3327ff0`; production data was not read.

| # | Question | Decision |
|---|---|---|
| 1 | Home page data | One new read, `GET /api/v1/home` |
| 2 | A stored summary per run | Yes, as a row in the existing `job_runs`. No new table |
| 3 | The next report date | Refreshed when the `earnings` result is reused, from rows that are already cached |
| 4 | Reading a group of stocks | `GET /api/v1/comparison` for cells, `GET /api/v1/sectors/{sector}` for the summary |
| 5 | A correction whose stock left the list | It stays in the table and is not served until the stock returns |
| 6 | The label and the multiple of the valuation | Stored as optional evidence |
| 7 | Statements in another currency than the market cap | Detected, and the valuation gives no figure. Not converted |

**FMP calls added per day: 0. Migrations: one, `0014` (section 5).**

## 1. The home page: one new read
`GET /api/v1/home` returns everything the page shows. It reads stored rows only: no provider, no model.

```
{"as_of": "2026-12-29", "disclaimer": "...",
 "run": {"state": "partial", "reason": null, "run_date": "2026-12-28", "affected": 1},
 "changes": {"call": 0, "figures": 1, "none": 0, "not_updated": 0, "first": 0, "not_comparable": 0, "fund": 1},
 "stocks": [
  {"symbol": "AAPL", "name": "Apple Inc.", "state": "company", "readable": true,
   "action": "HOLD", "score": 8.4, "confidence": 62, "code": "rule",
   "data_date": "2026-12-28", "sessions_since": 1,
   "line": {"id": "home.pulls", "agent": "recommendation", "data_date": "2026-12-28", "tone": "neutral",
            "text": "הכי מוסיף לציון: סוכן היתרון התחרותי, {up}. הכי מוריד: סוכן הערכת השווי, {down}.",
            "figures": [{"key": "up", "value": 11.2, "display": "+11.2"}, {"key": "down", "value": -9.0, "display": "-9.0"}]},
   "next_report": {"date": "2027-01-28", "days_left": 30, "read_on": "2026-12-28", "missing": null},
   "day_change": {"pct": -0.6, "date": "2026-12-28"},
   "change": {"kind": "figures", "before": {"date": "2026-12-24", "action": "HOLD", "score": 14.1, "confidence": 66},
              "after": {"date": "2026-12-28", "action": "HOLD", "score": 8.4, "confidence": 62}, "reasons": ["<Sentence>"]},
   "weak": [], "new_claims": [], "claims_due": 1},
  {"symbol": "SPY", "name": null, "state": "fund", "readable": true, "action": null, "score": null, "...": "..."}]}
```

(Invented figures. The `line` text shows the shape; T-55 sets the wording.)

- **Each card adds its own part:** T-55 `as_of`, `disclaimer` and a row up to `day_change`; T-57 `change` and `changes`; T-59 `run`; T-60
  `weak`; T-61 `new_claims` and `claims_due`. Fields are only added, so the cards don't wait for each other's schema.
- **State:** `no_analysis`, `fund`, `no_call`, `company`, by the rule in T-55. One function decides it, and section 4 uses it too.
  `readable: false` marks a stock whose stored data is malformed; its other fields are null.
- **`next_report`** is null for a fund. Without a date, `missing` is `unknown` or `passed`. `read_on` is the day of section 3.
- **`change.kind`,** first match wins: `fund`, `not_comparable` (no call on the latest date, or an unreadable row), `not_updated`, `first`,
  `call`, `figures`, `none`. Every stock has exactly one, so `changes` adds up to the list.
- **Isolation.** A failure in one stock costs that stock; a failure in one part (`run`, claims) makes that part `null`, meaning "unknown",
  never "fine". Only an unreachable database fails the request. Failures are logged; the response never carries error text.
- **Queries.** Two new list-wide methods in `AgentResultRepository`: the latest row for many symbols and agents, and the two newest
  recommendations per symbol (`ROW_NUMBER() OVER (PARTITION BY symbol ...)`, which PostgreSQL and SQLite both have). The existing unique
  index on agent, symbol and date fits both; T-55 checks the plan on Postgres and adds no index without evidence.
- **`GET /symbols`** stays unchanged until T-56 moves its only consumer (`watchlist-table.tsx`), and T-56 then removes it. One malformed
  row fails that whole list today, and the new read ends that.

**Rejected:** more fields on `GET /symbols` (its model is the full recommendation with reasoning and breakdown, for every stock, and it
validates strictly); one endpoint per section (four requests and four loading states for one page, and "latest" could differ between
them if a run writes in between); the browser calling `/explanations` per stock (50 requests).
**Reopen when:** the response takes over 2 seconds with 50 stocks on the local stack. Not measured yet; T-55 measures it.

## 2. A stored record per pipeline run
`job_runs` already records scheduled runs: start, end, status and counts. Manual runs record nothing, and a crash is only logged
(`PipelineLauncher._finished`).

- **What changes (T-73):** a run started from the API, `scripts.run_pipeline` or `scripts.verify` goes through the existing `JobRecorder` under
  `job_id = "manual_pipeline"`. Same table, no migration, no backfill.
- **A run that ends badly.** An exception is `failed`, as today. A cancelled run (the API shuts down) is recorded as `failed` too:
  `JobRecorder` catches `Exception` only, and `CancelledError` isn't one. A killed process can record nothing, so its row stays
  `running`; a reader treats a row that is `running` for more than 4 hours as interrupted.
- **Not recorded:** a run refused with 409, which never started; a run of a past date (`--date`), which must not look like today's.
- **Reading it (T-59).** `run.state` comes from `job_runs` (`daily_pipeline`, `manual_pipeline`) and `agent_runs`, by the order in T-59.
  `run.reason` is one of `not_started`, `crashed`, `interrupted`, `all_agents_failed`, or null. `affected` is null when it can't be known.
  `detail` and `error` hold exception text and stay out of the response.
- **`/health` doesn't change:** it judges only the jobs in `jobs()`.

**Rejected:** a `pipeline_runs` table (a second record of what `job_runs` has, a migration, and two places to keep right); reading
`agent_runs` alone, the product manager's default (a run that died before its first agent leaves nothing there, which is the very case
asked about). **Reopen when:** the page needs progress inside a run, or something must join a run to its agents (`pipeline_run_id` is only
in the text of `detail`).

## 3. The next report date
The runner asks every day whether a new report came out before it reuses the `earnings` result. The rows that answer it
(`FmpClient.get_earnings_surprises`, cached for 6 hours) also hold the next scheduled report, and nothing reads that part.

- **What changes (T-74):** an agent gets an optional step that runs when its result is reused; the default changes nothing. `EarningsAgent`
  takes the next date from those rows (`scheduled_report`) and writes it to the copy, with a new optional field `next_earnings_read_on`.
- **Only the date changes.** Signal, confidence, reasoning and `reused_from` stay, and no claim is written, so the result still says when it
  was judged. No agent's prompt reads `next_earnings` of a stored result.
- **No news is not news.** When the read fails or holds no upcoming row, the copy keeps the date and the read day it had. The page then
  shows an old read day, or a date that has passed as unknown.
- **Read day:** `next_earnings_read_on` when present, else the result's data date. `now.next_report` and `change_mind.report` show it as
  their date.
- **Point in time:** a run of a past date never reuses, so it never reaches this step.
- **Calls:** 0. The same rows were read moments earlier in the same run. If that read failed, the step may repeat it once per stock.

**Rejected:** running the agent daily (a model call per stock per day for one date); a table of report dates (one more thing to keep in
step, for one field); FMP's `earnings-calendar` (one call for all stocks, but whether the free plan has it isn't verified, and the rows
above are enough); reading it when the page loads (a provider call behind a page view).
**Reopen when:** the earnings rows stop carrying an upcoming report for a watched company.

## 4. Reading a group of stocks
**Cells:** `GET /api/v1/comparison?symbols=AAPL&symbols=JPM`. The sector page and the comparison both use it.

```
{"as_of": "2026-12-29", "disclaimer": "...", "not_watched": [],
 "stocks": [
  {"symbol": "JPM", "name": "JPMorgan Chase & Co.", "state": "company", "readable": true,
   "action": "BUY", "score": 13.0, "data_date": "2026-12-28",
   "next_report": {"date": "2027-01-14", "days_left": 16, "read_on": "2026-12-28", "missing": null},
   "cells": [
    {"question": "business", "applies": true, "figure": null,
     "sentence": {"id": "business.gross_margin", "agent": "moat", "data_date": "2026-12-10", "tone": "no_data",
                  "text": "<the sentence of /explanations>", "figures": []}},
    {"question": "now", "applies": true, "figure": "gap",
     "sentence": {"id": "now.price_vs_average", "agent": "market_scanner", "data_date": "2026-12-28", "tone": "neutral",
                  "text": "המחיר מעל הממוצע של 20 ימי המסחר האחרונים. הפער הוא {gap}.",
                  "figures": [{"key": "gap", "value": 0.021, "display": "+2.1%"}]}}]}]}
```

- **Input:** 1 to 50 symbols; order kept, a repeat counted once. None, more than 50, or a value over 20 characters is a 422. A symbol that
  isn't watched or isn't valid is listed in `not_watched`, and the others are returned.
- **Cells:** always seven, in the order of the questions (the example shows two). Each holds one `Sentence` taken by id from the output of
  `explain_symbol`, never built again, so it can't differ from the stock's own page. `figure` names the main one among its figures.
  `applies: false` with a null sentence means that the question isn't for a fund.
- **Built on T-55:** the same list-wide query, state rule and `next_report`. So T-67 waits for T-55.

**Summary:** `GET /api/v1/sectors/{sector}`, where `sector` is one of the 13 keys in T-63. An unknown key is a 404; a known sector without
stocks is an empty answer.

```
{"sector": "technology", "label": "טכנולוגיה", "companies": 3,
 "calls": {"buy": 1, "hold": 1, "sell": 0, "none": 1},
 "medians": [{"figure": "gross_margin", "n": 3, "value": 0.462, "display": "46.2%", "left_out": []},
             {"figure": "margin_of_safety", "n": 2, "value": null, "display": null,
              "left_out": [{"symbol": "AAPL", "reason": "model_unfit"}]}],
 "stands_out": [{"figure": "gross_margin", "symbols": ["MSFT"], "sentence": "<Sentence>"}],
 "reports": [{"symbol": "AAPL", "next_report": {"date": "2027-01-28", "days_left": 30, "read_on": "2026-12-28", "missing": null}}]}
```

- **Which stocks:** `GET /classifications` (ADR-0001 section 3) says where each watched stock belongs. The sector page takes its symbols
  from there and asks `/comparison` for the cells. The summary computes its members on the server by the same function.
- **Two reads, not one,** because the comparison page needs cells without a sector, and T-69 must keep its table when the summary fails.

**Rejected:** cells inside the sector read (the comparison crosses sectors, so the same cells would have two endpoints); `POST` with a list
(a read should be repeatable from an address, and the frontend proxy treats writes separately); medians computed in the browser (business
logic in the frontend, against CLAUDE.md). **Reopen when:** more than 50 stocks can be watched.

## 5. A correction whose stock left the watchlist
It stays, as the stored analyses of that stock do, and applies again when the stock returns.

- `GET /classifications` returns watched stocks only. `PUT` and `DELETE` for a stock that isn't watched are a 404, so nobody edits what the
  site doesn't show.
- **Table `symbol_classifications`:** as in ADR-0001 section 3, in **migration `0014`** (`down_revision` = `0013`, the `page_layouts` table,
  on main since #157). It only creates the table. The downgrade drops it, and the corrections with it: back up first, as "Rolling back a
  release" in `docs/deploy.md` says.

**Rejected:** deleting it together with the stock (removing by mistake would lose the user's work, and the watchlist endpoint would have to
know about classifications). **Reopen when:** the user wants to clear old corrections; a list of unwatched ones is then a small addition.

## 6. The sector label and the multiple behind a valuation
`ValuationEvidence` gets three optional fields (T-75): `sector` and `industry` as the agent read them, and `ev_ebitda_multiple`, the
multiple used (null when that method didn't run).

- JSON in an existing column: no migration. Results stored earlier read as null, meaning unknown. No figure, prompt or signal changes.
- **Why now:** the label is Yahoo's of that moment and the page may show FMP's. Once a run is over, nothing can tell which one chose the
  multiple, and M6 and M7 will ask.
- The inventory lists the fields. Telling the user that the two labels differ stays out of M5 (`FUTURE_IMPROVEMENTS.md`).

**Rejected:** rebuilding it from `market_scanner.evidence.sector` (written by another agent at another moment, and the table of multiples
itself changes with the code); a column (nothing filters by it). **Reopen when:** corrections may feed the valuation (ADR-0001 section 3).

## 7. A company that reports in another currency
**The fault.** `domain/valuation.py` compares an intrinsic value built from statements with the market cap. For a company listed in the US
that reports in another currency, the first is in that currency and the second in dollars. No backend code reads either currency.

| Statement | Status |
|---|---|
| yfinance's `info` has `currency` (the price and the market cap) and `financialCurrency` (the statements) | Verified: fields of the modules that the pinned 1.9.0 requests; live Yahoo read on 2026-12-29 (with 1.8.0). AAPL, JPM and SPY: both USD |
| The two differ for a foreign filer, while the market cap is in dollars | Verified on two large ones, reporting in TWD and in EUR |
| FMP's rows of `income-statement` and `cash-flow-statement` have `reportedCurrency`; `profile` has `currency` | Documented, [FMP docs](https://site.financialmodelingprep.com/developer/docs). Not seen in a live reply |
| Yahoo's own P/B and P/S mix the two currencies for such a company; P/E looks right | Seen on the same two |
| Whether a watched stock is such a company | **Not known:** production wasn't read |

**How large the risk is.** Our own calculation on those two companies:

| Reports in | Margin of safety today | After a rough conversion | What happens today |
|---|---|---|---|
| TWD (about 30 to the dollar) | +4,965% | about +61% | Caught by the +100% limit: neutral, no model call |
| EUR (near the dollar) | -20.6%, bearish | about -7%, neutral | **Not caught: a wrong signal that looks normal** |

The valuation weighs 20 at up to 90% confidence, so a wrong signal moves the score by up to 18 points, more than the 15 that separate a HOLD
from a call. The nearer the currency is to the dollar, the less the error shows. Companies that report in dollars are not affected. (The
conversion rates were assumed, to show the size only.)

**Decision (T-72): detect, and give no figure.**
- A pure function in `domain/valuation.py` compares every known statement currency (`financialCurrency`, and `reportedCurrency` of the rows
  used) with the currency of the market cap (`currency` of `info`, else of the profile). The match is exact, so pence (`GBp`) and pounds
  (`GBP`) also differ.
- **They differ:** no value computed from statements is stored, in the shape an empty valuation has today. A lone scenario in another
  currency beside a dollar market cap misleads as much as their average does.

| Field | Stored |
|---|---|
| `dcf` (bear, base, bull), `avg_intrinsic_value` | 0.0, which every reader already takes as "no value" |
| `ev_ebitda_value`, `earnings_power_value`, `margin_of_safety`, `implied_growth` | null |
| `signal` and `confidence`, `rule_signal` and `rule_confidence` | neutral, 0. The reasoning names both currencies; no model call, no claim |
| `market_cap`, `growth_rate`, `discount_rate`, `cash_flow_dcf_fits` | As today: one is in its own currency, the others have none |
| `evidence.cash_flow` and its source | Kept: one known currency, named by `statement_currency` beside it |

- **Statement sources that disagree** (Yahoo names one currency, FMP's row another) count as different, and then `cash_flow` and
  `statement_currency` are null too, since no single currency describes them.
- **On the page:** `price.model_unfit` says that the reports are in another currency. The extended page needs no change: with T-42 (#160)
  its statement and valuation figures carry no sign and read "במטבע הדוחות של החברה", and an empty value reads "אין נתון".
- **Unknown isn't different:** with either side missing, the valuation runs as today, the evidence holds null for that side, and a warning
  in the log says which one. Otherwise a missing field would silence every stock.
- **Known gap: the Yahoo fallback.** Its statement rows carry no currency (`providers/yahoo_statements.py`), so `financialCurrency` of `info`
  stands for them. When `info` came back with a quote only, that is missing too: the currency is unknown, and a foreign filer outside FMP's
  plan can still get a wrong valuation. The warning and the null evidence show it. Refusing a value there would also silence every dollar
  filer in that state.
- Evidence: `statement_currency` and `market_currency`, optional, no migration.
- `domain/fundamentals.py` treats P/B and P/S as missing on the same check. `to_info_fields` carries both currencies, so the FMP fill is
  checked too. P/B and P/S then stay out of the vote, the prompt and the stored result.
- **No eval report:** the change is code, not a prompt, and a dollar filer's figures and prompts are the same byte for byte. The calibration
  tests (AAPL, MSFT) and the prompt snapshots prove it. A stock that is affected can get another call, which is the point.

**Rejected:** converting now (needs a source of exchange rates, and the owner approves sources; it also needs a rule for which day's rate
fits a yearly figure); refusing every stock with an unknown currency; a list of foreign symbols in code (goes stale, and says what is
watched). **Reopen when:** the owner approves a source of rates. Yahoo's currency pairs would come through the existing `YFinanceClient`, at
0 FMP calls and one cached Yahoo read per currency per day.

## Consequences
- The home page, the sector page and the comparison share one list-wide query and one state rule; a mistake there shows on all three, so
  T-55 tests both hardest.
- Four small backend cards join: T-72 to T-75. M4 grows from 35 to 42 points. M5 goes from 36 to 35, since T-67 builds on T-55.
- `job_runs` now also holds runs that nobody scheduled. A new reader has to choose its `job_id`.
- The new reads add no new kind of access: the same `X-API-Key`, the same proxy. T-55 and T-67 are `security-relevant` for provider text
  and for a list of symbols from outside.
- Rollback: every step but `0014` is undone by deploying the older image. Older code ignores the added evidence fields and the added
  `job_id`. One cost: results refuse unknown top-level fields (`AnalysisResult`, `extra="forbid"`), so the older image can't reuse a result
  that has `next_earnings_read_on` and runs `earnings` once per stock, with its model call.
