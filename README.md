# analytics-agent-evals

An evaluation-first analytics agent over structured business data. The agent answers questions like *"What was our return rate last month?"* against a warehouse; the harness around it measures whether the answer is **actually right**, by executing SQL and comparing results, and blocks regressions in CI.

> **Status: Phase 1 of 5.** The synthetic warehouse, the metric context, and the first 10 evaluation cases with gold SQL are done and tested. The agent itself, the MCP server, and the scorer come next (see [Roadmap](#roadmap)). No accuracy numbers are reported yet because nothing has been measured yet.

## Why

Text-to-SQL demos usually stop at "the query ran". Teams that put an analytics agent in front of real users run into a different set of problems:

- **Same words, different metric.** "Return rate" can be per unit or per order; "channel" can mean the storefront or the marketing channel; test accounts and cancelled orders quietly inflate numbers.
- **Moving targets.** "Last month" depends on when you ask, and the most recent period is often incomplete (returns arrive weeks after orders).
- **Silent regressions.** A prompt or context tweak that fixes one question can break three others, and nobody notices until a stakeholder does.

This project treats those as the core problem: define the metrics precisely, pin every question to a fixed point in time, score by executed results, and make the score a CI gate.

## What is here (Phase 1)

| Piece | Where | What it does |
|---|---|---|
| Synthetic warehouse | `src/analytics_agent_evals/datagen.py` | Seeded generator for 9 tables in 3 domains (sales & returns, inventory, marketing), ~33k orders, `as_of` 2026-11-30, with planted traps ([ADR-0001](docs/adr/0001-synthetic-data.md)) |
| Semantic context | `context/schema.yaml`, `context/metrics.yaml` | Table grain, column meanings, joins, and 8 metric definitions with filters, date columns and maturity rules |
| Eval cases | `evals/cases/dev.jsonl` | 10 questions with resolved time windows and expected behaviour (`answer` or `decline_immature`) |
| Gold SQL + pinned results | `evals/gold_sql/`, `evals/expected/` | Reference queries and their results, plus a data fingerprint |
| Result comparison | `src/analytics_agent_evals/results.py` | Normalizes and compares result sets by value ([ADR-0003](docs/adr/0003-execution-based-eval-fixed-as-of.md)) |
| Locked-down warehouse | `src/analytics_agent_evals/warehouse.py` | In-memory DuckDB with external access disabled and configuration locked |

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
| q003 | Category whose return rate rose most, Sep → Oct | comparison, planted signal |
| q004 | Order return rate "last month" | relative time against `as_of` |
| q005 | Top 5 return reasons by units, Q3 | return-date window, ordered top-k |
| q006 | AOV by channel, "last 7 days" | relative time, ratio metric |
| q007 | Stockout rate by warehouse region, November | inventory domain |
| q008 | Products out of stock in every warehouse on 11-30 | set condition |
| q009 | ROAS by marketing channel, October | cross-domain join, period alignment |
| q010 | Unit return rate for November orders | should **decline**: cohort is immature |

## Quickstart

Requires [uv](https://docs.astral.sh/uv/). No API key needed for anything in Phase 1. From Phase 2, live agent runs read `ANTHROPIC_API_KEY` from a local `.env` (git-ignored); tests never call the API.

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

## Design decisions

- [ADR-0001](docs/adr/0001-synthetic-data.md) Synthetic warehouse with planted traps
- [ADR-0002](docs/adr/0002-plain-python-agent-loop.md) Plain Python agent loop, no framework
- [ADR-0003](docs/adr/0003-execution-based-eval-fixed-as-of.md) Execution-based scoring against a fixed `as_of` date
- [ADR-0004](docs/adr/0004-model-choice.md) Model choice and eval budget
- [ADR-0005](docs/adr/0005-opentelemetry-tracing.md) OpenTelemetry tracing from Phase 2

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Synthetic data, metric context, 10 gold cases, reproducibility | **done** |
| 2 | Baseline agent (schema only), structured output, SQL guardrails, MCP server, OpenTelemetry tracing | next |
| 3 | ~40 cases with a held-out split, scorer and failure taxonomy, baseline vs. context comparison, CI gate | planned |
| 4 | Two-stage eval (domain routing, then answer), versioned results report | planned |
| 5 | Failure triage runner, trace dashboards (Langfuse) | optional |

## Limitations

- All data is synthetic. Absolute values are meaningless outside this repo.
- Phase 1 comparison requires the same column count and order as the gold result; relaxed alignment comes with the Phase 3 scorer.
- Not measured yet: agent accuracy, latency, token cost. They will be reported only once measured.

## License

MIT
