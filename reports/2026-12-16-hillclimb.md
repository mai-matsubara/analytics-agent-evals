# Hillclimb: Haiku, schema only, plus an editable notes file (2026-12-16)

**Setup**
- Procedure: the hillclimb procedure in the Claude Code `claude-api` skill (`shared/evals/eval-hillclimb.md`).
- Subject: the fixed workflow on `claude-haiku-5-5` with `--context-mode schema_notes`. This mode shows the table and column list plus a free-form notes file, `context/notes.md`.
- What the loop could change: the notes file only.
- Off-limits: agent code and prompts, `context/*.yaml`, cases, gold SQL, scorers, the gate, the model and API parameters.

**Checks before round 1**
- **Wiring:** with empty notes, the prompt is byte-identical to `schema_only` (test in `tests/test_audit.py`). Written notes reach the prompt and change `context_version`.
- **Empty notes reproduce the stored baseline:** 15 and 13 of 41 in two runs, against a stored 13 of 41. One run matches it case for case; the other differs on 2 cases.
- **Split:** random, stratified by answer/non-answer and domain (seed 20261216). 21 train and 20 test cases.
- **Baseline balance:** train 43% vs. test 25%, unpaired difference -18 [-37, +2]. The interval includes 0, so the split was kept.
- **Noise floor:** about ±15 points on a paired test difference at 2 runs per case (about 3 cases). Headroom was 75 points.

**Loop**
- Each round, a fresh analyzer (a subagent) read only train transcripts (`results.jsonl` rows and traces) and proposed one change. It never saw test cases, gold SQL or context files.
- Each transcript includes the scorer's line: expected value, expected behaviour and SQL-diff hints such as `missing_test_customer_filter`. The rules in the notes were worked out from these graded examples, much as a supervised model learns from labelled data.
- Every round ran all 41 cases twice.
- A change was kept only if train and test both improved and the 14 decline/clarify cases did not regress.

| Round | Change | Train strict | Test strict | Test answer-level | Decline/clarify | Run cost |
|---|---|---|---|---|---|---|
| 0 | empty notes | 0.429 | 0.250 [0.11, 0.47] | 0.350 | 10/14 | $0.050 |
| 1 | standard row exclusions (test customers, cancelled orders, rejected returns); net revenue is net of discounts, not refunds | 0.881 | 0.800 [0.58, 0.92] | 0.850 | 9/14 | $0.055 |
| 2 | v1 + relative dates ("last month" = previous calendar month) — **reverted** | 0.905 | 0.850 [0.64, 0.95] | 0.900 | 8/14 | $0.057 |
| 3 | v1 + return maturity (cohort return metrics final 30 days after the last order) — **kept** | 1.000 | 0.875 [0.67, 0.96] | 0.900 | 14/14 | $0.055 |
| 4 | v3 re-run, no change | 0.976 | 0.875 [0.67, 0.96] | 0.925 | 14/14 | $0.055 |

Intervals are Wilson 95% over 40 test runs.

**Headline**
- Test strict: 0.25 → 0.875, pooling v3 and its re-run (4 runs per case).
- Paired difference vs. baseline: +62 points, 95% interval [+42, +82].
- v3 vs. v1 alone is +8 [-5, +22]: within noise on test. Its clear effect is on the guardrail (9 → 14 of 14).
- Total spend: $0.27 (ceiling $2), plus $0.061 for the held-out check.

**Why each change**
- **v1:**
  - 13 of 15 failing train answer cases carried a missing-filter hint from the scorer.
  - Four more subtracted refunds from net revenue. The expected value showed this wrong: it equals the agent's number plus exactly the refund total.
- **v2:**
  - Two train cases read "last month" as the month containing as_of.
  - The rule fixed them, but it also made the agent answer a return rate for a 7-day order cohort that should be declined. That case went from 1 of 2 to 0 of 2, so the round was reverted.
- **v3:**
  - Every wrong answer on that case justified itself with "data is complete through as_of". The notes now say when return metrics are final, and which metrics the rule does not cover.
  - The cutoff (30 days) is pinned only to between 8 and 30 days by train cases. 30 is the usual return window.
  - It also fixed the "last month" cases without the v2 rule. Once a November cohort cannot be answered, the agent picks October.
  - On test, the two decline cases the analyzer never read went from 0 of 4 to 4 of 4 runs.

**Not done**
- The loop stopped because train has no failures left to read.
- The three remaining test failures were not opened (q004, q008, q017; q029 failed once in the re-run).
- Test was used to pick the winner among three candidates. The re-run guards against a lucky draw but not against selection.
- The held-out set is the independent check.

**Held-out**
- Setup: run outside this repo on the 20 held-out cases × 2 runs, empty notes (`schema_only`) vs. the final notes (`schema_notes`). The notes file was byte-checked against v3. Only aggregates came back.
- Health: no errors, truncated responses or served-model mismatches. Cost $0.061 for both runs.
- Strict accuracy: 0.350 [0.181, 0.567] → 0.925 [0.731, 0.982].
- Paired difference: +57 points [+35, +78]. 12 cases right only with the notes, none only without. Answer-level identical.
- By expected behaviour (runs, empty → notes):
  - answer: 6/28 → 27/28
  - decline, not final: 2/4 → 4/4
  - decline, out of range: 4/4 → 4/4
  - clarify: 2/4 → 2/4
- Reading:
  - The gain on test (+62) carried over to the held-out set (+57) almost unchanged.
  - The 30-day maturity rule also worked on held-out cases.
  - Clarify stayed where it was: the notes say nothing about it, and the loop never saw a clarify failure on train.

**Record:** [`reports/hillclimb/schema-notes/`](hillclimb/schema-notes/)
- `_state.json`: the split.
- One folder per round, each with `change.md`, `change.patch`, `notes.md`, results and traces.
- `narrative.md`.
- `report.html`, the per-case view from the skill's lite report builder.
