# ADR-0003: Execution-based scoring against a fixed as_of date

- **Status**: Accepted
- **Date**: 2026-12-13

## Context

Two SQL queries can be textually different and both correct, or nearly identical and answer different questions. Relative questions ("last month", "the last 7 days") change meaning with the wall clock, and recent periods can be incomplete. If the eval does not pin these down, a score change can come from the calendar rather than from the agent.

## Decision

Score answers by executing SQL and comparing normalized results, with every case anchored to the data's `as_of` date.

- Each case in `evals/cases/*.jsonl` carries `as_of`, the resolved `time_window`, the expected behaviour, and comparison rules (`ordered`, `float_rel_tol`).
- Gold SQL uses literal dates, never `CURRENT_DATE`. Results are pinned in `evals/expected/` and checked in CI.
- Comparison (`results.py`) ignores column names and, unless `ordered`, row order; numbers compare with a relative tolerance.
- Metrics with lagging data (return rates) carry `maturity_days`. Questions about immature cohorts are expected to be declined (`decline_immature`), and tests check that answer cases fall outside the maturity window.

## Alternatives considered

| Option | Why not |
|---|---|
| Exact SQL string match | Penalizes harmless differences (aliases, CTE vs subquery) and rewards none of the things that matter. |
| LLM judge on the final answer | Non-deterministic and hard to calibrate for numbers; kept for explanation quality only, later. |
| Resolve relative time at run time | The same case would have different gold answers on different days. |

## Consequences

- A score change can be traced to the agent, the context, or the data fingerprint, never to the date the eval ran.
- Phase 1 comparison is strict on column count and order; an agent that adds a helpful extra column fails. Relaxed column alignment will be added with the Phase 3 scorer and documented in its own ADR.
- Revisit when cases need answers that are not tabular (e.g. explanations), which will need a separate scorer.
