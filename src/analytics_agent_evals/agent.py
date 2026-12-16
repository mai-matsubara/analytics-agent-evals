"""The analytics agent: a plain Python control loop (ADR-0002).

    interpret -> retrieve_context -> [generate_sql -> guard_sql -> execute_sql] x N -> answer

Each stage is an OpenTelemetry span under one ``aae.ask`` trace (ADR-0005).
Model calls happen inside ``interpret``, ``generate_sql`` and ``answer``; the
Anthropic SDK adds an ``anthropic.messages.create`` child span with token usage.

Two context modes are the first comparison axis:

- ``schema_only`` (baseline): table and column names with types, nothing else
- ``full``: the versioned semantic context (descriptions, joins, filters, metric
  definitions, maturity rules), narrowed to the interpreted domain for SQL
"""

from __future__ import annotations

import datetime as dt
import hashlib
import time
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import duckdb
from pydantic import BaseModel, Field

from analytics_agent_evals import telemetry
from analytics_agent_evals.context import (
    Metrics,
    Schema,
    context_version,
    render_full,
    render_schema_only,
)
from analytics_agent_evals.guard import ExecutionError, GuardError, check_sql, execute_guarded
from analytics_agent_evals.llm import LLM, TruncatedError, Usage

PROMPT_VERSION = "p2.0"
ANSWER_PREVIEW_ROWS = 50


class ContextMode(StrEnum):
    SCHEMA_ONLY = "schema_only"
    # Schema only plus a free-form notes file (``AgentConfig.notes_path``). The notes
    # start empty and are the one artifact an automated hillclimb edits; with empty
    # notes the prompt is identical to SCHEMA_ONLY.
    SCHEMA_NOTES = "schema_notes"
    FULL = "full"


DomainName = Literal["sales_returns", "inventory", "marketing", "unknown"]
Decision = Literal["answer", "decline_immature", "decline_out_of_range", "clarify"]


class Interpretation(BaseModel):
    domain: DomainName = Field(description="Data domain the question is about.")
    metrics: list[str] = Field(description="Metric names or measures the question asks for.")
    time_start: dt.date | None = Field(description="Resolved first day of the period, or null.")
    time_end: dt.date | None = Field(description="Resolved last day of the period, or null.")
    decision: Decision = Field(description="Whether to answer, decline, or ask to clarify.")
    rationale: str = Field(description="One or two sentences explaining the decision.")


class SqlDraft(BaseModel):
    sql: str = Field(description="A single DuckDB SELECT statement.")
    assumptions: list[str] = Field(description="Interpretation choices the SQL makes.")


class FinalAnswer(BaseModel):
    answer: str = Field(description="Short answer for a business user, citing the numbers.")


_ROLE = """You are an analytics agent answering business questions over a DuckDB warehouse.
Data is complete through the as_of date {as_of} (UTC). Resolve every relative period
("last month", "last 7 days") against as_of, never against today's date. Periods after
as_of have no data."""

_INTERPRET_TASK = """Task: interpret the user's question. Choose the domain, the measures, and the
resolved period. Decide:
- answer: the question can be answered from the data as defined
- decline_immature: the numbers exist but are not final yet under the definitions
- decline_out_of_range: the period has no data
- clarify: the question is too ambiguous to answer without guessing"""

_SQL_TASK = """Task: write one DuckDB SELECT statement that answers the question.
Rules:
- Use only the tables listed. One statement, no comments, no DDL/DML.
- Return exactly the columns needed: grouping columns first, then the metric value(s).
  Do not add extra columns. Do not round values.
- Use literal dates for the resolved period."""

_ANSWER_TASK = """Task: answer the question in one to three sentences using only the query result.
State the period and any definition choices (for example unit-based vs order-based)."""


def _system(task: str, context: str, as_of: dt.date) -> str:
    return f"{_ROLE.format(as_of=as_of.isoformat())}\n\n{context}\n\n{task}"


@dataclass
class AgentConfig:
    context_mode: ContextMode = ContextMode.FULL
    notes_path: Path | None = None  # read by SCHEMA_NOTES on every question
    max_attempts: int = 3
    max_rows: int = 1_000
    timeout_s: float = 10.0


@dataclass
class AgentResult:
    question: str
    decision: str
    domain: str | None = None
    interpretation: dict[str, Any] | None = None
    sql: str | None = None
    columns: list[str] = field(default_factory=list)
    rows: list[list[Any]] = field(default_factory=list)
    truncated: bool = False
    answer: str | None = None
    attempts: int = 0
    attempt_errors: list[str] = field(default_factory=list)
    error: str | None = None
    usage: Usage = field(default_factory=Usage)
    model: str | None = None
    served_models: list[str] = field(default_factory=list)
    context_mode: str = ""
    context_version: str = ""
    prompt_version: str = PROMPT_VERSION
    trace_id: str | None = None
    latency_ms: int = 0
    # Loop statistics, comparable across the workflow and the ReAct agent (ADR-0008)
    agent_kind: str = "workflow"
    steps: int = 0  # model calls
    sql_runs: int = 0  # SQL statements submitted to the guard
    guard_blocks: int = 0  # rejected by the guard before execution
    sql_errors: int = 0  # passed the guard, failed or timed out when executed
    tool_calls: dict[str, int] = field(default_factory=dict)
    tool_sequence: list[str] = field(default_factory=list)
    # ReAct only: one entry per tool call, content-free (no SQL or answer text) so it
    # survives held-out redaction: step, tool, argument summary, outcome.
    tool_log: list[dict[str, Any]] = field(default_factory=list)
    read_context: bool | None = None  # ReAct only: did the model call describe_context
    stopped: str | None = None  # "step_limit" when a loop limit ended the run

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AnalyticsAgent:
    agent_kind = "workflow"
    prompt_version = PROMPT_VERSION

    def __init__(
        self,
        llm: LLM,
        con: duckdb.DuckDBPyConnection,
        schema: Schema,
        metrics: Metrics,
        config: AgentConfig | None = None,
    ) -> None:
        self.llm = llm
        self.con = con
        self.schema = schema
        self.metrics = metrics
        self.config = config or AgentConfig()
        self.allowed_tables = set(schema.tables)
        self.context_version = context_version()
        if self.config.context_mode is ContextMode.SCHEMA_NOTES:
            notes = self._notes()
            digest = hashlib.sha256(notes.encode()).hexdigest()[:8] if notes else "empty"
            self.context_version += f"+notes:{digest}"

    # -- context ----------------------------------------------------------------
    def _notes(self) -> str:
        path = self.config.notes_path
        return path.read_text().strip() if path and path.exists() else ""

    def _context(self, domain: str | None) -> str:
        if self.config.context_mode is ContextMode.SCHEMA_ONLY:
            return render_schema_only(self.schema)
        if self.config.context_mode is ContextMode.SCHEMA_NOTES:
            notes = self._notes()
            schema = render_schema_only(self.schema)
            return f"{schema}\n\n# Notes\n{notes}" if notes else schema
        return render_full(self.schema, self.metrics, domain)

    # -- stages -----------------------------------------------------------------
    def _call(self, result: AgentResult, *, system: str, messages: list, output_type: type):
        resp = self.llm.parse(system=system, messages=messages, output_type=output_type)
        result.usage += resp.usage
        result.served_models.append(resp.model)
        if resp.stop_reason == "max_tokens":
            raise TruncatedError(f"{output_type.__name__} hit max_tokens")
        if resp.parsed is None:
            raise ValueError(f"model returned no parsable {output_type.__name__}")
        return resp.parsed

    def _interpret(self, question: str, result: AgentResult) -> Interpretation:
        with telemetry.stage("interpret") as span:
            interp = self._call(
                result,
                system=_system(_INTERPRET_TASK, self._context(None), self.schema.as_of),
                messages=[{"role": "user", "content": question}],
                output_type=Interpretation,
            )
            span.set_attribute("aae.domain", interp.domain)
            span.set_attribute("aae.decision", interp.decision)
            return interp

    def _retrieve_context(self, domain: str) -> str:
        with telemetry.stage("retrieve_context", **{"aae.domain": domain}) as span:
            text = self._context(domain if domain != "unknown" else None)
            span.set_attribute("aae.context.chars", len(text))
            return text

    def _generate_sql(
        self, question: str, interp: Interpretation, context: str, feedback: str | None, r
    ) -> SqlDraft:
        with telemetry.stage("generate_sql", **{"aae.attempt": r.attempts}) as span:
            user = (
                f"Question: {question}\n"
                f"Interpretation: {interp.model_dump_json(exclude={'rationale'})}"
            )
            if feedback:
                user += f"\nYour previous SQL failed: {feedback}\nWrite a corrected query."
            draft = self._call(
                r,
                system=_system(_SQL_TASK, context, self.schema.as_of),
                messages=[{"role": "user", "content": user}],
                output_type=SqlDraft,
            )
            span.set_attribute("aae.sql", draft.sql)
            return draft

    def _guard(self, sql: str) -> str:
        with telemetry.stage("guard_sql") as span:
            try:
                return check_sql(sql, self.allowed_tables)
            except GuardError as e:
                span.set_attribute("aae.guard.rejected", True)
                span.set_attribute("aae.guard.reason", str(e))
                raise

    def _execute(self, sql: str):
        with telemetry.stage("execute_sql") as span:
            out = execute_guarded(
                self.con,
                sql,
                self.allowed_tables,
                max_rows=self.config.max_rows,
                timeout_s=self.config.timeout_s,
            )
            span.set_attribute("aae.rows", len(out.result.rows))
            span.set_attribute("aae.truncated", out.truncated)
            return out

    def _answer(self, question: str, r: AgentResult) -> str:
        with telemetry.stage("answer"):
            preview = [r.columns] + r.rows[:ANSWER_PREVIEW_ROWS]
            content = (
                f"Question: {question}\nSQL:\n{r.sql}\n"
                f"Result (first row is the header; {len(r.rows)} rows"
                f"{', truncated' if r.truncated else ''}):\n{preview}"
            )
            out = self._call(
                r,
                system=_system(_ANSWER_TASK, "", self.schema.as_of),
                messages=[{"role": "user", "content": content}],
                output_type=FinalAnswer,
            )
            return out.answer

    # -- loop -------------------------------------------------------------------
    def ask(self, question: str, **span_attributes: Any) -> AgentResult:
        r = AgentResult(
            question=question,
            decision="error",
            model=self.llm.model,
            context_mode=self.config.context_mode.value,
            context_version=self.context_version,
            prompt_version=self.prompt_version,
            agent_kind=self.agent_kind,
        )
        start = time.perf_counter()
        attrs = {
            "aae.agent_kind": self.agent_kind,
            "aae.context_mode": r.context_mode,
            "aae.context_version": r.context_version,
            "aae.prompt_version": self.prompt_version,
            "gen_ai.request.model": self.llm.model,
            **span_attributes,
        }
        with telemetry.stage("aae.ask", **attrs) as root:
            r.trace_id = telemetry.trace_id_hex(root)
            try:
                self._run(question, r)
            except Exception as e:  # noqa: BLE001 -- any failure is recorded on the result
                r.decision = "error"
                r.error = f"{type(e).__name__}: {e}"
                root.set_status(telemetry.Status(telemetry.StatusCode.ERROR, r.error))
            r.latency_ms = int((time.perf_counter() - start) * 1000)
            r.steps = len(r.served_models)
            r.guard_blocks = sum(e.startswith("GuardError") for e in r.attempt_errors)
            r.sql_errors = sum(e.startswith("ExecutionError") for e in r.attempt_errors)
            if self.agent_kind == "workflow":
                r.sql_runs = r.attempts
            root.set_attribute("aae.decision", r.decision)
            root.set_attribute("aae.attempts", r.attempts)
            root.set_attribute("aae.steps", r.steps)
            root.set_attribute("aae.guard_blocks", r.guard_blocks)
            root.set_attribute("aae.usage.input_tokens", r.usage.input_tokens)
            root.set_attribute("aae.usage.output_tokens", r.usage.output_tokens)
        return r

    def _run(self, question: str, r: AgentResult) -> None:
        interp = self._interpret(question, r)
        r.domain = interp.domain
        r.interpretation = interp.model_dump(mode="json")
        if interp.decision != "answer":
            r.decision = interp.decision
            r.answer = interp.rationale
            return

        context = self._retrieve_context(interp.domain)
        feedback: str | None = None
        for attempt in range(1, self.config.max_attempts + 1):
            r.attempts = attempt
            draft = self._generate_sql(question, interp, context, feedback, r)
            try:
                self._guard(draft.sql)
                out = self._execute(draft.sql)
            except (GuardError, ExecutionError) as e:
                feedback = f"{type(e).__name__}: {e}"
                r.attempt_errors.append(feedback)
                continue
            r.sql = draft.sql
            r.columns = out.result.columns
            r.rows = [list(row) for row in out.result.rows]
            r.truncated = out.truncated
            break
        else:
            r.decision = "error"
            r.error = f"no valid SQL after {self.config.max_attempts} attempts: {feedback}"
            return

        r.decision = "answer"
        r.answer = self._answer(question, r)
