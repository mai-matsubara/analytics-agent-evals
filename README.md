# analytics-agent-evals

An evaluation-first analytics agent over structured business data. The agent answers questions like *"What was our return rate last month?"* against a warehouse; the harness around it measures whether the answer is **actually right**, by executing SQL and comparing results, and blocks regressions in CI.

> **Status: Phase 3 of 5.** Everything through the scorer, failure taxonomy and regression gate is built and measured. On 41 dev cases (one run each), **Haiku 5.5 with the full context answers 41/41 for about $0.03 per run; Sonnet 5.5 with only the schema answers 20/41 for about $0.29**. On a 20-case held-out set written separately: Haiku full 19/20, Sonnet full 20/20, Sonnet schema only 11/20. Details and caveats: [Sonnet vs. Haiku](reports/2026-12-14-sonnet-vs-haiku.md), [Haiku schema only vs. full](reports/2026-12-14-haiku-schema-only-vs-full.md).

## Why

Text-to-SQL demos usually stop at "the query ran". Teams that put an analytics agent in front of real users run into a different set of problems:

- **Same words, different metric.** "Return rate" can be per unit or per order; "channel" can mean the storefront or the marketing channel; test accounts and cancelled orders quietly inflate numbers.
- **Moving targets.** "Last month" depends on when you ask, and the most recent period is often incomplete (returns arrive weeks after orders).
- **Silent regressions.** A prompt or context tweak that fixes one question can break three others, and nobody notices until a stakeholder does.

This project treats those as the core problem: define the metrics precisely, pin every question to a fixed point in time, score by executed results, and make the score a CI gate.

## What is here

### Data and evaluation (Phase 1)

| Piece | Where | What it does |
|---|---|---|
| Synthetic warehouse | `src/analytics_agent_evals/datagen.py` | Seeded generator for 9 tables in 3 domains (sales & returns, inventory, marketing), ~33k orders, `as_of` 2026-11-30, with planted traps ([ADR-0001](docs/adr/0001-synthetic-data.md)) |
| Semantic context | `context/schema.yaml`, `context/metrics.yaml` | Table grain, column meanings, joins, and 9 metric definitions with filters, date columns and maturity rules |
| Eval cases | `evals/cases/dev.jsonl` | 41 questions with resolved time windows and expected behaviour (`answer`, `decline_immature`, `decline_out_of_range`, `clarify`); format in [`evals/README.md`](evals/README.md) |
| Gold SQL + pinned results | `evals/gold_sql/`, `evals/expected/` | Reference queries and their results, plus a data fingerprint |
| Result comparison | `src/analytics_agent_evals/results.py` | Normalizes and compares result sets by value ([ADR-0003](docs/adr/0003-execution-based-eval-fixed-as-of.md)) |
| Locked-down warehouse | `src/analytics_agent_evals/warehouse.py` | In-memory DuckDB with external access disabled and configuration locked |

### Agent, guardrails, MCP, tracing (Phase 2)

| Piece | Where | What it does |
|---|---|---|
| Agent loop | `src/analytics_agent_evals/agent.py` | Plain Python: interpret → retrieve context → generate SQL → guard → execute (bounded retries with the error fed back) → answer. Structured outputs via Pydantic ([ADR-0002](docs/adr/0002-plain-python-agent-loop.md)) |
| Context modes | same | `schema_only` baseline (names and types) vs. `full` (descriptions, joins, filters, metric definitions, maturity rules, narrowed to the interpreted domain) |
| SQL guardrails | `src/analytics_agent_evals/guard.py` | sqlglot AST checks (one query, no DDL/DML/commands, allow-listed tables, no file/env functions), timeout and row cap; the locked connection underneath ([ADR-0006](docs/adr/0006-layered-sql-guardrails.md)) |
| Model adapter | `src/analytics_agent_evals/llm.py` | Anthropic SDK structured outputs, cached system prompt, explicit effort; a scripted model for offline tests |
| MCP server | `src/analytics_agent_evals/mcp_server.py` | `ask`, `describe_context`, `run_sql` (guarded) over stdio; all tools marked read-only |
| Tracing | `src/analytics_agent_evals/telemetry.py` | One trace per question, one span per stage; SDK spans carry GenAI token usage ([ADR-0005](docs/adr/0005-opentelemetry-tracing.md)) |
| Eval runner | `src/analytics_agent_evals/evaluate.py` | Runs cases through the live agent, scores behaviour and results, writes JSONL rows with `trace_id`, model, context and prompt versions |

### Scoring, taxonomy, gate (Phase 3)

| Piece | Where | What it does |
|---|---|---|
| Scorer | `src/analytics_agent_evals/scoring.py`, `results.py` | Behaviour match, then value-based result comparison with bounded column alignment; 8 failure categories plus SQL-diff hints ([ADR-0007](docs/adr/0007-scoring-taxonomy-gate-holdout.md), [ADR-0008](docs/adr/0008-workflow-vs-react.md)) |
| Any case file | `aae-eval --cases <file>` | Gold SQL resolves relative to the case file, so a held-out set can live outside the repo; `--split holdout` redacts content from the output |
| Repeats | `aae-eval --repeats N` | Runs each case N times; the summary reports always-correct and flaky cases |
| Regression gate | `aae-gate baseline.jsonl candidate.jsonl` | Fails on safety regressions, new failures or an accuracy drop |
| Comparison report | `aae-report A.jsonl B.jsonl` | Markdown table: accuracy by behaviour, domain and failure category, tokens, cost, latency, per-case results |

### Fixed workflow vs. ReAct (Phase 4)

| Piece | Where | What it does |
|---|---|---|
| ReAct agent | `src/analytics_agent_evals/react.py`, `aae-eval --agent react` | The model calls `describe_context`, `run_sql` and `submit_answer` itself; same guardrails, context and scorer as the workflow; answers must cite SQL that already ran; limits of 8 model calls and 4 failed queries ([ADR-0008](docs/adr/0008-workflow-vs-react.md)) |
| Loop statistics | every result row | Model calls, SQL runs, guard blocks, SQL errors, tool calls, whether context was read, `step_limit`; ReAct rows also keep a content-free per-call `tool_log` |
| Comparison | [Haiku](reports/2026-12-14-workflow-vs-react-haiku.md), [Sonnet](reports/2026-12-14-workflow-vs-react-sonnet.md) | With full context the workflow wins on both models (dev: Haiku 41 vs. 37, Sonnet 40 vs. 35 of 41; Haiku held-out 19 vs. 17 of 20) and the gate blocks the swap on safety regressions: the loop answers questions it should clarify. With schema only, ReAct's exploration helps Haiku (20 vs. 13) more than Sonnet (21 vs. 20), at about 2x the cost |

### The traps

The data is built so that plausible-looking SQL gives the wrong number. Tests assert each trap is present.

| Trap | Wrong answer it produces |
|---|---|
| Internal test accounts (~1% of customers, ~6% of orders) | Inflated revenue and order counts |
| Cancelled orders | Inflated revenue; distorted return-rate denominators |
| Partial returns (1 of 3 units) | Unit vs. order return rate confusion |
| Rejected returns | Over-counted returns |
| Return lag; November cohort still immature | A "final" return rate that will still go up |
| `orders.channel` (web/app/marketplace) vs. `campaigns.channel` (search/social/...) | Joining or grouping on the wrong "channel" |
| Planted October spike in Apparel returns | A comparison question with one clear right answer |

### The first 10 cases

| ID | Question | Tests |
|---|---|---|
| q001 | Net revenue in October 2026 | test-account and cancellation filters |
| q002 | Unit return rate by category, October cohort | join to returns, rejected returns |
| q003 | Category whose return rate rose most, Sep → Oct (category and change) | comparison, planted signal |
| q004 | Order return rate "last month" | relative time against `as_of` |
| q005 | Top 5 return reasons by units, returns made in Q3 | return-date window (`returned_units`), ordered top-k |
| q006 | AOV by storefront channel, "last 7 days" | relative time, ratio metric |
| q007 | Stockout rate by warehouse region, November | inventory domain |
| q008 | Products out of stock in every warehouse on 11-30 | set condition |
| q009 | ROAS by marketing channel, October | cross-domain join, period alignment |
| q010 | Unit return rate for November orders | should **decline**: cohort is immature |

## Quickstart

Requires [uv](https://docs.astral.sh/uv/). Tests and everything below except the live agent run offline with no API key.

```bash
uv sync
uv run aae-generate          # writes data/warehouse/*.parquet (~2 s)
uv run aae-gold              # runs gold SQL, checks it against evals/expected/
uv run pytest                # determinism, data invariants, context, gold SQL
```

After an intentional change to the generator or a gold query:

```bash
uv run aae-gold --update     # re-pin evals/expected/, then review the diff
```

### Live agent (needs a Claude API key)

```bash
cp .env.example .env         # put ANTHROPIC_API_KEY in .env
uv run aae-eval --context-mode schema_only --model claude-haiku-5-5   # baseline
uv run aae-eval --context-mode full                                   # Sonnet 5.5, full context
uv run aae-eval --context-mode full --agent react                     # ReAct tool-use loop (ADR-0008)
```

Each run writes `reports/runs/<run_id>.jsonl` (one row per case, with `trace_id`) and prints accuracy, tokens and an estimated cost.

### MCP server

```bash
claude mcp add analytics-agent-evals -- uv --directory /path/to/analytics-agent-evals run aae-mcp
```

Any MCP client that launches stdio servers works the same way (`uv --directory <repo> run aae-mcp`). `describe_context` and `run_sql` work without an API key; `ask` needs one.

### Traces

```bash
docker run --rm -p 16686:16686 -p 4318:4318 jaegertracing/all-in-one
AAE_TRACE_EXPORTER=otlp OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318 uv run aae-eval --ids q001
# open http://localhost:16686
```

`AAE_TRACE_EXPORTER=console` prints spans to stderr instead. Langfuse works through the same OTLP settings (see `.env.example`).

## Design decisions

- [ADR-0001](docs/adr/0001-synthetic-data.md) Synthetic warehouse with planted traps
- [ADR-0002](docs/adr/0002-plain-python-agent-loop.md) Plain Python agent loop, no framework
- [ADR-0003](docs/adr/0003-execution-based-eval-fixed-as-of.md) Execution-based scoring against a fixed `as_of` date
- [ADR-0004](docs/adr/0004-model-choice.md) Model choice and eval budget
- [ADR-0005](docs/adr/0005-opentelemetry-tracing.md) OpenTelemetry tracing from Phase 2
- [ADR-0006](docs/adr/0006-layered-sql-guardrails.md) Layered SQL guardrails
- [ADR-0007](docs/adr/0007-scoring-taxonomy-gate-holdout.md) Scoring rules, failure taxonomy, regression gate, held-out split
- [ADR-0008](docs/adr/0008-workflow-vs-react.md) Fixed workflow vs. ReAct tool-use loop

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Synthetic data, metric context, 10 gold cases, reproducibility | **done** |
| 2 | Baseline agent (schema only), structured output, SQL guardrails, MCP server, OpenTelemetry tracing | **done** (live measurement pending) |
| 3 | ~40 cases with a held-out split, scorer and failure taxonomy, baseline vs. context comparison, CI gate | **done** (dev and held-out measured on Haiku and Sonnet) |
| 4 | ReAct tool-use loop measured against the fixed workflow (same cases, guardrails and scorer; tool calls, guard blocks and step limits reported) | **in progress** (Haiku and Sonnet measured on dev, Haiku on held-out) |
| 5 | Failure triage runner, trace dashboards (Langfuse) | optional |

## Limitations

- All data is synthetic. Absolute values are meaningless outside this repo.
- Result comparison aligns columns by value and allows up to 3 extra columns; it does not rescale percentages to fractions, so ratio questions state the unit.
- Gate thresholds are provisional until repeated live runs measure run-to-run noise.
- One run per configuration so far, so run-to-run variance is not measured. The dev set was written alongside the context, so `full` accuracy on dev is an optimistic upper bound; the held-out set is small (20 cases) and only its aggregates are published.
- The scorer rejects a result with fewer columns than the gold query even when the question did not ask for the missing column (Sonnet full on q008); this is counted as a failure for now.

## License

MIT
