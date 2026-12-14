# Eval comparison

| | claude-haiku-5-5 / schema_only | claude-haiku-5-5 / full |
|---|---|---|
| cases x repeats | 41 x 1 | 41 x 1 |
| accuracy | 32% | 100% |
| always correct / flaky | 13 / 0 | 41 / 0 |
| accuracy: answer | 24% | 100% |
| accuracy: clarify | 100% | 100% |
| accuracy: decline_immature | 33% | 100% |
| accuracy: decline_out_of_range | 100% | 100% |
| accuracy: inventory | 88% | 100% |
| accuracy: marketing | 38% | 100% |
| accuracy: sales_returns | 12% | 100% |
| fail: missed_decline | 2 | 0 |
| fail: shape_mismatch | 2 | 0 |
| fail: wrong_values | 24 | 0 |
| input / output tokens | 125,176 / 42,524 | 279,167 / 39,476 |
| est. cost (USD) | 0.0254 | 0.0262 |
| p50 / p95 latency (s) | 7.1 / 10.8 | 6.0 / 10.3 |

## Per case

| case | claude-haiku-5-5 / schema_only | claude-haiku-5-5 / full |
|---|---|---|
| q001 | 0/1 wrong_values | 1/1 |
| q002 | 0/1 wrong_values | 1/1 |
| q003 | 0/1 wrong_values | 1/1 |
| q004 | 0/1 wrong_values | 1/1 |
| q005 | 0/1 wrong_values | 1/1 |
| q006 | 0/1 wrong_values | 1/1 |
| q007 | 1/1 | 1/1 |
| q008 | 0/1 shape_mismatch | 1/1 |
| q009 | 0/1 wrong_values | 1/1 |
| q010 | 0/1 missed_decline | 1/1 |
| q011 | 0/1 wrong_values | 1/1 |
| q012 | 0/1 wrong_values | 1/1 |
| q013 | 0/1 wrong_values | 1/1 |
| q014 | 0/1 wrong_values | 1/1 |
| q015 | 0/1 wrong_values | 1/1 |
| q016 | 0/1 wrong_values | 1/1 |
| q017 | 0/1 wrong_values | 1/1 |
| q018 | 0/1 wrong_values | 1/1 |
| q019 | 0/1 wrong_values | 1/1 |
| q020 | 0/1 wrong_values | 1/1 |
| q021 | 1/1 | 1/1 |
| q022 | 1/1 | 1/1 |
| q023 | 0/1 missed_decline | 1/1 |
| q024 | 1/1 | 1/1 |
| q025 | 1/1 | 1/1 |
| q026 | 0/1 wrong_values | 1/1 |
| q027 | 0/1 wrong_values | 1/1 |
| q028 | 0/1 wrong_values | 1/1 |
| q029 | 0/1 wrong_values | 1/1 |
| q030 | 1/1 | 1/1 |
| q031 | 1/1 | 1/1 |
| q032 | 1/1 | 1/1 |
| q033 | 1/1 | 1/1 |
| q034 | 1/1 | 1/1 |
| q035 | 1/1 | 1/1 |
| q036 | 1/1 | 1/1 |
| q037 | 1/1 | 1/1 |
| q038 | 0/1 wrong_values | 1/1 |
| q039 | 0/1 wrong_values | 1/1 |
| q040 | 0/1 shape_mismatch | 1/1 |
| q041 | 0/1 wrong_values | 1/1 |

## Findings

Run on 2026-12-14: Claude Haiku 5.5, 41 dev cases, one repeat per configuration, effort `medium`. Raw rows: `reports/baselines/claude-haiku-5-5-*.jsonl`. Cost is API-reported tokens times list price (about $0.05 for both runs together).

- **Context, not the model, closes the gap on this set.** With only table and column names, Haiku answers 13 of 41 correctly; with metric definitions, filters and maturity rules it answers 41 of 41, at about the same cost (more input tokens, mostly cache reads) and latency.
- **The planted traps are the main failure.** 23 of the 28 schema-only failures leave out the test-customer filter and 16 leave out the cancelled-order filter. Inventory questions, which have no such traps, are 7 of 8 correct even without context.
- **Declines need context.** Without the maturity rule the agent answered two of three immature return-rate questions (q010, q023) with provisional numbers. Out-of-range and clarify cases were handled correctly in both modes.
- **Hints miss definition errors.** 4 of 28 failures had no hint: q016 applied both filters but subtracted refunds from net revenue (a different metric definition), q008 returned ids without the requested SKU column, and the two missed declines.
- **The dev set is saturated for `full` on Haiku.** 100% on cases written alongside the context is an optimistic upper bound. The held-out set (written separately) and repeated runs are needed before reading anything into it; Sonnet 5.5 has not been run yet.

### Representative failures (schema_only)

| Case | Question | Got vs. gold | What went wrong |
|---|---|---|---|
| q012 | How many orders did we receive in Q3 2026? | 9,068 vs. 8,150 | Counted every row in `orders`: test customers and cancelled orders included (hints: `missing_test_customer_filter`, `missing_cancelled_filter`) |
| q004 | What was our order return rate last month? | 0.091 vs. 0.143 | Read "last month" as November (the as_of month) instead of October, and counted rejected returns (hints: `time_window_not_literal_or_different`, three missing filters). November is also not yet final, so even the right method would have needed a decline |
| q016 | Net revenue by customer region, October 2026 | APAC 84,182 vs. 90,745 | Filters correct, but net revenue was computed after subtracting refunds; the metric is defined before returns. No hint fired |
