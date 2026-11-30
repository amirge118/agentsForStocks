# Agent data quality work plan

**Status** Proposed delivery plan, 2026-11-16. The operator selected the existing `agent_card` report. Delivery order, diagnostic rules and storage design are recommendations.

Start with one complete path for `growth`: identify the most frequent critical gap, open an affected run by ID and tell whether to investigate source coverage, retrieval or processing. Extend the same workflow to `financial_history` and `institutional`, then to every registered agent. The pilot is diagnostic and keeps recommendation weights, thresholds, confidence limits and the risk override fixed.

## Baseline

- [Agent data sources](../agent-data-sources.md) is the starting investigation. Its November observations are historical. Reproduce the important counts over a fixed date window and state whether the denominator is symbols, fresh runs, or published results. For example, its growth estimates paragraph reports 9 of 13 symbols missing coverage, then names five with coverage. Resolve the denominator before using that figure as a target.
- [AgentRunner](../../backend/app/agents/runner.py) records executions and timings, and [agent_card](../../backend/app/ops/agent_card.py) summarizes stored gaps and outcomes. [The gap check](../../backend/app/agents/contracts.py) tests whole inputs for emptiness. A populated input can still be missing a critical field or enough observations to calculate a metric.
- [FMP and Yahoo are wired together](../../backend/app/container.py). [FMP statement calls](../../backend/app/providers/fmp.py) may return Yahoo rows. [Yahoo info](../../backend/app/providers/yfinance.py) can combine Yahoo, Yahoo Chart and FMP fields. The provider behind the method name can differ from the provider that supplied the selected data.
- The existing [improvement loop](../agent-improvement-loop.md) owns before-and-after evaluation and the [journal](../agent-journal.md) records what each experiment established. The [post-stabilisation plan](improvement-2026-11.md#3-measure-from-early-december-once-20-sessions-have-settled) governs changes to decision rules and weights.

## Business priorities and measurement

Rank a gap by the purpose of the missing evidence, the number of affected eligible runs and symbols, and the agent's role in the recommendation. Weight gives context. The `risk` override can change a decision independently of its contribution to the weighted score, so extend measurement to `risk` first after the pilot.

| Finding in `agent_card` | Next action |
| --- | --- |
| Provider repeatedly reports a plan or symbol restriction | Test whether an existing source covers the affected symbols with comparable evidence. |
| Provider returns a timeout or exhausts quota | Investigate the retrieval path and attempt history before changing source coverage. |
| Data arrives with missing fields, invalid units or an unusable period | Inspect provider normalization, the calculation or prompt selection at the point where the value was dropped or misrepresented. |
| Commentary arrives through a substitute source | Record the evidence it supplies and the original evidence type still missing. Decide whether that difference matters for the agent's job. |

The first measure is the share of eligible fresh runs with a missing or partial critical input, shown as a count and denominator by input and reason. For input eligibility use the agent's applicable symbol and period rules. For example, company-only inputs are inapplicable to funds. The default summary uses the latest fresh successful attempt per agent, symbol and market date among instrumented runs in the selected window. Show failed, reused, skipped and uninstrumented runs separately. State any sampling limit and count affected symbols. Coverage is unknown when there is no eligible sample. For before-and-after comparisons use the same symbols, periods and eligibility rules.

Assess evidence quality through coverage, freshness, validity of dates and units, and traceable provenance. A verified filing gives traceability to a company's account of its results. Agreement requires comparing equivalent values from independent underlying sources. Model confidence and outcome performance remain visible as separate signals. Revisit any automatic response to thin evidence, such as reducing an agent's contribution, when a recurring gap has a demonstrable effect on decisions and there is enough outcome evidence to test the change.

## What the operator sees

Select an agent, symbol and run. Show one line per named input, with its actual provider and evidence type, requested period or expected fields, how much arrived, how much passed validation, and what reached a calculation or prompt. Use rows, periods, fields or characters as appropriate. Report a prompt-bound count only where the agent knows what it included. Label a reused judgement or a rule-only path using the existing LLM bookkeeping. Show the observation or filing date when available, alongside retrieval time. Mark freshness as unknown when the source date is missing.

An illustrative `growth` run could show three income periods received and two year-over-year changes calculated, a provider coverage refusal for forward estimates, and one SEC 8-K earnings release with 5,000 characters included in the prompt. The summary shows the forward estimate gap and links it to the affected run IDs.

## Proposed capture and storage

1. **At the provider boundary.** Capture a bounded identifier for the dataset and logical request outcome at the point where an empty response, a plan restriction, a symbol restriction, a quota, an error or invalid data can still be distinguished. Add a finer reason when there is evidence for it. Keep the selected evidence's actual provider and known source date through cache hits and fallback. For merged data, attribute only the fields the agent tracks to the provider whose values won the merge. For a 402 remembered by the provider, record the known restriction and that an external request was skipped.
2. **At the agent boundary.** Define critical inputs in the agent that understands their semantics. Count accepted quantities after selection and point-in-time filtering. Record the critical evidence used in code or in the prompt where it is actually selected, including whether an excerpt was truncated. Shared fetches can supply multiple agents. Count consumption per agent, and let existing provider accounting own external request counts.
3. **At persistence.** Prefer a small versioned metadata field on `agent_runs`, keyed by the existing `run_id`. `agent_results` points to the current run and is overwritten on a same-day rerun. Preserve each attempt's metadata in its own run row. A reused run references the immediate source run by ID and the original run's market date when available, and records any refresh checks separately from evidence acquisition. A skipped run has no new evidence. A failed run can carry partial observations with its failure status. Surface missing audit metadata as unknown, including older rows and a result whose audit write failed. Capture failures should leave the existing result path available.
4. **At read time.** Extend the existing `agent_card` report through `build_card`. Keep the existing agent and date-window entry points, and add a way to inspect a run ID that belongs to the selected agent. Report reads use stored metadata and make zero provider or model calls.

Existing timers and provider counters locate bottlenecks. Attribution of cached and merged data requires evidence at the point of selection. A normalized table of observations would support cross-agent queries if query volume or storage size grows. A run-scoped summary reuses the existing run queries and requires one field for the pilot.

Source text and provider errors are untrusted. Store allowlisted source identifiers, date or filing identifiers, counts and reason codes. Test that a secret marker embedded in a provider payload or error stays out of the new metadata and report. Use existing database access for the CLI. Respect the existing historical-run limits for evidence whose availability at the cutoff cannot be established.

## Delivery and exit evidence

### 1. Deliver the `growth` path in `agent_card`

- Recompute the November estimates counts over a fixed date window from existing records where available. Separate counts of symbols, fresh runs and published results. For the pilot, use one covered symbol and one with a known gap where the baseline supports that choice. Use deterministic fixtures for acceptance, including if historical data is unavailable.
- Track forward estimate periods with a valid revenue or EPS figure, analyst counts when reported, annual income periods and computed year-over-year changes, and the type and length of management commentary used. Show received, usable and included counts. Label an estimate period with only one of revenue or EPS as partial field coverage.
- Run the covered fixture and three gap fixtures through the runner, persistence and `agent_card`: a provider restriction with an SEC substitute for commentary, a timeout, and a populated estimate row missing usable values. The report must distinguish all three. A covered run must identify the actual provider and agree with the fixture on how many estimate periods reached the prompt.

**Exit evidence.** The existing `python -m scripts.agent_card growth --days 14` entry point shows the most frequent critical gap, its count and denominator, affected symbols and a run ID. Looking up that run explains the source and gap reason in one report. Verify fresh and cached attribution, a force rerun, result or judgement reuse, a skip, a failed run and a legacy row. A failed attempt with partial evidence appears in diagnostics and stays outside the fresh-success denominator. A historical run excludes evidence published after its cutoff. An unrelated run ID produces a clear lookup error. Replaying the same fixtures with instrumentation keeps provider and model call counts, prompt inputs, signals and recommendation behavior identical.

Use the existing runner, provider and [agent card tests](../../backend/tests/unit/ops/test_agent_card.py) for the focused checks. If the proposed storage is selected, verify the migration on PostgreSQL with existing rows and the diagnostic behavior on the SQLite test path.

### 2. Verify and fix processing in two more agents

- **`financial_history`.** Measure usable fiscal periods by statement and the endpoint years supporting each CAGR. Capture cases with missing inputs, genuine 0% growth and nonconsecutive years. Fix uncomputable values through the domain calculation, prompt, learning guards and nullable frontend rendering. Use the actual fiscal-year interval when it can be established. Check that legacy numeric results still render.
- **`institutional`.** Measure holders with reported shares and changes separately, alongside the period and actual 13F trend coverage. A sample of ten holders with no reported changes must produce an unknown flow. Keep a reported zero usable and disclose the observed coverage of partial samples across comparable periods.

**Exit evidence.** For each agent, show one failing case from the baseline fixture and the corrected run report, calculation and displayed result. Check normalized units and field attribution for mixed-source data, and verify that concurrent runs consuming cached data each retain the correct source while request accounting reflects actual network traffic. Update prompt snapshots and compare baseline and revised evals when prompts change. Log each change and its evidence in the existing journal.

### 3. Test existing sources against measured gaps

- Test whether Yahoo can supply usable forward estimates for the `growth` symbols with missing FMP coverage. For `institutional`, check whether the candidate provides dated and comparable observations beyond the Yahoo data already available as a fallback for holder rows.
- Compare the same affected symbols and time window. Require a measurable gain in usable critical inputs, sampled accuracy and period alignment, and an eval of the revised analysis before promoting a source. Record coverage, latency and provider call counts, including when a source test shows no useful gain.

**Exit evidence.** The journal shows which critical gap the candidate covered, the change in usable coverage and the reasons for adopting or rejecting it. Start this experiment independently once the relevant gap is measured. Scope any new service or provider plan as a separate decision.

### 4. Extend coverage and evaluate decision impact

- Extend to `risk`, then `valuation`. Verify actual origin of key ratios, normalized units, fiscal periods and the portion of 10-K risk factors used. Continue to `moat`, `broad_analysis`, `earnings`, `fundamentals`, `market_scanner`, `technicals` and `sentiment` using the existing provider paths. Set usable-count rules for price bars, filings, earnings dates and headlines.
- Trace internal evidence for `outcome_review` and `recommendation`. Count distinct upstream results, lessons and settled outcomes selected as inputs. Record the run ID and reuse status of each upstream result included in the calculation or prompt. Include knowledge recall where the agent uses it and record its source type and item count.
- Use `track_report --horizon 20` for the overall settled baseline. A comparison by evidence quality needs a trustworthy join to the run that produced the evaluated signal. [The existing outcome query](../../backend/app/repositories/decision_outcomes.py) joins on symbol and decision date to the current result, which can change on a same-day rerun. Verify run attribution before including a decision in the coverage comparison and disclose the excluded count.
- Set the comparison window, symbol mix, benchmark and evidence cohorts before testing a change in decision rules. Report sample size, dates and cohort mix with hit rate or alpha. Assess concentration across symbols and dates, reused signals and coverage differences across companies. Evaluate any rule change out of sample.

**Exit evidence.** Every registered agent reports usable quantities and actual source attribution for its critical inputs. A recommendation's evidence can be followed to the exact upstream run, including after a rerun. Any proposed weighting or override change has an attributable settled comparison and a result on held-out data.

## Open verification

- The November coverage counts need to be recomputed from saved runs. Usable Yahoo fields and recency on the affected symbols need a live probe. Deterministic fixtures are sufficient to start the diagnostic path.
- Check metadata size and report latency on representative runs before committing to the storage shape for the rollout.
- Selection of any future decision rule depends on verified outcome attribution and the availability of a diverse settled sample.
