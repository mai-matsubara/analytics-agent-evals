# Architecture Decision Records

One file per decision that shaped the project. Format: `0000-template.md`.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-synthetic-data.md) | Generate a synthetic warehouse with planted traps instead of using a public dataset | Accepted |
| [0002](0002-plain-python-agent-loop.md) | Plain Python control loop on the Anthropic SDK, no agent framework | Accepted |
| [0003](0003-execution-based-eval-fixed-as-of.md) | Score by executed results, resolve relative time against a fixed `as_of` | Accepted |
| [0004](0004-model-choice.md) | Sonnet 5.5 as the main configuration, Haiku 5.5 as the comparison and inner-loop model | Accepted |
| [0005](0005-opentelemetry-tracing.md) | OpenTelemetry tracing from Phase 2 (one trace per question, GenAI attributes, pluggable OTLP exporter) | Accepted |
| [0006](0006-layered-sql-guardrails.md) | Layered SQL guardrails: locked connection, sqlglot policy, bounded execution | Accepted |
| [0007](0007-scoring-taxonomy-gate-holdout.md) | Lenient-but-visible result comparison, a 7-category failure taxonomy (8 since ADR-0008), a baseline-relative regression gate, and a held-out set kept outside the repo | Accepted |
| [0008](0008-workflow-vs-react.md) | Measure a ReAct tool-use loop against the fixed workflow on the same cases, guardrails and scorer; add the `step_limit` failure category | Accepted |
| [0009](0009-strict-and-answer-level-scores.md) | Report a strict (result table) and an answer-level (answer text) score side by side; gate on strict only | Accepted |
