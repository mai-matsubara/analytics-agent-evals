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

### First measurement (2026-12-13, Haiku 5.5, `full` context)

Five dev cases through the eval runner (q001, q003, q007, q010, q024; 5/5 correct) and two questions through the MCP `ask` tool. Cost is token counts reported by the API times the list prices in `llm.py`, not an invoice.

| Path | Questions | Input (uncached / cache read / cache write) | Output | Cost | p50 latency |
|---|---|---|---|---|---|
| Eval runner | 5 | 2,668 / 19,461 / 8,492 | 4,251 | $0.0036 | 6.1 s |
| MCP `ask` | 2 | 798 / 11,161 / 0 | 1,716 | $0.0011 | 1.6 s and 8.0 s |

About $0.0007 per answered question on Haiku, roughly a third of the planning figure (~$0.002 per case-run), mainly because prompt caching serves most input tokens and output averaged ~850 tokens instead of 2k. Extrapolated (not measured): a 41-case run costs about $0.03 on Haiku and, at 20x the per-token price, roughly $0.6 on Sonnet 5.5; three configurations on Sonnet would be about $1.8.

### Model comparison (2026-12-14, 41 dev cases, one run each)

| | Haiku 5.5 | Sonnet 5.5 |
|---|---|---|
| `schema_only` accuracy / cost per run | 13/41, $0.025 | 20/41, $0.29 |
| `full` accuracy / cost per run | 41/41, $0.026 | 40/41, $0.29 |
| held-out `full` (20 cases) | 19/20, $0.015 | 20/20, $0.16 |

Measured Sonnet cost per 41-case run (~$0.29) is about half of the extrapolation above, because Sonnet writes about half as many output tokens as Haiku. Haiku with the full context is about 11x cheaper than Sonnet with the schema only and more accurate on both dev and held-out, so context matters more than model size on this task. Haiku saturates dev with the full context, which meets the revisit condition below: dev alone can no longer separate the models, so model decisions lean on the held-out set and on harder cases. Full numbers in `reports/2026-12-14-sonnet-vs-haiku.md`.

## Alternatives considered

| Option | Why not |
|---|---|
| Largest model only | ~2x the cost per run and risks hiding the effect of context behind a ceiling. |
| Smallest model only | Cheap, but results would mostly reflect model capacity rather than context design. |

## Consequences

- Enables a "small model + good context vs. larger model + schema only" comparison.
- Two models means two sets of numbers to keep honest in the report.
- Revisit if measured per-run cost is far above the estimate, or if Haiku already saturates the eval.
