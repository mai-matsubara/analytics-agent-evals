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

## Amendment (2026-12-13): definitions tightened after an independent gold review

A second agent re-solved q001–q009 from the questions and definitions alone, without seeing the gold SQL, and matched every answer; it also declined q010. The gold queries were right. The review found places where the *definitions or questions* allowed a different reasonable reading, so a correct agent could be scored wrong. Changes:

1. **Maturity boundary is inclusive and stated as a formula.** A cohort is final iff its last order date `<= as_of - maturity_days`. With `as_of` 2026-11-30 and 30 days, October (ending 10-31) is final and November is not. We kept October on the boundary on purpose rather than moving `as_of`: the boundary is exactly where an off-by-one reading shows up, and the explicit formula plus example removes the ambiguity. A test pins this (`test_maturity_boundary_is_inclusive`).
2. **Immature cohorts are declined, not reported as provisional.** The earlier wording ("do not report the rate as final") allowed a provisional answer, which contradicted q010's `decline_immature` label.
3. **New metric `returned_units`**, dated by `returns.return_date`, and q005 now says "for returns made in Q3 2026". Both the definition and the question name the date basis.
4. **q003 states its output shape** ("Return the category and the change in rate"). Comparison stays strict; relaxed column alignment is still planned for the Phase 3 scorer.
5. **q004 lost the `ambiguous_grain` tag**: "order return rate" is not ambiguous. A separate case for the default grain ("What was our return rate last month?", answered per unit) will be added in Phase 3.
6. **q006 says "storefront channel".** We chose wording over also accepting `clarify`: accepting two behaviours makes the case score less informative, and the storefront-vs-marketing ambiguity is still exercised by q009 (marketing channel) and the schema descriptions. A dedicated `clarify` case can be added in Phase 3.

None of these changed a gold result; `evals/expected/` is unchanged. The context version hash changes, so runs before and after are distinguishable.
