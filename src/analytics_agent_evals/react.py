"""ReAct-style agent: the model chooses its own tool calls (ADR-0008).

The fixed workflow in ``agent.py`` runs the same stages for every question.
Here the model gets three tools and decides what to call and when:

- ``describe_context(domain?)``: the same context the workflow uses (schema only,
  or the full semantic context, depending on the context mode)
- ``run_sql(sql)``: runs one query through the same guard and execution limits;
  guard rejections and execution errors come back as tool errors
- ``submit_answer(decision, domain, sql?, answer)``: ends the run. An ``answer``
  must cite SQL that already ran successfully through ``run_sql`` in this run,
  so the scored result is always one the agent actually saw.

Limits: at most ``max_steps`` model calls and ``max_sql_errors`` failed
``run_sql`` calls; a turn that ends without ``submit_answer`` gets one nudge.
Hitting any limit ends the run with ``stopped = "step_limit"``.

Spans: ``aae.ask`` (root) -> one ``aae.llm_call`` per model call and one
``aae.tool.<name>`` per tool call, so traces line up with the workflow's stages.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

import duckdb

from analytics_agent_evals import telemetry
from analytics_agent_evals.agent import (
    _ROLE,
    AgentConfig,
    AgentResult,
    AnalyticsAgent,
)
from analytics_agent_evals.context import Metrics, Schema
from analytics_agent_evals.guard import ExecutionError, GuardError, check_sql
from analytics_agent_evals.llm import ChatResponse, ToolCall, ToolLLM, TruncatedError

REACT_PROMPT_VERSION = "r1.0"
TOOL_PREVIEW_ROWS = 50
DOMAINS = ["sales_returns", "inventory", "marketing"]
DECISIONS = ["answer", "decline_immature", "decline_out_of_range", "clarify"]

_TASK = """You answer the user's question with the tools below.
- describe_context returns the tables and whatever definitions are available. Read it
  before writing SQL.
- run_sql runs one DuckDB SELECT statement and returns the columns and the first rows.
  Only the listed tables are allowed. One statement, no comments, no DDL/DML.
- submit_answer ends your work. Call it exactly once, as your last action.

Decide one of:
- answer: the question can be answered from the data as defined
- decline_immature: the numbers exist but are not final yet under the definitions
- decline_out_of_range: the period has no data
- clarify: the question is too ambiguous to answer without guessing

For answer, `sql` must be a query you already ran successfully with run_sql. It must
return exactly the columns needed: grouping columns first, then the metric value(s);
no extra columns, no rounding, literal dates for the resolved period. `answer` is one to
three sentences for a business user that state the period and any definition choices.
For the other decisions, leave `sql` empty and explain briefly in `answer`."""

_NUDGE = "You have not called submit_answer. Finish now by calling submit_answer."

TOOLS: list[dict[str, Any]] = [
    {
        "name": "describe_context",
        "description": (
            "Return the warehouse context: tables and columns, plus metric definitions, "
            "filters and rules when available. Optionally narrow to one domain."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "domain": {
                    "type": "string",
                    "enum": [*DOMAINS, "all"],
                    "description": "One domain, or all.",
                }
            },
            "required": ["domain"],
            "additionalProperties": False,
        },
    },
    {
        "name": "run_sql",
        "description": (
            "Run one read-only DuckDB SELECT statement through the SQL guardrails and "
            "return the columns, row count and the first rows."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string", "description": "One SELECT statement."}},
            "required": ["sql"],
            "additionalProperties": False,
        },
    },
    {
        "name": "submit_answer",
        "description": "Submit the final decision and answer. Call exactly once, last.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "decision": {"type": "string", "enum": DECISIONS},
                "domain": {"type": "string", "enum": [*DOMAINS, "unknown"]},
                "sql": {
                    "type": "string",
                    "description": "For answer: a query that already ran successfully. "
                    "Otherwise an empty string.",
                },
                "answer": {"type": "string"},
            },
            "required": ["decision", "domain", "sql", "answer"],
            "additionalProperties": False,
        },
    },
]


@dataclass
class ReactConfig(AgentConfig):
    max_steps: int = 8
    max_sql_errors: int = 4


@dataclass
class _Ran:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool


class _Limit(Exception):
    pass


def _sql_hash(sql: str) -> str:
    return hashlib.sha256(sql.encode()).hexdigest()[:12]


class ReactAgent(AnalyticsAgent):
    agent_kind = "react"
    prompt_version = REACT_PROMPT_VERSION

    _calls_before_loop = 0

    def __init__(
        self,
        llm: ToolLLM,
        con: duckdb.DuckDBPyConnection,
        schema: Schema,
        metrics: Metrics,
        config: ReactConfig | None = None,
    ) -> None:
        super().__init__(llm, con, schema, metrics, config or ReactConfig())  # type: ignore[arg-type]
        self.config: ReactConfig

    # -- tools ------------------------------------------------------------------
    def _tool_describe_context(self, args: dict[str, Any], r: AgentResult) -> str:
        domain = args.get("domain")
        r.read_context = True
        text = self._context(domain if domain in DOMAINS else None)
        span = _current()
        span.set_attribute("aae.domain", domain or "all")
        span.set_attribute("aae.context.chars", len(text))
        return text

    def _tool_run_sql(self, args: dict[str, Any], r: AgentResult, ran: dict[str, _Ran]) -> str:
        sql = args.get("sql") or ""
        span = _current()
        span.set_attribute("aae.sql.hash", _sql_hash(sql))
        r.sql_runs += 1
        try:
            normalized = self._guard(sql)
            out = self._execute(sql)
        except (GuardError, ExecutionError) as e:
            msg = f"{type(e).__name__}: {e}"
            r.attempt_errors.append(msg)
            r.tool_log[-1]["outcome"] = "guard_block" if isinstance(e, GuardError) else "sql_error"
            span.set_attribute("aae.guard.rejected", isinstance(e, GuardError))
            span.set_attribute("aae.error_type", type(e).__name__)
            failures = sum(x.startswith(("GuardError", "ExecutionError")) for x in r.attempt_errors)
            if failures >= self.config.max_sql_errors:
                raise _Limit(f"{failures} failed run_sql calls") from e
            raise ToolError(msg) from e
        rows = [list(row) for row in out.result.rows]
        repeat = normalized in ran  # the same normalized query already ran in this run
        ran[normalized] = _Ran(out.result.columns, rows, out.truncated)
        r.tool_log[-1].update(outcome="ok", rows=len(rows), repeat=repeat)
        span.set_attribute("aae.rows", len(rows))
        return json.dumps(
            {
                "columns": out.result.columns,
                "row_count": len(rows),
                "truncated": out.truncated,
                "rows": rows[:TOOL_PREVIEW_ROWS],
            },
            default=str,
        )

    def _tool_submit_answer(
        self, args: dict[str, Any], r: AgentResult, ran: dict[str, _Ran]
    ) -> str:
        decision = args.get("decision")
        if decision not in DECISIONS:
            raise ToolError(f"decision must be one of {DECISIONS}")
        r.domain = args.get("domain")
        if r.interpretation is None:  # the gated variant keeps its decision step's record
            r.interpretation = {"domain": r.domain, "decision": decision}
        r.answer = args.get("answer")
        _current().set_attribute("aae.decision", decision)
        if decision == "answer":
            sql = args.get("sql") or ""
            try:
                normalized = check_sql(sql, self.allowed_tables)
            except GuardError as e:
                r.tool_log[-1]["outcome"] = "rejected_invalid_sql"
                raise ToolError(f"submitted SQL is not valid: {e}") from e
            if normalized not in ran:
                r.tool_log[-1]["outcome"] = "rejected_unverified_sql"
                raise ToolError(
                    "submitted SQL has not run successfully in this session; "
                    "run it with run_sql first, then submit the same query"
                )
            got = ran[normalized]
            r.sql, r.columns, r.rows, r.truncated = sql, got.columns, got.rows, got.truncated
        r.decision = decision
        r.tool_log[-1]["outcome"] = "submitted"
        return "submitted"

    # -- loop -------------------------------------------------------------------
    def _chat(self, messages: list[dict[str, Any]], system: str, r: AgentResult) -> ChatResponse:
        if len(r.served_models) - self._calls_before_loop >= self.config.max_steps:
            raise _Limit(f"reached {self.config.max_steps} model calls")
        with telemetry.stage("aae.llm_call", **{"aae.step": len(r.served_models) + 1}) as span:
            resp = self.llm.chat(system=system, messages=messages, tools=TOOLS)  # type: ignore[attr-defined]
            r.usage += resp.usage
            r.served_models.append(resp.model)
            span.set_attribute("aae.stop_reason", resp.stop_reason or "")
            span.set_attribute("aae.tool_calls", len(resp.tool_calls))
            span.set_attribute("gen_ai.usage.output_tokens", resp.usage.output_tokens)
        if resp.stop_reason == "max_tokens":
            raise TruncatedError("model call hit max_tokens")
        return resp

    def _dispatch(
        self, call: ToolCall, r: AgentResult, ran: dict[str, _Ran]
    ) -> tuple[dict[str, Any], bool]:
        """Run one tool call; return its tool_result block and whether it ended the run."""
        r.tool_calls[call.name] = r.tool_calls.get(call.name, 0) + 1
        r.tool_sequence.append(call.name)
        entry: dict[str, Any] = {"step": len(r.served_models), "tool": call.name, **_summary(call)}
        r.tool_log.append(entry)
        with telemetry.stage(f"aae.tool.{call.name}"):
            try:
                if call.name == "describe_context":
                    content = self._tool_describe_context(call.input, r)
                elif call.name == "run_sql":
                    content = self._tool_run_sql(call.input, r, ran)
                elif call.name == "submit_answer":
                    content = self._tool_submit_answer(call.input, r, ran)
                else:
                    raise ToolError(f"unknown tool {call.name!r}")
            except ToolError as e:
                entry.setdefault("outcome", "error")
                err = {"type": "tool_result", "tool_use_id": call.id, "content": str(e)}
                return {**err, "is_error": True}, False
        entry.setdefault("outcome", "ok")
        done = call.name == "submit_answer"
        return {"type": "tool_result", "tool_use_id": call.id, "content": content}, done

    def _run(self, question: str, r: AgentResult) -> None:
        self._loop(question, r)

    def _loop(self, first_message: str, r: AgentResult) -> None:
        r.read_context = False
        self._calls_before_loop = len(r.served_models)
        system = f"{_ROLE.format(as_of=self.schema.as_of.isoformat())}\n\n{_TASK}"
        messages: list[dict[str, Any]] = [{"role": "user", "content": first_message}]
        ran: dict[str, _Ran] = {}
        nudged = False
        try:
            while True:
                resp = self._chat(messages, system, r)
                messages.append({"role": "assistant", "content": resp.content})
                if not resp.tool_calls:
                    if resp.stop_reason not in ("end_turn", "stop_sequence", None):
                        raise RuntimeError(f"model stopped with {resp.stop_reason}")
                    if nudged:
                        raise _Limit("ended without submit_answer after a nudge")
                    nudged = True
                    messages.append({"role": "user", "content": _NUDGE})
                    continue
                results = []
                # Run everything else first so a same-turn run_sql counts for submit_answer.
                order = sorted(resp.tool_calls, key=lambda c: c.name == "submit_answer")
                for call in order:
                    result, done = self._dispatch(call, r, ran)
                    if done:
                        return
                    results.append(result)
                by_id = {x["tool_use_id"]: x for x in results}
                messages.append({"role": "user", "content": [by_id[c.id] for c in resp.tool_calls]})
        except _Limit as e:
            r.decision = "error"
            r.stopped = "step_limit"
            r.error = f"step_limit: {e}"
        finally:
            r.attempts = r.sql_runs


class GatedReactAgent(ReactAgent):
    """ReAct with the workflow's decision step in front (ADR-0008, addendum).

    One structured interpretation call, identical to the workflow's (same prompt,
    same context), decides answer / decline / clarify and resolves the period
    before any tool is offered. Declines and clarifications end there; only
    ``answer`` enters the tool-use loop, which receives the interpretation and
    keeps its own budget of ``max_steps`` model calls.
    """

    agent_kind = "react_gated"
    prompt_version = "rg1.0"

    def _run(self, question: str, r: AgentResult) -> None:
        interp = self._interpret(question, r)
        r.domain = interp.domain
        r.interpretation = interp.model_dump(mode="json")
        if interp.decision != "answer":
            r.read_context = False  # describe_context was not called (no loop ran)
            r.decision = interp.decision
            r.answer = interp.rationale
            return
        decided = interp.model_dump_json(exclude={"rationale", "decision"})
        self._loop(
            f"{question}\n\nAlready decided: this question will be answered. "
            f"Interpretation (use this period and domain): {decided}",
            r,
        )


def _summary(call: ToolCall) -> dict[str, Any]:
    """Content-free summary of a tool call's arguments."""
    a = call.input or {}
    if call.name == "describe_context":
        return {"domain": a.get("domain")}
    if call.name == "run_sql":
        sql = a.get("sql") or ""
        return {"sql_hash": _sql_hash(sql), "sql_chars": len(sql)}
    if call.name == "submit_answer":
        sql = a.get("sql") or ""
        return {
            "decision": a.get("decision"),
            "domain": a.get("domain"),
            "sql_hash": _sql_hash(sql) if sql else None,
        }
    return {}


class ToolError(Exception):
    """Returned to the model as an ``is_error`` tool result."""


def _current():
    from opentelemetry import trace

    return trace.get_current_span()
