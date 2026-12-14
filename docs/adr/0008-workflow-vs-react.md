# ADR-0008: Measure a ReAct tool-use loop against the fixed workflow

- **Status**: Accepted
- **Date**: 2026-12-14

## Context

The agent so far is a fixed workflow (ADR-0002): interpret, fetch context, write SQL, check it, run it, answer. Every question goes through the same stages. A common alternative is a ReAct-style loop in which the model is given tools and decides what to call, in what order, and when to stop. The loop can explore (look at the data, try a query, fix it), but it also gives the model more ways to go wrong: skip the context, loop without finishing, or answer from a query it never ran.

Which design is better here is an empirical question. Both have to be measured on the same cases, with the same guardrails and the same scorer, before either is called better.

## Decision

Keep the fixed workflow as the default path and add a ReAct agent (`aae-eval --agent react`) that is measured side by side.

**Tools.** The model gets three tools, all with strict input schemas:

| Tool | What it does |
|---|---|
| `describe_context(domain)` | Returns the same context the workflow uses: schema only or the full semantic context, depending on the context mode |
| `run_sql(sql)` | Runs one query through the same guard and execution limits as the workflow (ADR-0006). Guard rejections and execution errors come back as tool errors the model can react to |
| `submit_answer(decision, domain, sql, answer)` | Ends the run with one of `answer`, `decline_immature`, `decline_out_of_range`, `clarify` |

**Answers must be verified.** For `answer`, the submitted SQL must normalize to a query that already ran successfully through `run_sql` in the same run; otherwise the submission is returned as a tool error. The scored result is therefore always one the agent actually saw, and nothing reaches the user without passing the guard.

**Limits.** At most 8 model calls and 4 failed `run_sql` calls per question. A turn that ends without `submit_answer` gets one reminder. Hitting any limit ends the run with a new failure category, `step_limit`, so runaway loops are counted rather than hidden in `model_error`.

**Forced tool choice is not used.** Current models reject a forced `tool_choice` while thinking is on, so the loop uses `auto` with strict schemas and instructs the model to finish with `submit_answer`.

**Hand-written loop.** The loop is plain Python over the Messages API rather than an SDK tool runner, because every tool call has to be intercepted: guard it, count it, and give it a span. Assistant turns, including thinking blocks, are replayed unchanged. The tool list and system prompt are a fixed cached prefix, and the growing conversation is cached turn by turn.

**Same measurements for both designs.** Every result row records model calls, SQL runs, guard blocks, SQL execution errors, tool calls by name, whether the context was read (ReAct only) and whether a limit stopped the run. Reports show these next to accuracy, cost and latency. ReAct rows also carry a `tool_log`: one entry per tool call with the step, tool, a content-free argument summary (domain, SQL hash and length, decision) and the outcome (`ok`, `guard_block`, `sql_error`, `rejected_unverified_sql`, `submitted`, and whether the same query already ran). It holds no SQL or answer text, so it stays in held-out output and can feed trajectory scoring later.

**Traces.** The root span `aae.ask` carries `aae.agent_kind`. The ReAct agent adds one `aae.llm_call` span per model call and one `aae.tool.<name>` span per tool call, with the same guard and execution child spans as the workflow.

## Alternatives considered

| Option | Why not |
|---|---|
| Replace the workflow with ReAct | Unmeasured; the workflow already saturates the dev set with good context. |
| SDK tool runner | Less code, but intercepting each call for guards, counters and spans is the point here. |
| Let ReAct answer with any SQL | The scored result could differ from what the agent saw, and unguarded SQL could reach the answer. |
| No step limit | A looping agent costs money and never returns; limits make that a visible, scored failure. |

## Consequences

- The comparison isolates the control flow: same model, same context, same guardrails, same cases and scorer. The prompts differ in wording by necessity (one is a tool-use prompt), so small differences in phrasing are not attributed to the design.
- ReAct uses more model calls per question, and each call re-sends a growing conversation, so it costs more per question even with caching.
- The failure taxonomy grows to eight categories (`step_limit`).
- Revisit if one design is clearly better on both held-out accuracy and cost.

## Addendum (2026-12-14): measured result and a gated variant

**Result.** On dev with the full context, the workflow beat the ReAct loop on both models (Haiku 41 vs. 37 of 41, Sonnet 40 vs. 35), and on the Haiku held-out set (19 vs. 17 of 20). The regression gate failed the swap with safety regressions: the loop answered questions it should have clarified (Haiku 1 of 2 clarify cases on dev and 0 of 2 held-out; Sonnet 0 of 2 on dev). It also produced a ReAct-specific failure: submitting the wider exploratory query it read the answer from. Without context the loop's exploration helped Haiku (20 vs. 13) more than Sonnet (21 vs. 20). The first runs also exposed a guard gap (sqlglot `TokenError` escaping as `model_error`), fixed in `guard.py`.

**Gated variant (`--agent react_gated`).** To isolate the cause, one change was added: the workflow's structured interpretation call runs first and decides answer / decline / clarify and the period; only `answer` enters the unchanged tool-use loop, which keeps its own budget of 8 model calls. On Haiku dev with the full context it fixed clarification (2 of 2) and the period error, and the gate from the workflow no longer reports a safety regression. Accuracy stayed at 37 of 41 because the remaining four failures are all the exploratory-query submission. Without context it explored less and scored between the workflow and the plain loop (18 vs. 13 and 20). Telling the loop to submit its final, minimal query is the next change to measure, separately.

**Consequence.** The decision about whether to answer, decline or ask back is a safety boundary and belongs in a fixed, structured step before any tool use; free tool use is useful behind it. The workflow stays the default.
