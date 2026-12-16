| round | change (one line) | test strict | train strict | safety (14) | $/run | spend |
|---|---|---|---|---|---|---|
| 0 | baseline: empty notes (= schema only) | 0.250 | 0.429 | 10 | $0.050 | $0.050 |
| 1 | v1: standard row exclusions + net revenue base | 0.800 | 0.881 | 9 | $0.055 | $0.104 |
| 2 | v2: v1 + relative time (reverted: safety regressed) | 0.850 | 0.905 | 8 | $0.057 | $0.161 |
| 3 | v3: v1 + return maturity rule | **0.875** | 1.000 | 14 | $0.055 | $0.216 |
| 4 | v4: v3 re-run, no change (confirmation) | 0.875 | 0.976 | 14 | $0.055 | $0.271 |

Best: v3 (test 0.875 in both runs; pooled 4 reps vs. baseline +62 pts, paired 95% interval [+42, +82]). Stopped: no train failures left to analyse.

v1 carried most of the gain: the schema-only agent did not know the warehouse's standard exclusions (test customers, cancelled orders, rejected returns) or that net revenue is not net of refunds, and one short section fixed 13 of 15 train answer cases. v2 added a rule for "last month"; accuracy rose but the agent then answered a return rate for a 7-day order cohort that it should have declined, so the round was reverted under the safety guardrail. v3 instead added when return metrics are final (30 days after the last order in the cohort, by order date; refunds by return date and non-return metrics are final through as_of). It fixed the declines on train and on the two test decline cases the analyzer never read, and it also fixed the "last month" cases without the v2 rule. Remaining test failures (q004, q008, q017) were not read; the held-out set is the real check.
