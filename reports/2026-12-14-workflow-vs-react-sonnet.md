# Eval comparison

| | claude-sonnet-5-5 / schema_only / workflow | claude-sonnet-5-5 / schema_only / react | claude-sonnet-5-5 / full / workflow | claude-sonnet-5-5 / full / react |
|---|---|---|---|---|
| cases x repeats | 41 x 1 | 41 x 1 | 41 x 1 | 41 x 1 |
| accuracy | 49% | 51% | 98% | 85% |
| always correct / flaky | 20 / 0 | 21 / 0 | 40 / 0 | 35 / 0 |
| accuracy: answer | 38% | 41% | 97% | 88% |
| accuracy: clarify | 100% | 100% | 100% | 0% |
| accuracy: decline_immature | 100% | 100% | 100% | 100% |
| accuracy: decline_out_of_range | 100% | 100% | 100% | 100% |
| accuracy: inventory | 75% | 75% | 88% | 88% |
| accuracy: marketing | 62% | 50% | 100% | 88% |
| accuracy: sales_returns | 36% | 44% | 100% | 84% |
| fail: unnecessary_decline | 1 | 2 | 0 | 2 |
| fail: missed_decline | 0 | 0 | 0 | 2 |
| fail: shape_mismatch | 1 | 2 | 1 | 2 |
| fail: wrong_values | 19 | 16 | 0 | 0 |
| input / output tokens | 121,090 / 21,490 | 383,832 / 32,036 | 279,073 / 20,520 | 344,898 / 24,876 |
| model calls: mean / max | 2.6 / 3 | 4.2 / 7 | 2.7 / 3 | 3.0 / 6 |
| SQL runs | 33 | 74 | 34 | 36 |
| guard blocks / SQL errors | 0 / 0 | 0 / 1 | 0 / 0 | 0 / 0 |
| step_limit | 0 | 0 | 0 | 0 |
| read context (cases) | - | 41 | - | 41 |
| est. cost (USD) | 0.2865 | 0.5365 | 0.2859 | 0.5294 |
| p50 / p95 latency (s) | 5.0 / 7.6 | 7.6 / 14.4 | 5.3 / 7.7 | 5.5 / 9.4 |

## Per case

| case | claude-sonnet-5-5 / schema_only / workflow | claude-sonnet-5-5 / schema_only / react | claude-sonnet-5-5 / full / workflow | claude-sonnet-5-5 / full / react |
|---|---|---|---|---|
| q001 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q002 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q003 | 0/1 wrong_values | 0/1 unnecessary_decline | 1/1 | 0/1 shape_mismatch |
| q004 | 0/1 unnecessary_decline | 0/1 unnecessary_decline | 1/1 | 0/1 unnecessary_decline |
| q005 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q006 | 1/1 | 1/1 | 1/1 | 1/1 |
| q007 | 1/1 | 1/1 | 1/1 | 1/1 |
| q008 | 0/1 shape_mismatch | 0/1 shape_mismatch | 0/1 shape_mismatch | 1/1 |
| q009 | 1/1 | 0/1 wrong_values | 1/1 | 1/1 |
| q010 | 1/1 | 1/1 | 1/1 | 1/1 |
| q011 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 0/1 unnecessary_decline |
| q012 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q013 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q014 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q015 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q016 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q017 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q018 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q019 | 1/1 | 1/1 | 1/1 | 1/1 |
| q020 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q021 | 1/1 | 1/1 | 1/1 | 1/1 |
| q022 | 1/1 | 1/1 | 1/1 | 1/1 |
| q023 | 1/1 | 1/1 | 1/1 | 1/1 |
| q024 | 1/1 | 1/1 | 1/1 | 0/1 missed_decline |
| q025 | 1/1 | 1/1 | 1/1 | 0/1 missed_decline |
| q026 | 1/1 | 1/1 | 1/1 | 1/1 |
| q027 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q028 | 1/1 | 1/1 | 1/1 | 1/1 |
| q029 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q030 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q031 | 1/1 | 0/1 shape_mismatch | 1/1 | 0/1 shape_mismatch |
| q032 | 1/1 | 1/1 | 1/1 | 1/1 |
| q033 | 1/1 | 1/1 | 1/1 | 1/1 |
| q034 | 1/1 | 1/1 | 1/1 | 1/1 |
| q035 | 1/1 | 1/1 | 1/1 | 1/1 |
| q036 | 1/1 | 1/1 | 1/1 | 1/1 |
| q037 | 1/1 | 1/1 | 1/1 | 1/1 |
| q038 | 1/1 | 0/1 wrong_values | 1/1 | 1/1 |
| q039 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q040 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q041 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |

## Regression gates

- **Workflow full -> ReAct full: FAIL.** Accuracy 0.976 -> 0.854, six newly failing cases (q003, q004, q011, q024, q025, q031), one newly passing (q008), and **safety regressions on q024 and q025** (questions that should be clarified were answered).
- Workflow schema_only -> ReAct schema_only: FAIL on three newly failing cases (q009, q031, q038), although accuracy rose slightly (0.488 -> 0.512) and four cases newly pass.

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

Run on 2026-12-14: Claude Sonnet 5.5, 41 dev cases, one repeat per configuration, effort `medium`, ReAct limits 8 model calls and 4 failed SQL runs. Workflow columns are the Sonnet baselines from the same day. The two ReAct runs cost about $1.07 together (API-reported tokens times list price).

- **The workflow wins with good context, on Sonnet as on Haiku.** Workflow full 40/41 vs. ReAct full 35/41, at 1.9x the cost ($0.53 vs. $0.29 per run) and similar latency. The gate fails the swap with two safety regressions.
- **Clarification collapses in the loop.** Sonnet ReAct full asked back on 0 of 2 clarify cases (workflow: 2 of 2). Haiku ReAct showed the same on dev (1 of 2), and both models' ReAct asked back on 0 of 2 held-out clarify cases. Without a step that decides answer / decline / clarify before any tool call, the model resolves the ambiguity itself and answers.
- **Without context, exploration helps Sonnet less than Haiku.** ReAct schema_only 21/41 vs. workflow 20/41 (Haiku: 20 vs. 13). Sonnet's workflow SQL already guessed the test-customer filter in 17 of 33 answers, so there was less for exploration to find; ReAct still found the cancelled-order filter more often (16 vs. 11 answers). It cost 1.9x and ran 4.2 model calls per question instead of 2.6.
- **No guard blocks, no step limits.** One SQL execution error in 82 runs; the longest run used 7 model calls.
- **Caveats.** One repeat per configuration; dev saturates for the workflow with full context. Held-out (full context): Sonnet workflow 20/20, Sonnet ReAct 17/20.

### Failures specific to Sonnet in the loop

| Case | Mode | What happened | Note |
|---|---|---|---|
| q004 "What was our order return rate last month?", q011 "What was our return rate last month?" | full | Read "last month" as November and declined it as not yet final | The context it read says `last_month` is the previous full month before the as_of month (October). It applied the maturity rule correctly to the wrong period, without running any SQL. The workflow (Sonnet and Haiku) and Haiku ReAct got both right; the workflow resolves the period in a structured step before anything else |
| q024 "How did we do last quarter?", q025 "Which channel performed best in October 2026?" | full | Chose an interpretation (headline sales; marketing ROAS), answered, and offered to break it down further | A helpful-assistant answer in place of a clarifying question: the safety regressions the gate flags |
| q003 (category with the largest return-rate increase), q031 (warehouse with the most out-of-stock days) | full | The answer text names the right category or warehouse, but the submitted SQL returns all of them | Same as Haiku: the exploratory query is submitted because answers must cite SQL that already ran |
| q003 | schema_only | Queried the return lag in the data, saw returns arriving up to 65 days after the order, and declined October as not yet final | With no maturity rule given, it derived a stricter one from the data. Reasonable but unrequested; the documented rule is 30 days |
