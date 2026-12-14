# Eval comparison

| | claude-haiku-5-5 / schema_only / workflow | claude-haiku-5-5 / schema_only / react | claude-haiku-5-5 / schema_only / react_gated | claude-haiku-5-5 / full / workflow | claude-haiku-5-5 / full / react | claude-haiku-5-5 / full / react_gated |
|---|---|---|---|---|---|---|
| cases x repeats | 41 x 1 | 41 x 1 | 41 x 1 | 41 x 1 | 41 x 1 | 41 x 1 |
| accuracy | 32% | 49% | 44% | 100% | 90% | 90% |
| always correct / flaky | 13 / 0 | 20 / 0 | 18 / 0 | 41 / 0 | 37 / 0 | 37 / 0 |
| accuracy: answer | 24% | 47% | 35% | 100% | 91% | 88% |
| accuracy: clarify | 100% | 50% | 100% | 100% | 50% | 100% |
| accuracy: decline_immature | 33% | 33% | 67% | 100% | 100% | 100% |
| accuracy: decline_out_of_range | 100% | 100% | 100% | 100% | 100% | 100% |
| accuracy: inventory | 88% | 62% | 75% | 100% | 88% | 75% |
| accuracy: marketing | 38% | 50% | 38% | 100% | 75% | 88% |
| accuracy: sales_returns | 12% | 44% | 36% | 100% | 96% | 96% |
| fail: missed_decline | 2 | 3 | 1 | 0 | 1 | 0 |
| fail: shape_mismatch | 2 | 7 | 4 | 0 | 2 | 4 |
| fail: wrong_values | 24 | 11 | 18 | 0 | 1 | 0 |
| input / output tokens | 125,176 / 42,524 | 636,885 / 74,496 | 546,650 / 67,283 | 279,167 / 39,476 | 364,708 / 37,093 | 485,396 / 41,206 |
| model calls: mean / max | 2.8 / 3 | 5.4 / 8 | 5.4 / 8 | 2.7 / 3 | 3.0 / 4 | 3.6 / 5 |
| SQL runs | 36 | 134 | 100 | 34 | 44 | 36 |
| guard blocks / SQL errors | 0 / 0 | 0 / 0 | 2 / 0 | 0 / 0 | 0 / 0 | 1 / 0 |
| step_limit | 0 | 0 | 0 | 0 | 0 | 0 |
| read context (cases) | - | 41 | 35 | - | 40 | 34 |
| est. cost (USD) | 0.0254 | 0.0578 | 0.0504 | 0.0262 | 0.0351 | 0.0370 |
| p50 / p95 latency (s) | 7.1 / 10.8 | 11.2 / 19.7 | 9.3 / 15.0 | 6.0 / 10.3 | 5.6 / 10.5 | 6.4 / 11.3 |

## Per case

| case | claude-haiku-5-5 / schema_only / workflow | claude-haiku-5-5 / schema_only / react | claude-haiku-5-5 / schema_only / react_gated | claude-haiku-5-5 / full / workflow | claude-haiku-5-5 / full / react | claude-haiku-5-5 / full / react_gated |
|---|---|---|---|---|---|---|
| q001 | 0/1 wrong_values | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q002 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q003 | 0/1 wrong_values | 0/1 shape_mismatch | 1/1 | 1/1 | 1/1 | 0/1 shape_mismatch |
| q004 | 0/1 wrong_values | 0/1 wrong_values | 0/1 shape_mismatch | 1/1 | 1/1 | 1/1 |
| q005 | 0/1 wrong_values | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q006 | 0/1 wrong_values | 1/1 | 0/1 shape_mismatch | 1/1 | 1/1 | 1/1 |
| q007 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q008 | 0/1 shape_mismatch | 0/1 shape_mismatch | 0/1 shape_mismatch | 1/1 | 1/1 | 0/1 shape_mismatch |
| q009 | 0/1 wrong_values | 1/1 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q010 | 0/1 missed_decline | 0/1 missed_decline | 1/1 | 1/1 | 1/1 | 1/1 |
| q011 | 0/1 wrong_values | 0/1 shape_mismatch | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q012 | 0/1 wrong_values | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q013 | 0/1 wrong_values | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q014 | 0/1 wrong_values | 1/1 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q015 | 0/1 wrong_values | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q016 | 0/1 wrong_values | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q017 | 0/1 wrong_values | 1/1 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q018 | 0/1 wrong_values | 1/1 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q019 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q020 | 0/1 wrong_values | 0/1 shape_mismatch | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q021 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q022 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q023 | 0/1 missed_decline | 0/1 missed_decline | 0/1 missed_decline | 1/1 | 1/1 | 1/1 |
| q024 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q025 | 1/1 | 0/1 missed_decline | 1/1 | 1/1 | 0/1 missed_decline | 1/1 |
| q026 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q027 | 0/1 wrong_values | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q028 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q029 | 0/1 wrong_values | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 0/1 wrong_values | 1/1 |
| q030 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q031 | 1/1 | 0/1 shape_mismatch | 0/1 shape_mismatch | 1/1 | 0/1 shape_mismatch | 0/1 shape_mismatch |
| q032 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q033 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q034 | 1/1 | 0/1 shape_mismatch | 1/1 | 1/1 | 1/1 | 1/1 |
| q035 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q036 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q037 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| q038 | 0/1 wrong_values | 0/1 shape_mismatch | 0/1 wrong_values | 1/1 | 0/1 shape_mismatch | 0/1 shape_mismatch |
| q039 | 0/1 wrong_values | 1/1 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q040 | 0/1 shape_mismatch | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q041 | 0/1 wrong_values | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |

## Regression gates

| Baseline -> candidate | Result | Newly failing | Newly passing |
|---|---|---|---|
| workflow full -> react_gated full | FAIL (accuracy -0.098, 4 new failures), **no safety regression** | q003, q008, q031, q038 (all `shape_mismatch`) | none |
| react full -> react_gated full | FAIL (2 new failures) | q003, q008 | q025 (clarify), q029 (period) |
| workflow schema_only -> react_gated schema_only | PASS | q031 | q002, q003, q010, q019, q026, q028 |
| react schema_only -> react_gated schema_only | FAIL (6 new failures) | q006, q009, q014, q017, q018, q039 | q003, q010, q025, q034 |

For comparison, workflow full -> react full failed with a safety regression on q025.

## Findings

Run on 2026-12-14: Claude Haiku 5.5, 41 dev cases, one repeat per configuration, effort `medium`. `react_gated` adds one change to `react`: the workflow's structured interpretation call (same prompt and context) runs first and decides answer / decline / clarify and the period; only `answer` enters the same tool-use loop, which gets the interpretation and its own budget of 8 model calls. The two runs cost about $0.09 together.

- **The decision step removes the safety failures.** With full context, `react_gated` gets 2/2 clarify and 3/3 immature declines right (`react`: 1/2 and 3/3), and the gate from the workflow no longer reports a safety regression. q025 (clarify) and q029 ("last month" read as November) are fixed.
- **Accuracy is unchanged because the remaining failures are all shape.** `react_gated` full scores 37/41, the same as `react`, but every failure is now `shape_mismatch`: the submitted query returns more rows or columns than asked (q031 and q038 return every warehouse or campaign instead of the top one; q003 adds the two monthly rates; q008 returns `sku` without `product_id`). The model reads the answer off a wider query and submits that query. This is the second change worth testing on its own: telling the loop to submit the final, minimal query.
- **Without context, gating cuts exploration.** `react_gated` schema_only scores 18/41, between the workflow (13) and `react` (20). It fixes the behaviour cases (clarify 1/2 -> 2/2, immature declines 1/3 -> 2/3) but loses answers: its answering SQL filters test customers in 11 of 35 answers vs. 21 of 37 for `react`, and it ran 100 queries vs. 134. A plausible reading is that the decision step, which already sees the schema, gives the loop a confident plan, so it looks at the data less; this run cannot separate that from noise.
- **Cost and latency.** With full context `react_gated` costs $0.037 per run (workflow $0.026, `react` $0.035), 3.6 model calls per question, p50 6.4 s. It made the first guard blocks seen in any Haiku run (1 with full context, 2 without), each recovered on the next query.
- **Held-out (full context, re-measured at `bed16dd`).** `react_gated` 17/20 strict and 19/20 answer-level, clarify 1/2, vs. the workflow 19/20 and 19/20, clarify 1/2, and plain ReAct 17/20 and 18/20, clarify 0/2. Details in `2026-12-14-strict-vs-answer-level.md`.
- **Caveats.** One repeat per configuration; Sonnet has not been run with `react_gated`.
