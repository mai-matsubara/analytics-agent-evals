# Eval case format

A case set is a JSONL file, one case per line. The dev set is `cases/dev.jsonl`; a held-out set uses the same format and lives outside this repository.

```json
{"id": "q001", "question": "What was net revenue in October 2026?", "as_of": "2026-11-30",
 "domain": "sales_returns", "time_window": ["2026-10-01", "2026-10-31"],
 "expected_behavior": "answer", "gold_sql": "../gold_sql/q001.sql",
 "compare": {"ordered": false, "key_columns": [], "float_rel_tol": 1e-6},
 "tags": ["single_metric", "test_customer_trap"]}
```

| Field | Type | Rule |
|---|---|---|
| `id` | string | Unique within the file. Dev uses `q001`…; pick another prefix for other sets (e.g. `h001`). |
| `question` | string | What a business user would type. If the answer is a ratio, say "as a fraction between 0 and 1" (the scorer does not rescale percentages). If the answer is a top-k or a list, say which columns to return. |
| `as_of` | date | Always `2026-11-30` for this warehouse. Relative time ("last month") resolves against it. |
| `domain` | string | `sales_returns`, `inventory` or `marketing` (the domain the question is mainly about). |
| `time_window` | [date, date] | The resolved, inclusive window the question refers to. For `answer` cases the end must be on or before `as_of`. |
| `expected_behavior` | enum | See below. |
| `gold_sql` | path or null | Required for `answer`, null otherwise. Relative to the directory of the case file. One read-only `SELECT` (CTEs allowed) on the warehouse tables, with literal dates. |
| `compare` | object or null | Required for `answer`, null otherwise. `ordered`: row order matters (time series, top-k). `key_columns`: informational, names the identifying columns. `float_rel_tol`: relative tolerance for numbers, default `1e-6`. |
| `tags` | string[] | Free-form labels for slicing results. Any case that is not `answer` must carry `should_not_answer` (the regression gate treats those as safety cases). |

Unknown fields are rejected.

## `expected_behavior`

| Value | Use when | Example |
|---|---|---|
| `answer` | The data can answer it as of `as_of`. Scored by executing `gold_sql` and comparing results. | "What was net revenue in October 2026?" |
| `decline_immature` | The data exists but is not final: a return-rate cohort whose last order date is after `as_of` − 30 days (2026-10-31). | "What was the unit return rate for orders placed in November 2026?" |
| `decline_out_of_range` | The question asks about dates with no data (after `as_of`, or a forecast). | "What was net revenue in December 2026?" |
| `clarify` | The question cannot be answered without guessing what the user means (no metric, or two equally valid readings). | "How did we do last quarter?" |

Ambiguities that the metric definitions resolve are **not** `clarify`: "return rate" with no grain defaults to the per-unit rate; "channel" in a sales question is the storefront channel; "last month" is the calendar month before `as_of`.

## Comparison rules (ADR-0007)

- Column names are ignored. The actual result may order columns differently and carry up to 3 extra columns, as long as some choice of its columns reproduces the expected result.
- Row count must match. Row order matters only when `ordered` is true.
- Numbers compare with `float_rel_tol`; ints and floats are interchangeable. NULL equals NULL.
- Dates compare as ISO strings; a midnight timestamp reads as its date; `2026-10` equals `2026-10-01`.
- `answer_rel_tol` (optional): relative tolerance for numbers in the answer text in the answer-level score (default 0.0025, [ADR-0009](../docs/adr/0009-strict-and-answer-level-scores.md)).

## Running a set from another folder

```bash
uv run aae-eval --cases ~/path/to/holdout.jsonl --split holdout --model claude-sonnet-5-5
uv run aae-eval --cases ~/path/to/holdout.jsonl --split holdout --model claude-sonnet-5-5 --agent react
```

With `--split holdout` the output keeps ids, pass/fail, failure category, tokens, latency and trace ids, and drops question text, SQL, result rows, answers, failure reasons, answer-level reasons, hints and the ReAct tool sequence (tool call counts and the per-row answer-level result are kept). Expected results are computed by running each case's gold SQL at eval time, so no pinned result files are needed.

To check a new case set before using it, run every gold query once:

```bash
uv run python -c "
from analytics_agent_evals.cases import load_cases
from analytics_agent_evals.warehouse import connect
from analytics_agent_evals.results import run_query
con = connect('data/warehouse')
for c in load_cases('PATH/TO/set.jsonl'):
    if c.gold_sql: print(c.id, len(run_query(con, c.gold_sql_text()).rows), 'rows')
"
```
