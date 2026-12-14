# ADR-0004: Model choice and eval budget

- **Status**: Accepted
- **Date**: 2026-12-13

## Context

Eval runs are repeated many times while iterating on context and prompts, and model non-determinism means some runs should be repeated. Cost per full run decides how often we can afford to measure.

## Decision

Use Claude Sonnet 5.5 (`claude-sonnet-5-5`) for the main configuration and Claude Haiku 5.5 (`claude-haiku-5-5`) as the comparison model and for fast inner-loop iteration. The model id is recorded on every result row.

Planning estimate (list prices at the time of writing; assumes ~10k input and ~2k output tokens per case, 40 cases x 3 configurations per full run):

| Model | Approx. cost per full run |
|---|---|
| Sonnet 5.5 | ~$5 |
| Haiku 5.5 | ~$0.25 |

Prompt caching of the stable schema/context prefix and the Batch API should reduce this further. These are estimates; measured token counts and cost will replace them once the agent exists.

## Alternatives considered

| Option | Why not |
|---|---|
| Largest model only | ~2x the cost per run and risks hiding the effect of context behind a ceiling. |
| Smallest model only | Cheap, but results would mostly reflect model capacity rather than context design. |

## Consequences

- Enables a "small model + good context vs. larger model + schema only" comparison.
- Two models means two sets of numbers to keep honest in the report.
- Revisit if measured per-run cost is far above the estimate, or if Haiku already saturates the eval.
