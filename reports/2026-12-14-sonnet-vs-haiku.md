# Eval comparison

| | claude-haiku-5-5 / schema_only | claude-sonnet-5-5 / schema_only | claude-haiku-5-5 / full | claude-sonnet-5-5 / full |
|---|---|---|---|---|
| cases x repeats | 41 x 1 | 41 x 1 | 41 x 1 | 41 x 1 |
| accuracy | 32% | 49% | 100% | 98% |
| always correct / flaky | 13 / 0 | 20 / 0 | 41 / 0 | 40 / 0 |
| accuracy: answer | 24% | 38% | 100% | 97% |
| accuracy: clarify | 100% | 100% | 100% | 100% |
| accuracy: decline_immature | 33% | 100% | 100% | 100% |
| accuracy: decline_out_of_range | 100% | 100% | 100% | 100% |
| accuracy: inventory | 88% | 75% | 100% | 88% |
| accuracy: marketing | 38% | 62% | 100% | 100% |
| accuracy: sales_returns | 12% | 36% | 100% | 100% |
| fail: unnecessary_decline | 0 | 1 | 0 | 0 |
| fail: missed_decline | 2 | 0 | 0 | 0 |
| fail: shape_mismatch | 2 | 1 | 0 | 1 |
| fail: wrong_values | 24 | 19 | 0 | 0 |
| input / output tokens | 125,176 / 42,524 | 121,090 / 21,490 | 279,167 / 39,476 | 279,073 / 20,520 |
| est. cost (USD) | 0.0254 | 0.2865 | 0.0262 | 0.2859 |
| p50 / p95 latency (s) | 7.1 / 10.8 | 5.0 / 7.6 | 6.0 / 10.3 | 5.3 / 7.7 |

## Per case

| case | claude-haiku-5-5 / schema_only | claude-sonnet-5-5 / schema_only | claude-haiku-5-5 / full | claude-sonnet-5-5 / full |
|---|---|---|---|---|
| q001 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q002 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q003 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q004 | 0/1 wrong_values | 0/1 unnecessary_decline | 1/1 | 1/1 |
| q005 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q006 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q007 | 1/1 | 1/1 | 1/1 | 1/1 |
| q008 | 0/1 shape_mismatch | 0/1 shape_mismatch | 1/1 | 0/1 shape_mismatch |
| q009 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q010 | 0/1 missed_decline | 1/1 | 1/1 | 1/1 |
| q011 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q012 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q013 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q014 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q015 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q016 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q017 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q018 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q019 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q020 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q021 | 1/1 | 1/1 | 1/1 | 1/1 |
| q022 | 1/1 | 1/1 | 1/1 | 1/1 |
| q023 | 0/1 missed_decline | 1/1 | 1/1 | 1/1 |
| q024 | 1/1 | 1/1 | 1/1 | 1/1 |
| q025 | 1/1 | 1/1 | 1/1 | 1/1 |
| q026 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q027 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q028 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q029 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q030 | 1/1 | 0/1 wrong_values | 1/1 | 1/1 |
| q031 | 1/1 | 1/1 | 1/1 | 1/1 |
| q032 | 1/1 | 1/1 | 1/1 | 1/1 |
| q033 | 1/1 | 1/1 | 1/1 | 1/1 |
| q034 | 1/1 | 1/1 | 1/1 | 1/1 |
| q035 | 1/1 | 1/1 | 1/1 | 1/1 |
| q036 | 1/1 | 1/1 | 1/1 | 1/1 |
| q037 | 1/1 | 1/1 | 1/1 | 1/1 |
| q038 | 0/1 wrong_values | 1/1 | 1/1 | 1/1 |
| q039 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |
| q040 | 0/1 shape_mismatch | 0/1 wrong_values | 1/1 | 1/1 |
| q041 | 0/1 wrong_values | 0/1 wrong_values | 1/1 | 1/1 |

## Held-out set

20 cases written by a separate agent from the case-format spec and not looked at during development. Only the aggregates below are published; the questions and gold SQL stay outside this repository. All runs at commit `c51906e`, one repeat each.

| | Haiku / schema_only | Sonnet / schema_only | Haiku / full | Sonnet / full |
|---|---|---|---|---|
| accuracy | not measured | 55% (11/20) | 95% (19/20) | 100% (20/20) |
| answer | not measured | 5/14 | 14/14 | 14/14 |
| clarify | not measured | 2/2 | 1/2 | 2/2 |
| decline_immature | not measured | 2/2 | 2/2 | 2/2 |
| decline_out_of_range | not measured | 2/2 | 2/2 | 2/2 |
| failures | | wrong_values 8, unnecessary_decline 1 | missed_decline 1 (answered an ambiguous sales question instead of asking) | none |
| by domain | | inventory 100%, marketing 50%, sales_returns 46% | | |
| est. cost (USD) | | 0.13 | 0.015 | 0.16 |
| p50 latency (s) | | 5.5 | 6.8 | 5.6 |

Re-measured with the full context at commit `bed16dd`: Haiku 19/20 ($0.015) and Sonnet 20/20 ($0.163), unchanged; answer-level 19/20 and 20/20. See `2026-12-14-strict-vs-answer-level.md`.

## Findings

Run on 2026-12-14: Claude Sonnet 5.5 and Claude Haiku 5.5, 41 dev cases, one repeat per configuration, effort `medium`. Raw rows: `reports/baselines/claude-{haiku,sonnet}-5-5-*.jsonl`. Cost is API-reported tokens times list price (Sonnet dev runs about $0.57 together).

- **Small model with good context beats large model with schema only.** Haiku with the full context answers 41/41 dev (19/20 held-out) for about $0.026 per 41-case run; Sonnet with only the schema answers 20/41 dev (11/20 held-out) for about $0.29. About 11x cheaper and roughly twice as accurate. Context is the bigger lever on this task.
- **A larger model still helps without context, but not on the traps.** Sonnet schema_only beats Haiku schema_only (49% vs. 32%) and handles every decline and clarify case, but 19 of its 21 failures are still wrong values, mostly the same planted traps (missing cancelled-order filter 10, test-customer filter 7, rejected-return filter 5). A model cannot guess business filters that only exist in the context.
- **Without the rule, Sonnet guesses a maturity rule of its own.** It declined q004 ("last month" = October) because late-October returns might still arrive. Under the documented 30-day rule October is final, so this is an unnecessary decline. With the context it answers correctly.
- **With full context both models saturate dev.** Sonnet's only dev "failure" is q008: it returned exactly the right six product ids but not the `sku` column that the gold query also returns, which the question did not ask for. This is a scorer false negative (a projection with fewer columns than gold is not accepted), not an agent error; the scorer is left unchanged so the baselines stay comparable, and loosening it is a follow-up. The regression gate (Haiku full -> Sonnet full) passes with q008 as the one newly failing case.
- **Sonnet is faster and terser, not cheaper.** Sonnet writes about half the output tokens and has lower p50 latency (5.3 s vs. 6.0 s with full context), but costs about 11x per run at list price.
- **Caveats.** One repeat per configuration, so flakiness is not measured; dev cases were written alongside the context, so dev accuracy with `full` is an optimistic upper bound; the held-out set is small (20 cases).
