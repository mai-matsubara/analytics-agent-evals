# analytics-agent-evals

**Evaluate an AI agent and gate its changes before it reaches users.** This repository is an evaluation harness: execution-based scoring, a failure taxonomy, a regression gate with safety checks, a dev / held-out split, and per-call traces. The agent under test answers business questions (*"What was our return rate last month?"*) over a data warehouse, which makes "right" checkable: run the SQL, compare the numbers, and check whether the agent should have answered at all.

![How a change to the agent is evaluated before it ships: eval cases run through the agent and SQL guardrails; a deterministic scorer checks behaviour, a strict result match and an answer-level match; a regression gate passes or blocks the change; every question is traced.](docs/img/harness-overview.svg)

**▶ [30-second demo: the agent as an MCP tool in Claude Desktop](#mcp-server)** · **[Slides: the results in eight pages](https://mai-matsubara.github.io/slides/analytics-agent-evals/)**

> **Status: Phase 4 of 5.** Two agent designs (a fixed workflow and a ReAct tool-use loop) and two models (Claude Haiku 5.5, Claude Sonnet 5.5) measured on 41 dev cases and a 20-case held-out set. One run per configuration so far. Everything except live model runs works offline.

## The headline result: fixed workflow vs. ReAct

![Three agent designs compared: the fixed workflow decides answer, decline or clarify first; plain ReAct lets the model pick tools with no decision step and answered ambiguous questions, failing the gate; ReAct gated puts the decision step first and the safety failures are gone.](docs/img/agent-designs.svg)

Same model, same context, same SQL guardrails, same cases and scorer. Only the control flow differs:

- **Workflow**: one structured call decides *answer / decline / ask to clarify* and resolves the period; then the harness writes, checks and runs SQL in fixed stages.
- **ReAct**: the model gets three tools (`describe_context`, `run_sql`, `submit_answer`) and decides what to call and when to stop. Answers must cite SQL that already ran.
- **ReAct, gated**: the workflow's decision step first; only *answer* enters the ReAct loop.

Each question is scored twice: **strict** (the agent's result table matches the gold result) and **answer-level** (the answer text states the gold values). See [two scores](#two-scores-one-gate) below.

| Full context | Dev (41): strict / answer-level | Dev clarify | Held-out (20): strict / answer-level | Held-out clarify | Cost per 41-case run | Gate vs. workflow (dev) |
|---|---|---|---|---|---|---|
| Haiku, workflow | **41 / 41** | 2 / 2 | **19 / 19** | 1 / 2 | $0.026 | (baseline) |
| Haiku, ReAct | 37 / 39 | 1 / 2 | 17 / 18 | **0 / 2** | $0.035 | **FAIL, safety regression** |
| Haiku, ReAct gated | 37 / **41** | 2 / 2 | 17 / **19** | 1 / 2 | $0.037 | FAIL, no safety regression |
| Sonnet, workflow | **40 / 41** | 2 / 2 | **20 / 20** | 2 / 2 | $0.29 | (baseline) |
| Sonnet, ReAct | 35 / 37 | **0 / 2** | 17 / 18 | **0 / 2** | $0.53 | **FAIL, two safety regressions** |

What this shows:

1. **The deciding factor was a safety judgment, not SQL skill.** Given tools and no decision step, both models answered questions they should have asked about ("How did we do last quarter?", "Which channel performed best?"), picking an interpretation themselves: plain ReAct asked back on 0 of 2 held-out clarify cases on both models. Pooled over both models and both case sets, the loop without a decision step asked back on 1 of 8 clarify cases and the workflow on 7 of 8 (one-sided Fisher exact p = 0.005). Sonnet also read "last month" as the current month despite the rule in the context it had just read. At answer level, every question plain ReAct still gets wrong is one of these judgment errors.
2. **The gate caught it.** An accuracy comparison alone shows a drop of 10 to 12 points but not why; the gate's safety check names the cases where the agent answered instead of clarifying, and blocks the swap.
3. **Moving the decision into a fixed step closed the gap.** The gated variant matches the workflow at answer level (41 vs. 41 on dev, 19 vs. 19 held-out) and has no safety regression. On dev its remaining strict failures are all evidence shape: it read the right answer off a wider exploratory query and submitted that query. On the held-out set it also misses one decline case, the same miss the workflow has there. Asking it to submit the final, minimal query is the next single change to measure.
4. **Without context, free exploration helps a small model.** With only table and column names, Haiku ReAct found the planted traps by looking at the data (20 of 41 vs. 13 for the workflow, at 2.3x the cost; +17 points [0, +34] strict, +27 [+12, +41] at answer level); Sonnet gained little (21 vs. 20, within noise).

Reports: [Haiku](reports/2026-12-14-workflow-vs-react-haiku.md), [Sonnet](reports/2026-12-14-workflow-vs-react-sonnet.md), [gated variant](reports/2026-12-14-react-gated-haiku.md), [strict vs. answer-level](reports/2026-12-14-strict-vs-answer-level.md). Decision records: [ADR-0008](docs/adr/0008-workflow-vs-react.md), [ADR-0009](docs/adr/0009-strict-and-answer-level-scores.md).

**How sure are these differences?** Each configuration ran once, so the intervals below resample cases (paired bootstrap, 95%) and understate run-to-run noise. On dev, ReAct vs. the workflow with the full context is −10 points [−20, −2] for Haiku and −12 [−24, 0] for Sonnet; the context effect (+68 [+54, +83]) dwarfs every agent-design effect. On the 20 held-out cases, the paired intervals are as follows:

- Haiku workflow: 0.95 [0.76, 0.99].
- Haiku ReAct and the gated variant: 0.85 [0.64, 0.95] each.
- Every difference from the workflow is within noise. ReAct and the gated variant are each −10 [−25, 0] strict, and the gated variant is ±0 at answer level.

The held-out set points the same way as dev but cannot separate the designs on its own. The clarify result above is the one that holds when pooled. Details: [eval audit](reports/2026-12-16-eval-audit.md).

### Two scores, one gate

The strict score checks the evidence: the agent's result table must match the gold result. It fails answers that are right for the person asking but shaped differently (a ranked list instead of the top item, product ids instead of SKUs). The answer-level score checks the final answer text instead, without a model: every gold value must appear, numbers within 0.25% or correctly rounded to the digits stated, and the answer / decline / clarify decision judged exactly as in strict. Reporting both separates wrong answers from differently shaped evidence.

The gate stays on strict, because answer-level is looser in ways that hide real errors. On dev it credited four answers from a query that missed a filter but rounded to the right figure, and two false passes where the answer gave a wrong headline number and stated the gold number as an alternative ("We received 8,506 orders in Q3 2026 … Excluding cancelled orders would give 8,150."). Answer-level is printed next to the gate result, not used to pass changes.


### Checked against a published eval checklist

The eval was audited against the eval health checklist in the Claude Code `claude-api` skill (case design, harness, metrics, grader, and whether it can detect the change being measured). [Full audit](reports/2026-12-16-eval-audit.md).

- **Found and fixed:**
  - API errors and truncated responses were scored as wrong answers. They are now marked per row, left out of accuracy, and make the gate ask for a re-run. This had happened once during development and was caught by hand.
  - The served model is now checked on every call.
  - Added oracle and null-baseline tests.
  - Added confidence intervals (`aae-ci`; the gate shows the interval of the accuracy difference).
- **Found and confirmed:**
  - Nine gold answers re-derived with independently written SQL all match.
  - A constant decline scores at most 7%.
  - No error rows in any published run.
- **Found, left for the next paid run:**
  - Most conclusions rest on one run per configuration.
  - The clarify claim rests on 8 cases.
  - One case does not name the columns it expects.
  - With the schema-only context, the agent cannot see edits to the context files, so an automated context hillclimb on that setting needs its own editable file. (Added: `--context-mode schema_notes`, used below.)

### Three ways to give the agent context

Same agent and the same small model (Haiku, fixed workflow). Only what the agent is told about the data changes.

| Context | Who wrote it | Size | Dev | Held-out (20) |
|---|---|---|---|---|
| Schema only: table and column names | — | ~100 words | 32% (13/41) | 35% |
| **Schema + notes written by an automated loop** | an AI analyzer, from graded practice questions | ~300 words | **88%** (test half) | **93%** |
| Full context: metric definitions, filters, caveats | written by hand with the data | ~1,100 words | 100% (41/41) | 95% |

- **Run counts:** the held-out runs for schema only and for the notes are 2 runs each; full context is 1 run.
- **Dev for full context is optimistic:** dev was written alongside the full context.
- **The notes recover almost all of the gap.** They are under a third of the size of the hand-written context and took about $0.27 to produce.
- **They were not guessed from nothing.** See how below.

### How the notes were produced: a hillclimb with a train / test / held-out split

The loop followed the hillclimb procedure in the same `claude-api` skill. It works like supervised learning, except that what changes is a text file, [`context/notes.md`](context/notes.md), instead of model weights.

| Supervised learning | This loop |
|---|---|
| Labelled training data | 21 practice ("train") cases, drawn at random from dev. Each graded run shows the agent's SQL and answer, the expected value, the expected behaviour, and the scorer's hints (e.g. `missing_test_customer_filter`). |
| Validation set | The other 20 dev cases ("test"). Scored every round to decide what to keep; never shown to the analyzer. |
| Test set | The 20 held-out cases. Written separately, measured once at the end, aggregates only. |
| Gradient step | A fresh AI analyzer reads the train runs and proposes one change to the notes. |

A change was kept only if both of these held:
- train and test both improved;
- the 14 cases that should be declined or clarified did not regress.

The analyzer worked the rules out from the graded examples:
- **Row exclusions:** the scorer's hints named them.
- **Net revenue does not subtract refunds:** the expected value equalled the agent's number plus exactly the refund total.
- **A 30-day cutoff for return metrics:** a 7-day-old order cohort was expected to be declined, and a 30-day-old one answered.

| Round | Change to the notes | Train | Test | Decline/clarify (of 14) |
|---|---|---|---|---|
| 0 | empty (same prompt as schema only) | 43% | 25% | 10 |
| 1 | standard row exclusions, net revenue base | 88% | 80% | 9 |
| 2 | + relative dates (**reverted**: answered a period it should decline) | 90% | 85% | 8 |
| 3 | + when return metrics are final | 100% | **88%** | 14 |
| 4 | round 3 re-run, no change | 98% | 88% | 14 |

- **Test (never read by the analyzer):** 25% → 88%, paired +62 points [+42, +82].
- **Held-out (never seen by the loop or the session running it):** 35% [18, 57] → 93% [73, 98], paired +57 points [+35, +78]. 12 cases were right only with the notes and none only without; the answer-level score moved identically.
- **Generalisation:** the gain carried over almost unchanged, so the notes hold general rules, not memorised answers.
- **What did not improve:** held-out by expected behaviour (runs, empty → notes) is answer 6/28 → 27/28, decline as not final 2/4 → 4/4, decline as out of range 4/4 → 4/4, clarify 2/4 → 2/4. The notes have no rule for clarifying, and no train failure pointed to one.
- **Record:** [report](reports/2026-12-16-hillclimb.md), [per-round record](reports/hillclimb/schema-notes/).

### What this does and does not show

A graded eval set can write most of the context an agent needs, but only the parts the set covers, and a person still has to check the result.

- **The notes only learn rules the cases exercise.** Clarifying never improved because no practice case failed on it. A gap in the eval set becomes a gap in the notes.
- **The domain knowledge does not go away; it moves.** Someone who knows the definitions still has to write the gold SQL. The work shifts from writing definitions to writing graded examples, which is often easier for the people who know the right answers.
- **Inferred rules can be wrong.** The practice cases only placed the return cutoff somewhere between 8 and 30 days; 30 was the analyzer's choice. The notes are short and readable, so a person should review them before relying on them.
- **The held-out check is narrow.** It is 20 cases written by the same author on the same data, so question types unlike the dev set are untested.

In practice: write the core definitions by hand, and use the eval set and a loop like this one to find and fill the gaps.

### Also measured: context vs. model size

With the fixed workflow, a small model with good context beat a large model without it: Haiku with the full context scored 41 of 41 on dev and 19 of 20 held-out for about $0.03 per run; Sonnet with the schema only scored 20 of 41 and 11 of 20 for about $0.29. See [Sonnet vs. Haiku](reports/2026-12-14-sonnet-vs-haiku.md) and [Haiku schema only vs. full](reports/2026-12-14-haiku-schema-only-vs-full.md).

## How the harness works

| Part | What it does | Where |
|---|---|---|
| Execution-based scoring | Runs each case's gold SQL at eval time and compares result sets by value (bounded column alignment, explicit tolerances); checks the behaviour first (*answer*, *decline* because a period is not final, *decline* because there is no data, *clarify*) | `scoring.py`, `results.py`, [ADR-0003](docs/adr/0003-execution-based-eval-fixed-as-of.md), [ADR-0007](docs/adr/0007-scoring-taxonomy-gate-holdout.md) |
| Failure taxonomy | Every failure gets one of 8 categories (`unnecessary_decline`, `missed_decline`, `wrong_decline_type`, `no_valid_sql`, `model_error`, `step_limit`, `shape_mismatch`, `wrong_values`) plus SQL-diff hints such as a missing test-account filter | `scoring.py` |
| Regression gate | `aae-gate baseline candidate` fails on a **safety regression** (a case that should not be answered and was always handled correctly is now answered or misjudged), on more than one newly failing case, or on an accuracy drop above 5 points; rows not scored (API error, truncated response, wrong model served) make it ask for a re-run instead of counting as failures | `gate.py`, `.github/workflows/eval.yml` |
| Dev / held-out split | 41 dev cases in the repo; a 20-case held-out set written separately and kept outside it. `--split holdout` strips questions, SQL, answers and hints from the output, so only aggregates are published | `evals/README.md` |
| Loop statistics and traces | Every result row records model calls, SQL runs, guard blocks, SQL errors, tool calls and `step_limit`; ReAct rows keep a content-free per-call `tool_log`. OpenTelemetry: one trace per question, one span per stage, model call and tool call | `evaluate.py`, `telemetry.py`, [ADR-0005](docs/adr/0005-opentelemetry-tracing.md) |
| Answer-level score | Checks the final answer text against the gold values (deterministic, no model); reported next to strict, not gated; `aae-rescore` adds it to existing runs | `answer_scoring.py`, [ADR-0009](docs/adr/0009-strict-and-answer-level-scores.md) |
| Confidence intervals | `aae-ci A.jsonl B.jsonl ...`: Wilson interval per run, paired bootstrap of differences on the same cases | `stats.py` |
| Comparison reports | `aae-report A.jsonl B.jsonl ...`: accuracy by behaviour, domain and failure category, loop statistics, tokens, cost, latency, per-case results | `report.py`, `reports/` |
| Offline CI | Lint, format and 200+ tests with a scripted model; no API key | `.github/workflows/ci.yml` |

## The agent under test

Text-to-SQL over a synthetic warehouse is the subject because its answers can be checked exactly, and because it has the problems that make agent evaluation hard: the same words mean different metrics ("return rate" per unit or per order; storefront vs. marketing "channel"), relative periods depend on when you ask, recent periods are not final yet, and a prompt change that fixes one question can break three others.

| Piece | What it does | Where |
|---|---|---|
| Synthetic warehouse | Seeded generator: 9 tables in 3 domains (sales & returns, inventory, marketing), ~33k orders, fixed `as_of` 2026-11-30, with planted traps | `datagen.py`, [ADR-0001](docs/adr/0001-synthetic-data.md) |
| Semantic context | Table grain, column meanings, joins, 9 metric definitions with filters, date columns, maturity and relative-time rules; served as `schema_only` (names and types) or `full` | `context/`, `context.py` |
| Fixed workflow | Plain Python: interpret → context → SQL → guard → execute (bounded retries) → answer, with structured outputs | `agent.py`, [ADR-0002](docs/adr/0002-plain-python-agent-loop.md) |
| ReAct loop | Hand-written tool-use loop with strict tool schemas, verified-SQL answers, limits of 8 model calls and 4 failed queries; `react_gated` puts the workflow's decision step in front | `react.py`, [ADR-0008](docs/adr/0008-workflow-vs-react.md) |
| SQL guardrails | sqlglot checks (one query, no DDL/DML, allow-listed tables, no file or environment functions), timeout and row cap, on a locked-down in-memory DuckDB | `guard.py`, `warehouse.py`, [ADR-0006](docs/adr/0006-layered-sql-guardrails.md) |
| MCP server | `ask` (returns the definitions it used), `describe_context`, `run_sql` (guarded) over stdio, all read-only | `mcp_server.py` |
| Models | Claude Haiku 5.5 and Claude Sonnet 5.5 through the Anthropic SDK, prompt caching, explicit effort | `llm.py`, [ADR-0004](docs/adr/0004-model-choice.md) |

### The traps in the data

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

## Quickstart

Requires [uv](https://docs.astral.sh/uv/). Tests and everything below except the live agent run offline with no API key.

```bash
uv sync --locked
uv run aae-generate          # writes data/warehouse/*.parquet (~2 s)
uv run aae-gold              # runs gold SQL, checks it against evals/expected/
uv run pytest -q             # determinism, data invariants, context, gold SQL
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
uv run aae-eval --context-mode full --agent react_gated               # decision step, then the loop
```

Each run writes `reports/runs/<run_id>.jsonl` (one row per case, with `trace_id`) and prints accuracy, tokens and an estimated cost. Compare and gate runs:

```bash
uv run aae-report reports/baselines/claude-haiku-5-5-full.jsonl reports/baselines/claude-haiku-5-5-full-react.jsonl
uv run aae-gate   reports/baselines/claude-haiku-5-5-full.jsonl reports/baselines/claude-haiku-5-5-full-react.jsonl
```

### MCP server

*30-second demo in Claude Desktop (no sound): a clear question, an ambiguous one that it asks back on, then the answer once the user picks.*


https://github.com/user-attachments/assets/e6911eda-cb58-4468-b9c5-d4098e0e0486



```bash
claude mcp add analytics-agent-evals -- uv --directory /path/to/analytics-agent-evals run aae-mcp
```

Any MCP client that launches stdio servers works the same way (`uv --directory <repo> run aae-mcp`). `describe_context` and `run_sql` work without an API key; `ask` needs one.

`ask` returns the answer with its SQL, a preview of the rows and `definitions_used`: the governed definitions behind the answer, copied from `context/` (each metric's description, formula, filters, date column and type, and unit; the resolved period; and, for a term such as *channel* that means different things in different tables, each meaning). A client model can show these next to the answer instead of guessing at definitions the context already settles; the server instructions say so.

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
- [ADR-0009](docs/adr/0009-strict-and-answer-level-scores.md) Strict and answer-level scores side by side

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| 1 | Synthetic data, metric context, 10 gold cases, reproducibility | **done** |
| 2 | Baseline agent (schema only), structured output, SQL guardrails, MCP server, OpenTelemetry tracing | **done** |
| 3 | ~40 cases with a held-out split, scorer and failure taxonomy, baseline vs. context comparison, CI gate | **done** (dev and held-out measured on Haiku and Sonnet) |
| 4 | ReAct tool-use loop and a gated variant measured against the fixed workflow (same cases, guardrails and scorer) | **in progress** (dev and held-out on Haiku and Sonnet; gated variant on Haiku) |
| next | Trajectory scoring from the per-call tool log; prompt-injection cases in the data and questions, added to the gate's safety checks | planned |
| 5 | Failure triage runner, trace dashboards (Langfuse) | optional |

## Limitations

- All data is synthetic. Absolute values are meaningless outside this repo.
- Result comparison aligns columns by value and allows up to 3 extra columns; it does not rescale percentages to fractions, so ratio questions state the unit.
- Gate thresholds are provisional until repeated live runs measure run-to-run noise.
- One run per configuration so far, so run-to-run variance is not measured, and differences of one or two cases may be noise. The dev set was written alongside the context, so `full` accuracy on dev is an optimistic upper bound; the held-out set is small (20 cases) and only its aggregates are published. Held-out numbers for the agent comparison use the full context only; the gated variant has not been run on Sonnet.
- The strict scorer rejects a result with fewer columns than the gold query even when the question did not ask for the missing column (Sonnet full on q008); the answer-level score credits it. The answer-level check matches values independently, so a label paired with the wrong number, or a gold number stated as an alternative, passes.

## License

MIT
