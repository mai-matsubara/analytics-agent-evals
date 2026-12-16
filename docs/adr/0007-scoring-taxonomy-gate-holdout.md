# ADR-0007: Scoring rules, failure taxonomy, regression gate and held-out split

- **Status**: Accepted
- **Date**: 2026-12-13

## Context

Phase 3 grows the dev set from 10 to 41 cases and turns the score into something a pull request can fail on. Three things had to be fixed first: how lenient result comparison is (too strict and correct answers fail on formatting; too loose and wrong answers pass), how failures are described (a bare "wrong" does not tell you what to fix), and how a held-out set stays unseen by the person and the model tuning the prompt and context.

## Decision

Score deterministically by behaviour and executed result, classify every failure into one of seven categories (an 8th, `step_limit`, was added with [ADR-0008](0008-workflow-vs-react.md)), gate on regressions relative to a stored baseline run, and keep the held-out set outside this repository.

**Comparison** (`results.compare`). Column names are ignored. If the positional comparison fails, the scorer tries matching the expected columns to any choice of the actual columns by value (at most 3 extra columns, at most 5,000 projections). Row count must match exactly. Numbers compare with a relative tolerance per case (default 1e-6). Ratios are not rescaled: 0.25 and 25 are different answers, so questions that want a ratio say "as a fraction between 0 and 1". A midnight timestamp reads as its date and `YYYY-MM` equals `YYYY-MM-01`. Passes that needed alignment are counted (`aligned_passes`) so leniency stays visible.

**Expected result at run time.** The runner executes each case's gold SQL on the same warehouse before scoring. The pinned files in `evals/expected/` remain as a drift check for the dev set (`aae-gold`), but scoring never depends on them, so any case file with its own gold SQL works.

**Failure taxonomy** (`scoring.py`), assigned from the outcome:

| Category | Meaning |
|---|---|
| `unnecessary_decline` | expected an answer; the agent declined or asked to clarify |
| `missed_decline` | expected a decline or clarification; the agent answered |
| `wrong_decline_type` | declined, but not the way the case expects |
| `no_valid_sql` | every SQL attempt was blocked by the guard or failed to run |
| `model_error` | the model call itself failed |
| `step_limit` | the ReAct loop hit a limit or stopped without submitting (added by [ADR-0008](0008-workflow-vs-react.md)) |
| `shape_mismatch` | wrong number of rows or columns |
| `wrong_values` | right shape, wrong values |

On wrong answers the scorer adds *hints* by diffing the agent's SQL against the gold SQL: a missing test-customer, cancelled-order or rejected-return filter; a missing return-date basis; storefront vs. marketing channel confusion; a time window that differs from the resolved one; use of the wall-clock date. Hints are triage aids, not part of the score.

**Regression gate** (`aae-gate baseline.jsonl candidate.jsonl`). Fails when any of: a `should_not_answer` case that was always right in the baseline is wrong on any repeat; more than 1 always-right case becomes never-right; accuracy drops by more than 0.05; or accuracy is below an optional floor. Cases present in only one run are ignored and listed. The offline CI (`ci.yml`) runs tests on every push; the live eval and gate (`eval.yml`) are manual because they cost money and need a secret.

**Held-out split.** The held-out cases and their gold SQL live outside this repository, written by a separate agent and not looked at while tuning the agent. The case file format is the same as the dev set; `gold_sql` paths resolve relative to the case file. `--split holdout` drops question text, SQL, rows, answers, failure reasons and hints from the output, keeping ids, pass/fail, failure category, usage, latency and trace ids. The held-out set is run once per milestone, not while iterating.

## Alternatives considered

| Option | Why not |
|---|---|
| LLM-as-judge for answers | Non-deterministic and itself in need of evaluation; every case here has an exact executable answer |
| Exact positional comparison only (Phase 1 rule) | Fails correct answers that add an id column or reorder columns; measures formatting, not analytics |
| Accept percentages as equal to fractions | Hides a real ambiguity for a business reader; asking for the unit in the question is cheaper and honest |
| Held-out cases in the repo, encrypted or in a hidden folder | Still visible to the agent author and to coding assistants working in the repo |
| Fixed accuracy threshold as the only gate | Hides trades (two fixed, two broken) and treats a missed decline like any other miss |

## Consequences

- A failing row says what went wrong and usually where; the comparison report breaks accuracy down by behaviour, domain and failure category.
- Alignment can, in principle, accept a result whose extra columns happen to contain the right values; capped at 3 extras and reported as `aligned_passes`.
- Gate thresholds are guesses until repeated live runs measure run-to-run noise. Revisit after the first `--repeats 3` run of each configuration; if flaky cases exceed 2, gate on per-case majority instead of any-repeat.

**Later addition.** An answer-level score that checks the final answer text is reported next to this strict score; see [ADR-0009](0009-strict-and-answer-level-scores.md). The gate still uses the strict score.

**Later addition (2026-12-16, eval audit).** Rows that never produced a scorable result (an API error after retries, a response cut off at `max_tokens`, a call served by a different model) are marked with a `status` and left out of accuracy instead of counting as `model_error`; the gate fails with a request to re-run them. The gate also prints the paired bootstrap 95% interval of the accuracy difference, for information. See `reports/2026-12-16-eval-audit.md`.
