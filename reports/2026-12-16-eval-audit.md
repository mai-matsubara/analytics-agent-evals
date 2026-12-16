# Eval health audit

Run on 2026-12-16 against the published eval checklist in the Claude Code `claude-api` skill (`shared/evals/eval-audit.md`). It covers the dev cases, the runner (`evaluate.py`), both scorers (`scoring.py`, `answer_scoring.py`) and the regression gate (`gate.py`). No model was called: everything below comes from the code, the ten stored dev runs in `reports/baselines/`, and the published held-out aggregates. The held-out cases themselves were not opened.

The checklist has five groups of checks (task design, harness, metrics, grader, and whether the eval can detect the change you are after) plus guidance on reporting. Findings are listed most consequential first; sections 1 to 5 follow the checklist's order.

## Findings, most consequential first

| # | Finding | Effect on published numbers | Status |
|---|---|---|---|
| 1 | With the schema-only context the agent sees only table and column names (`context.render_schema_only`), so editing the context files cannot change its score. A hillclimb on that setting needs a separate, editable surface | None so far; it would have made the planned hillclimb measure nothing | Recorded; design for the hillclimb below |
| 2 | One run per configuration. Case-resampling intervals show which conclusions hold and which are within noise | Some comparisons are within noise (table in section 5) | **Fixed**: `aae-ci`, intervals in the gate and the README |
| 3 | API errors, timeouts and truncated responses were scored as wrong answers (`model_error`). This happened once during development: a tokenizer error in the SQL guard was scored as five model failures before it was found | None in the published runs (no error rows in any baseline) | **Fixed**: per-row `status`; unscored rows are left out of accuracy and the gate asks for a re-run |
| 4 | The model that served each call was recorded but not checked | None (all calls were served by the requested model) | **Fixed**: a mismatch marks the row `served_model_mismatch` |
| 5 | No test ran the gold result through the scorer (oracle), or a trivial agent (null baseline) | None (both behave as expected) | **Fixed**: `tests/test_audit.py` |
| 6 | Four clarify cases in total (2 dev, 2 held-out) carry the headline claim that the loop does not ask back | The claim holds when pooled (section 5) but rests on few cases | Suggestion: more clarify cases, including look-alikes that should be answered |
| 7 | q008 does not say which columns to return, which breaks the case-format rule; three top-1 cases fail strict when the agent returns the whole ranked list | Explains most strict-only failures with the full context; the answer-level score (ADR-0009) already separates them | Suggestion: reword q008 at the next baseline re-record (rewording now would make stored baselines incomparable on that case) |
| 8 | The gated variant overwrote its decision step's interpretation with a two-field summary | Lost detail in stored rows only | **Fixed** |

Everything else on the checklist was checked and found sound; the details are in the sections below.

## 1. Task design

- **Case set (tier-1 checks over all 41).** 34 answer, 3 decline_immature, 2 decline_out_of_range, 2 clarify. 25 sales and returns, 8 inventory, 8 marketing. No malformed rows (the loader rejects unknown fields). Two near-duplicate pairs are deliberate contrasts: q001 and q021 (same metric, a month with data and one without), and q004 and q011 (order-level vs. default unit-level return rate).
- **Ground truth.** The gold SQL was written for this project with an AI coding assistant, not taken from any agent run being compared. Tests check it against pinned results, against signals planted by the data generator (`test_planted_return_spike_is_the_answer`, `test_planted_full_stockouts_present`), and against the maturity rule. For this audit, nine answer cases were re-derived with independently written SQL from the metric definitions: q002, q005, q013, q017, q019, q027, q030, q033 and q037. All nine match the gold result.
- **Leakage and memory.** The data is synthetic, so nothing can be answered from memory. The agent prompts contain no case text. One context caveat uses the same example as q010 ("November is not final"). The dev cases were written alongside the context, as the reports already say; the held-out set exists to check that.
- **Both directions and baselines.** Answering what should be declined is covered by 7 `should_not_answer` cases. Declining what should be answered is covered by look-alikes such as "return rate" without a grain, "channel" in a sales question, and "last month". A constant decline scores at most 3 of 41 (7%).
- **Headroom.** The full context is saturated on dev: Haiku workflow scores 41/41. That is why the hillclimb target is the schema-only setting (section 5).
- **Case wording (finding 7).** q008 asks "which products" without naming columns. The gold result has `product_id` and `sku`, and answers giving only ids fail strict.
  - In q003, q031 and q038 the question names the columns, but the agent returned the whole ranked list with the right item first. Strict requires the single row; the answer-level score credits it.
  - Rewording q008, or accepting a ranked list whose first row matches, would both change stored comparisons. They are better done together with the next paid baseline run.

## 2. Harness design

- **Errors (finding 3).** Before this audit, an API error after the SDK's retries, a refusal, a truncated response, and an unparsable output all became `decision: error` and counted as wrong. Now:
  - `evaluate.row_status` marks each row `scored`, `infra_error`, `truncated` or `served_model_mismatch`.
  - A refusal stays `scored` (it is the model's answer) and is counted separately as `refusals`.
  - `summarize` computes accuracy over scored rows and reports the rest under `not_scored`.
  - The gate fails with "not scored, re-run" rather than counting them as regressions.
  - Truncation is detected explicitly (`TruncatedError` when `stop_reason == "max_tokens"`).
  - Each API request has a 300 s timeout and up to 4 SDK retries with backoff.
- **Served model (finding 4).** `served_models` was recorded per call; now any call served by a different model marks the row.
- **State and setup.** Every case is a fresh agent call on a read-only warehouse. The data is generated from a fixed seed and checked against a pinned fingerprint. The context, prompt and commit are recorded on every row. No issue.
- **Scaffold vs. model.** This is what the workflow / ReAct / gated comparison varies, with the model held fixed.
- **Eval vs. served config.** The MCP server enables the server-side refusal fallback for interactive use; eval runs do not, so a score always comes from the requested model. This is deliberate and documented in `mcp_server.py`.
- **Trajectories.** Dev rows keep the interpretation, the SQL, every attempt's error and the answer. ReAct rows keep a content-free per-call tool log, so the trajectory survives held-out redaction.
  - The ReAct message history itself is only in the traces.
  - Suggestion: keep it in dev rows too.
- **Repeats.** The runner supports `--repeats`, and the gate treats a case as newly failing only if it never passes. Every published run is a single repeat (finding 2).

## 3. Metrics hygiene

- Tokens come from the API `usage` block, including cache reads and writes. Cost is computed from those tokens and the row's model, and every attempt is counted, including unscored ones.
- **Cache reads differ between context modes.** The full context reads about 2.6x more cached tokens in a Haiku run (241k vs. 94k), so cost comparisons across modes include a caching effect as well as model work.
- Latency is the whole `ask` call, so it includes any SDK retries.
  - Retries are rare at these volumes, but they are not counted per row.
  - Suggestion: record the attempt count.
- Tokens are per question, not per model call. The ReAct tool log gives the per-call sequence without token counts.

## 4. Grader design

- **Outcome, not path.** Both scorers compare results or stated values, never the SQL text. SQL differences produce triage hints only.
- **Determinism.** Both scorers are pure functions of the row and the gold result.
- **Atomic checks.** Behaviour, result shape and values are separate failure categories, and the answer-level score is reported next to strict rather than blended with it (ADR-0009).
- **Aggregation for the costly failure.** The gate fails on any safety regression, not on a mean.
- **Leniency.** Covered by the new null-baseline tests (an empty answer, a constant row, and an error all fail every answer case). The answer-level score's known false passes (q012, q027) are documented in ADR-0009 and are why the gate stays on strict.
- **Oracle (finding 5).** `tests/test_audit.py` runs the gold result through the strict scorer for all 41 cases, and a plain statement of the gold values through the answer-level scorer.
- **Spot-checking failures.** Most strict failures with the full context are evidence shape, not wrong answers (finding 7). That is why both scores are shown; it does not change the gate.
- **Ground truth out of reach.** The agent's only data access is guarded SQL on the warehouse tables. Gold SQL and cases are not tables, and the held-out set lives outside the repository.

## 5. Can it detect the change you are after?

Intervals use the cases as the unit, via `uv run aae-ci RUN.jsonl ...`:

- one run's accuracy uses a Wilson 95% interval;
- a difference between two runs on the same cases uses a paired bootstrap (10,000 draws, fixed seed);
- held-out differences use an unpaired bootstrap from the published counts.

With one run per configuration these intervals cover which cases happen to be in the set, but not run-to-run variation from the model, so the true uncertainty is larger. The decision step gives one direct measure of run-to-run variation: the workflow and the gated variant run the same decision call independently. Over 41 cases its decision changed on 1 with the schema only (q010) and on 0 with the full context.

**Dev, one configuration at a time (strict, 41 cases):**

| Configuration | Strict | Answer-level |
|---|---|---|
| Haiku, schema only, workflow | 13 (32%, 20 to 47%) | 15 (37%, 24 to 52%) |
| Haiku, full, workflow | 41 (100%, 91 to 100%) | 41 (100%, 91 to 100%) |
| Haiku, full, ReAct | 37 (90%, 78 to 96%) | 39 (95%, 84 to 99%) |
| Haiku, full, ReAct gated | 37 (90%, 78 to 96%) | 41 (100%, 91 to 100%) |
| Sonnet, full, workflow | 40 (98%, 87 to 100%) | 41 (100%, 91 to 100%) |
| Sonnet, full, ReAct | 35 (85%, 72 to 93%) | 37 (90%, 78 to 96%) |

**Which comparisons hold (paired difference, 95% interval):**

| Comparison | Strict | Answer-level | Reading |
|---|---|---|---|
| Full context vs. schema only (Haiku workflow) | +68 pts [+54, +83] | +63 [+49, +78] | Holds |
| Haiku full context vs. Sonnet schema only | +51 [+37, +66] | +46 [+32, +61] | Holds: the context matters more than the model |
| Sonnet vs. Haiku, schema only | +17 [+5, +32] | +17 [+5, +32] | Holds |
| ReAct vs. workflow, Haiku full | −10 [−20, −2] | −5 [−12, 0] | Strict holds; at answer level within noise |
| ReAct vs. workflow, Sonnet full | −12 [−24, 0] | −10 [−20, −2] | Borderline strict; holds at answer level |
| Gated vs. workflow, Haiku full | −10 [−20, −2] | 0 [0, 0] | Strict gap is evidence shape only |
| Gated vs. plain ReAct, Haiku full | 0 [−10, +10] | +5 [0, +12] | Within noise on dev; the difference is in *which* cases fail (safety vs. shape) |
| ReAct vs. workflow, Haiku schema only | +17 [0, +34] | +27 [+12, +41] | Borderline strict; holds at answer level |
| ReAct vs. workflow, Sonnet schema only | +2 [−10, +15] | +7 [−5, +20] | Within noise |
| **Clarify cases, loop without a decision step vs. workflow** (both models, dev and held-out pooled) | 1 of 8 vs. 7 of 8 | | Holds (one-sided Fisher exact p = 0.005) |

**Held-out set (full context, 20 cases, one run each).** `aae-ci` was run on the redacted held-out run files, which keep only case ids and pass/fail, in the session that holds them. Only the aggregates below were passed on.

| Configuration | Strict [95%] | Answer-level [95%] |
|---|---|---|
| Haiku, workflow | 0.95 [0.76, 0.99] | 0.95 [0.76, 0.99] |
| Haiku, ReAct | 0.85 [0.64, 0.95] | 0.90 [0.70, 0.97] |
| Haiku, ReAct gated | 0.85 [0.64, 0.95] | 0.95 [0.76, 0.99] |
| Sonnet, workflow | 1.00 [0.84, 1.00] | 1.00 [0.84, 1.00] |
| Sonnet, ReAct | 0.85 [0.64, 0.95] | 0.90 [0.70, 0.97] |

Paired differences from Haiku workflow, strict:

- Haiku ReAct: −10 [−25, 0]
- Haiku ReAct gated: −10 [−25, 0]
- Sonnet workflow: +5 [0, +15]
- Sonnet ReAct: −10 [−25, 0]

At answer level, ReAct gated is ±0 and every other difference is within 5 points. None of these differences is distinguishable from noise on 20 cases.

The held-out set points the same way as dev, but on its own it cannot separate the agent designs. The clarify result, pooled across both sets, is the one that holds.

**Gate thresholds.** The gate allows one newly failing case and a 5-point accuracy drop. Both are below the single-run noise floor of about ±16 points (1/√41), so the gate errs toward false alarms. That is the intended direction for a safety gate. Decisions that depend on it should use 2 to 3 repeats.

### Before the hillclimb: noise and headroom on Haiku with the schema only

- **Baseline.** 13 of 41 (32%, interval 20 to 47%). The decision step changed on 1 of 41 cases between two independent runs.
- **Noise floor.**
  - For a paired difference with one run each: about ±16 points (roughly 6 to 7 cases).
  - With two repeats per side: about ±11 points.
  - With three repeats per side: about ±9 points.
- **Headroom.** 28 failures, so up to +68 points.
  - **What the failures are:** 26 of the 28 are missing a filter the full context defines (test customers in 23, cancelled orders in 16, rejected returns in 6) or are a behaviour error (2 missed declines).
  - **Reachable without the full context:** 16 of the 28 pass in at least one other schema-only configuration.
  - **Ceiling:** the full context reaches 41 of 41.
- **What this implies.** A context fix should move the score by much more than the noise floor (the full context moves it by 68 points), so one or two repeats are enough to see it. Whether the improvement carries over to the held-out set is the open question.
- **Mechanism (finding 1).** In schema-only mode the agent never sees descriptions or metrics, so a hillclimb that edits `context/*.yaml` changes nothing. The hillclimb needs its own editable file, for example a notes file appended to the schema-only rendering. That file should start empty, and a check run should confirm it reproduces the 13/41 baseline before round 1.
- **Train and test.** Split the 41 dev cases at random, stratified by expected behaviour, never by baseline score. Check the held-out set separately, since it was written by a separate agent.
- **Cost.**
  - One Haiku schema-only dev run cost $0.025.
  - A hillclimb of a few rounds on a train split with repeats, plus the analysis calls, is in the $1 to $2 range estimated earlier.
  - The cost will be shown and approved before any run.

## 6. Changes made in this audit

- `evaluate.py`: per-row `status`; accuracy over scored rows; `not_scored` and `refusals` in the summary.
- `llm.py`, `agent.py`, `react.py`:
  - explicit `TruncatedError`;
  - 300 s request timeout and 4 retries;
  - the gated variant keeps its full interpretation.
- `gate.py`: fails with "re-run" on unscored rows; shows the paired 95% interval of the accuracy difference (not gated).
- `stats.py` (new), CLI `aae-ci`: Wilson intervals per run, paired bootstrap between runs, unpaired bootstrap from counts.
- `tests/test_audit.py` (new): oracle and null baselines, row status, truncation, interval edge cases.
- README: a short note on the audit and intervals on the headline comparison.

Not changed, suggested for the next paid run:

- reword q008;
- decide whether a ranked list with the right first row passes strict;
- add clarify cases and look-alikes that should be answered;
- keep the ReAct message history in dev rows;
- record SDK retry counts;
- use 2 to 3 repeats for gate decisions.

The held-out cases should get the same tier-1 checks, gold re-derivation and wording check in the session that owns them.
