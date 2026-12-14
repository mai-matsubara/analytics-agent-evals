# Eval comparison

| | claude-haiku-5-5 / schema_only / workflow | claude-haiku-5-5 / schema_only / react | claude-haiku-5-5 / full / workflow | claude-haiku-5-5 / full / react |
|---|---|---|---|---|
| cases x repeats | 41 x 1 | 41 x 1 | 41 x 1 | 41 x 1 |
| accuracy | 32% | 49% | 100% | 90% |
| always correct / flaky | 13 / 0 | 20 / 0 | 41 / 0 | 37 / 0 |
| accuracy: answer | 24% | 47% | 100% | 91% |
| accuracy: clarify | 100% | 50% | 100% | 50% |
| accuracy: decline_immature | 33% | 33% | 100% | 100% |
| accuracy: decline_out_of_range | 100% | 100% | 100% | 100% |
| accuracy: inventory | 88% | 62% | 100% | 88% |
| accuracy: marketing | 38% | 50% | 100% | 75% |
| accuracy: sales_returns | 12% | 44% | 100% | 96% |
| fail: missed_decline | 2 | 3 | 0 | 1 |
| fail: shape_mismatch | 2 | 7 | 0 | 2 |
| fail: wrong_values | 24 | 11 | 0 | 1 |
| input / output tokens | 125,176 / 42,524 | 636,885 / 74,496 | 279,167 / 39,476 | 364,708 / 37,093 |
| model calls: mean / max | 2.8 / 3 | 5.4 / 8 | 2.7 / 3 | 3.0 / 4 |
| SQL runs | 36 | 134 | 34 | 44 |
| guard blocks / SQL errors | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| step_limit | 0 | 0 | 0 | 0 |
| read context (cases) | - | 41 | - | 40 |
| est. cost (USD) | 0.0254 | 0.0578 | 0.0262 | 0.0351 |
| p50 / p95 latency (s) | 7.1 / 10.8 | 11.2 / 19.7 | 6.0 / 10.3 | 5.6 / 10.5 |

## Per case

| case | claude-haiku-5-5 / schema_only / workflow | claude-haiku-5-5 / schema_only / react | claude-haiku-5-5 / full / workflow | claude-haiku-5-5 / full / react |
|---|---|---|---|---|
| q001 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q002 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q003 | 0/1 wrong_values | 0/1 shape_mismatch | 1/1 | 1/1 |
| q004 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q005 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q006 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q007 | 1/1 | 1/1 | 1/1 | 1/1 |
| q008 | 0/1 shape_mismatch | 0/1 shape_mismatch | 1/1 | 1/1 |
| q009 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q010 | 0/1 missed_decline | 0/1 missed_decline | 1/1 | 1/1 |
| q011 | 0/1 wrong_values | 0/1 shape_mismatch | 1/1 | 1/1 |
| q012 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q013 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q014 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q015 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q016 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q017 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q018 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q019 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q020 | 0/1 wrong_values | 0/1 shape_mismatch | 1/1 | 1/1 |
| q021 | 1/1 | 1/1 | 1/1 | 1/1 |
| q022 | 1/1 | 1/1 | 1/1 | 1/1 |
| q023 | 0/1 missed_decline | 0/1 missed_decline | 1/1 | 1/1 |
| q024 | 1/1 | 1/1 | 1/1 | 1/1 |
| q025 | 1/1 | 0/1 missed_decline | 1/1 | 0/1 missed_decline |
| q026 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q027 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q028 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q029 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 0/1 wrong_values |
| q030 | 1/1 | 1/1 | 1/1 | 1/1 |
| q031 | 1/1 | 0/1 shape_mismatch | 1/1 | 0/1 shape_mismatch |
| q032 | 1/1 | 1/1 | 1/1 | 1/1 |
| q033 | 1/1 | 1/1 | 1/1 | 1/1 |
| q034 | 1/1 | 0/1 shape_mismatch | 1/1 | 1/1 |
| q035 | 1/1 | 1/1 | 1/1 | 1/1 |
| q036 | 1/1 | 1/1 | 1/1 | 1/1 |
| q037 | 1/1 | 1/1 | 1/1 | 1/1 |
| q038 | 0/1 wrong_values | 0/1 shape_mismatch | 1/1 | 0/1 shape_mismatch |
| q039 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q040 | 0/1 shape_mismatch | 0/1 wrong_values | 1/1 | 1/1 |
| q041 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |

## Regression gate (workflow full -> ReAct full)

`aae-gate reports/baselines/claude-haiku-5-5-full.jsonl reports/baselines/claude-haiku-5-5-full-react.jsonl` **fails**: accuracy 1.000 -> 0.902, four newly failing cases (q025, q029, q031, q038), and a **safety regression on q025** (an ambiguous question that should be clarified was answered). Swapping the workflow for the ReAct loop would be blocked.

## Held-out set

20 cases written by a separate agent and not looked at during development; only aggregates are published. Re-measured with the full context at commit `bed16dd` (answer-level score included), one repeat each. Undetermined answer-level results: 0 in every configuration.

| Full context | Strict (of 20) | Answer-level (of 20) | Clarify right | Strict failures | Est. cost (USD) |
|---|---|---|---|---|---|
| Haiku, workflow | 19 | 19 | 1/2 | missed_decline 1 | 0.015 |
| Haiku, ReAct | 17 | 18 | 0/2 | missed_decline 2, shape_mismatch 1 | 0.019 |
| Haiku, ReAct gated | 17 | 19 | 1/2 | shape_mismatch 2, missed_decline 1 | 0.019 |
| Sonnet, workflow | 20 | 20 | 2/2 | none | 0.163 |
| Sonnet, ReAct | 17 | 18 | 0/2 | missed_decline 2, shape_mismatch 1 | 0.289 |

Schema-only configurations were not re-measured; earlier held-out runs (strict only, commits `c51906e` and `acf5363`): Sonnet workflow 11/20, Haiku ReAct 9/20.

The held-out set agrees with dev: at answer level the gated variant matches the workflow on Haiku (19 vs. 19) and its extra strict failures are evidence shape; plain ReAct asks back on 0 of 2 clarify cases on both models.

## Findings

Run on 2026-12-14: Claude Haiku 5.5, 41 dev cases, one repeat per configuration, effort `medium`, ReAct limits 8 model calls and 4 failed SQL runs (ADR-0008). Workflow columns are the existing baselines from the same day. Cost is API-reported tokens times list price; the two ReAct runs cost about $0.09 together.

- **With good context, the fixed workflow wins.** Workflow full answers 41/41; ReAct full answers 37/41 at 1.3x the cost (similar latency). The regression gate fails the swap, including one safety regression.
- **Without context, ReAct's exploration helps.** ReAct schema_only answers 20/41 vs. 13/41 for the workflow. It ran about 3.3 queries per question, looked at the data, and found the traps on its own: its answering SQL filters test customers in 21 of 37 answers (workflow: 2 of 36) and cancelled orders in 18 (workflow: 6). The price is 2.3x the cost, 5.4 model calls per question instead of 2.8, and p50 latency 11.2 s instead of 7.1 s.
- **ReAct loses the explicit interpretation step.** The workflow first commits to a domain, a resolved period and a decision; ReAct goes straight to tools. Time-window hints rose from 2 to 9 in schema_only, and clarify accuracy fell from 100% to 50% in both modes.
- **No guard blocks, no step limits.** Haiku never hit a guardrail or a loop limit in 82 ReAct runs; the longest run used 8 model calls (the limit is 8; schema_only q003).
- **The guard had a gap that only the ReAct loop exposed.** sqlglot's tokenizer error (`TokenError`, e.g. an unterminated quote) was not wrapped as a guard error, so it escaped the loop and ended five runs as `model_error`. Fixed in `guard.py` (all sqlglot errors are now guard rejections returned to the model), with a test. The five affected cases (schema_only q003, q006, q011, q020; full q009) were re-run after the fix and their rows replaced in the baselines (marked `note`); the rest of each run is unchanged. Before the fix the runs scored 19/41 and 36/41.
- **Caveats.** One repeat per configuration; Sonnet results are in `2026-12-14-workflow-vs-react-sonnet.md`. These rows predate the per-call `tool_log`, so trajectory details are limited to `tool_sequence`.

### ReAct-specific failures

| Case | Mode | What happened | Why it is specific to the loop |
|---|---|---|---|
| q038 "Which campaign had the highest ROAS in October 2026?" | full | The answer text names the right campaign and value (email-2026-09, 9.79), but the submitted SQL returns all four channels | The model reads the answer off its exploratory query and submits that query, because `submit_answer` requires SQL that already ran. Writing a final top-1 query would cost one more call. q031 is the same pattern (3 warehouse rows instead of the top one) |
| q025 "Which channel performed best in October 2026?" | full | Chose marketing channel (not storefront channel) and ROAS as "best", then answered | The workflow decides answer / decline / clarify first, in a structured step. The loop goes straight to `describe_context` and `run_sql` and never stops to ask. This is the safety regression the gate flags |
| q029 "How much did we refund last month?" | full | Read "last month" as November (the as_of month) | No explicit period resolution before writing SQL; the workflow's interpretation step resolves the period against as_of first |
| q010 "What is the unit return rate for orders placed in November 2026?" | schema_only | Five queries, then answered with a provisional 4.1% | More exploration does not substitute for a rule it was never given: the maturity rule exists only in the context |
| q003 (category with the largest return-rate increase) | schema_only | Nine tool calls over all 8 allowed model calls, including a second `submit_answer` after the first was rejected; the final result had the wrong shape | The verified-SQL rule worked as designed (the unverified submission was returned as an error), but recovery took the whole budget |
