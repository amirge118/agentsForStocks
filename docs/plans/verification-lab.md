# Plan: verification lab (is the system right, and for the right reason?)
Status: proposed 2026-12-26, not started. Milestones F1, M6 and M7 in `docs/ROADMAP.md`; items T-34, T-46, T-47.
Builds on `docs/plans/outcome-settlement.md` and `docs/plans/backtest.md`.
Idea source: [stratgen-skill](https://github.com/Jake0303/stratgen-skill) (MIT, v0.14.4). Its code was read, never run.

## Decision
Take the **method**, not the tool. stratgen tests technical trading rules, mainly on futures. It reads no
fundamentals, filings, news or valuation, so it cannot improve what we think about a company.

| stratgen | Here | Why |
|---|---|---|
| Rules written before the test | Take | Stops us from choosing the rule that fits the past |
| One-way gates, no re-tuning after a result | Take | A holdout seen twice is training data |
| Blind holdout, used once | Take, forward in time | Everything until today has already been looked at |
| 1,000-run Monte Carlo on trades | Take, as a block bootstrap on our calls | Our calls overlap and move together, so they can't be shuffled one by one |
| 1-2y backtest, then 6-8y walk-forward | Don't take | Our calls start 2026-11-03; many younger companies lack 6.5-8.5 years of bars |
| Engine, MCP server, Cloud Pro | Don't take | Futures defaults (2 ticks, $4 per round trip), dividends ignored, another dependency; Cloud Pro must not be used |

## What exists and what is wrong with it
- `decision_outcomes`: forward return and alpha at 5 / 20 / 60 sessions, the base of everything here. No 60-session outcome has settled yet.
- `domain/outcomes.py`: `is_hit`, `captured_alpha`, `decisions` (counts signal changes). Hit rates still count every daily row.
- `scripts.backtest_weights` splits days 70/30 and prints the last 30% **on every run**. After the first look that part is no holdout.
- The same split has no gap: a 20-session window decided on the last fit day ends inside the test days.
- Nothing records why a call was made in a form that can be checked. Price alone can't tell a right reason from luck.

## Statistics
- **Independent call.** Per symbol, agent and horizon, by date: count the first call, then the next call whose decision
  date is on or after the exit date of the last counted one. Everything else is listed and not counted, including a
  signal that flips inside an open window.
- **Market period.** Consecutive blocks of `horizon` sessions, starting 2026-11-03. Calls in one period share one market.
- **Minimum sample.** A percent, an average alpha or a range appears only with **30 or more independent calls over 8 or
  more market periods**. Below that: "6 right of 9 independent calls (48 daily rows)". The earliest possible dates for 8
  periods are early January 2027 (5 sessions) and about the end of June 2027 (20 sessions); 60 sessions takes about two
  years. One stock gives about 12 independent 20-session calls a year, so a stock page shows counts for years. That is
  the honest answer, not a defect.
- **Range.** Block bootstrap: resample whole market periods with all their symbols, 10,000 times, fixed seed; show the
  5th to 95th percentile beside every percent and average alpha.
- **Comparison, on the same symbols and dates:**
  1. Holding the stock: a "bullish every time" call. This is the base rate to beat; it is measured, not assumed to be 50%.
  2. Holding the index: alpha 0.
  3. The rule alone (`weighted_score`, today's thresholds) against the model's final call: does the override help?
- **Verdict** (paired difference to baseline 1): "better" when the whole range is above 0, "worse" when all below, else "can't tell yet".

## Assumption records (proposal; the architect decides the final schema in T-33)
One row per testable claim, written by code when the agent's result is stored.

| Field | Meaning |
|---|---|
| `symbol`, `agent`, `run_date` | The result the claim came from |
| `claim_type`, `rule_version` | From the list below; a changed threshold is a new version, never an edit |
| `metric`, `direction`, `threshold` | e.g. `revenue_growth_yoy`, `>=`, `0.15` |
| `baseline_value` | The value known when the claim was made |
| `due_event`, `due_by` | e.g. next quarterly report, and its expected date |
| `status`, `status_reason` | `open`, `held`, `broken`, `cannot_check` |
| `actual_value`, `source`, `resolved_at` | The first reported value, where it came from, when |

Only the last two rows may change, once, when an `open` claim is resolved. A reused result writes no new claim. When several claims
share a symbol, agent, claim type and due event, the **first** counts and later ones are shown as revisions, so
nobody gets credit for changing sides the day before a report.

**Claims in version 1** (code only, no model call; the thresholds are proposals to confirm before the first row is written):

| Agent | Claim | Written when | Due |
|---|---|---|---|
| earnings | EPS at or above the consensus known that day (bearish: below it) | bullish or bearish, consensus exists | next quarterly report |
| growth | Revenue at or above the consensus known that day (bearish: below it) | bullish or bearish, consensus exists | next quarterly report |
| valuation | Yearly revenue growth at least the growth used in the DCF, minus 5 points | the model fits the company | next annual report |
| risk | Debt/equity stays at or below 3; current ratio stays at or above 1.0 (two claims) | not bearish, value on the healthy side | next annual report |
| moat | Gross margin at least the five-year average, minus 2 points | bullish | next annual report |

Annual claims resolve once a year. A free source of quarterly statements would speed them up (question 2 below).

**Resolution.** In the nightly settlement step, after prices. The value must match the metric's own definition and
period. `cannot_check` when nothing is reported within 45 days after `due_by`, or the unit or period doesn't match; the
reason is shown. A missing value is never read as broken.

**Reason against price**, for calls that have both:

| | Price went our way | Price didn't |
|---|---|---|
| Assumption held | Right, for the reason given | Right reason; the price disagreed |
| Assumption broken | Lucky | Wrong |

## What each correctness page shows
- **Stock:** a timeline of calls (action, score, confidence), the return against the index and against holding, each
  assumption with its threshold and actual value, the reason/price table as counts, and the stored lessons.
- **Sector:** the same counts by sector and niche, which agents miss most there, and how many companies the figures rest on.
- **System:** all agents and the recommendation, the three comparisons, calibration by confidence, open and settled
  counts, and the registered experiments with their results, failures included.
- **Every page:** independent calls next to daily rows, dates covered, pending count, and "can't tell yet" when it applies.

## Pre-registration and holdout
1. A change (weights, threshold, prompt, override rule) gets a registration, committed before any result is computed:
   hypothesis, exact configuration, primary horizon, metric, pass and fail rules, end date. It names no symbols: the repo is public.
2. **Fit** uses only decisions dated before the registration. All data up to now counts as fit data.
3. **Holdout** is decisions dated after the registration, up to its end date. Both configurations are computed and stored
   daily; only the number of calls is visible.
4. It is opened **once**, at the end date; a second opening is refused. Below the minimum sample: not enough evidence.
   Otherwise pass when the whole range of the paired difference against the current configuration is above 0, else fail.
5. No re-tuning after opening. A new idea is a new registration with a new holdout. At most three run at the same time.
6. A pass is a proposal to the user, with an eval report when a prompt or model changes (CLAUDE.md section 16).

`scripts.backtest_weights` changes: print only fit results by default, leave a gap of `horizon` sessions between fit and
test, count independent calls, and show a registered holdout only through its registration.

## Optional: try stratgen itself, isolated
Only for timing rules on symbols with long history. It says nothing about whether a company is good.
- **Setup:** a throwaway directory outside this repo, its own container, a pinned commit, `STRATGEN_NO_UPDATE_CHECK=1`, no
  account, no Cloud Pro, no API keys, no access to our database. Its MCP server isn't registered in any project or user config.
- **Limits:** one working day; SPY plus two companies with 10 or more years of bars (e.g. AAPL, JPM); two rules written
  down first; stock costs instead of the futures defaults; dividends added back, or both sides compared on price only.
- **Pass:** on two of three symbols, after costs, the blind holdout beats holding the same symbol, and the 5th percentile
  of the Monte Carlo range is above 0.
- **Stop:** any gate fails; setup takes over half a day; it needs an account, or a network call beyond price data; a rule
  needs a change after a result.
- **After a pass:** a registration in our own lab; nothing reaches the site directly.
- **Security-relevant:** third-party code run locally, so the security reviewer checks the pinned commit first.

## Here or a new project?
**Here** for the lab: it needs our calls, prices, assumptions and pages, and shares `domain/outcomes.py` with them. A
separate project would need a copy of the database. **A separate throwaway project** only for the optional experiment.

**Order:** T-32 (independent count), T-34 (record assumptions before the January reports), T-46 (pages: price, then
resolution, then ranges), T-47 (registration and locked holdout).

## Open questions
1. Architect: where the records and registrations live, and how "write once" is enforced.
2. Architect: is there a free quarterly source within the 250 daily FMP calls, for quarterly growth, margin and debt claims?
3. Architect: how reruns of a past date and a changed sector mapping stay reproducible.
4. User: are the version 1 thresholds reasonable? Default: use them as written.
5. User: is the isolated experiment worth a day? Default: not before M7 stands.
