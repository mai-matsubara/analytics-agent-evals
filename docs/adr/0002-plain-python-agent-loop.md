# ADR-0002: Plain Python agent loop, no framework

- **Status**: Accepted
- **Date**: 2026-12-13

## Context

The agent's job is narrow: interpret the question, pick context, write SQL, validate it, run it, answer with evidence, and retry a bounded number of times. The point of the project is to measure that loop precisely, so every step has to be visible in traces and reproducible across runs.

## Decision

Write the control loop in plain Python on the official Anthropic SDK, with Pydantic types for inputs and outputs. The loop is implemented in Phase 2; this ADR fixes the choice early so the eval harness does not depend on a framework's abstractions.

## Alternatives considered

| Option | Why not |
|---|---|
| LangGraph | Adds a graph runtime and state model for a loop with ~5 steps; harder to show exactly which prompt and context reached the model. |
| Agent SDKs with built-in tools | Built-in file/shell tools are the opposite of what a guarded SQL agent needs. |

## Consequences

- Every step is a function we can unit-test and trace; the whole loop fits on one screen.
- We write our own retry and tool-dispatch code (small, but ours to maintain).
- Revisit if the agent grows branching sub-workflows (e.g. multi-step investigations) where an explicit graph would be clearer than code.
