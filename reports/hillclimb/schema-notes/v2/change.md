# v2: relative time resolves to the previous complete period

Analyzer (fresh, train traces only). 5 failing train reps remain; 4 of them (q011, q029, both reps) read "last month" as the month containing as_of, with the grader hint time_window_not_literal_or_different, while the agent already reads "last quarter" as the previous quarter. q022 rep0 is variance (rep1 declined correctly). Maximum train gain is 2 cases, below the ~3-case test noise floor on its own; kept as one general convention (relative periods) that is likely to recur. One example sentence was cut as redundant (de-fluff).

**Result: not kept.** Train 0.881 -> 0.905, test 0.80 -> 0.85 (within noise of v1), but the safety guardrail regressed: q022 (train, decline_immature) passed 2/2 at baseline, 1/2 at v1, 0/2 at v2; with "last N days" defined, the agent answered a return rate for a cohort that is not final. Reverted to v1; the relative-time rule is re-tried after the maturity rule (round 4).
