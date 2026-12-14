# ADR-0005: OpenTelemetry tracing from Phase 2

- **Status**: Accepted (implementation lands in Phase 2)
- **Date**: 2026-12-13

## Context

When a case fails, the question is *where*: wrong interpretation, missing context, bad SQL, a guardrail rejection, or a correct query summarized wrongly. Per-case JSONL results say *that* a case failed; they do not show the steps. Adding tracing late means retrofitting IDs through code that was never designed to carry them.

## Decision

Instrument the agent and the eval runner with OpenTelemetry from the first agent version (Phase 2), not as an optional extra at the end.

- One trace per question. Child spans per stage: `interpret`, `retrieve_context`, `generate_sql`, `guard_sql`, `execute_sql`, `answer`.
- Model calls carry attributes from the OpenTelemetry GenAI semantic conventions (model name, input/output token counts, and similar).
- The eval runner opens a span per case; each JSONL result row stores the `trace_id`, so a failing row links to its trace.
- Exporters are chosen by configuration. Default: export nothing (or console only), so tests and CI need no collector. Environment variables point OTLP at a local Jaeger or at Langfuse.
- The JSONL results remain the source of truth for scoring and reports; traces are for diagnosis.

## Alternatives considered

| Option | Why not |
|---|---|
| Custom JSON logging only | Works for one process, but gives no standard viewer and no span timing; re-invents trace IDs. |
| A vendor SDK tied to one tracing UI | Locks the code to one backend; OTLP keeps Jaeger and Langfuse interchangeable. |
| Defer tracing to the last phase | Retrofitting context propagation is more work than building it in, and failure analysis in Phase 3 benefits from it. |

## Consequences

- Each failed case can be opened as a trace showing which stage went wrong and what it cost in tokens and time.
- Adds the OpenTelemetry SDK as a dependency and a small amount of span plumbing in every stage.
- Revisit if span overhead becomes visible in latency measurements, or if the GenAI semantic conventions change incompatibly.
