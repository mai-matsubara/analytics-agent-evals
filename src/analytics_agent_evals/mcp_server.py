"""MCP server: the agent and its guarded tools for MCP clients (stdio).

Tools:

- ``ask``: full agent loop (interpret, context, SQL, guard, execute, answer)
- ``describe_context``: the semantic context, optionally for one domain
- ``run_sql``: run a read-only query through the same guardrails, so the MCP
  client's own model can act as the agent

Configure with environment variables (or a local ``.env``): ``ANTHROPIC_API_KEY``
(needed only by ``ask``), ``AAE_MODEL``, ``AAE_CONTEXT_MODE``, ``AAE_DATA_DIR``,
``AAE_TRACE_EXPORTER``.
"""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from analytics_agent_evals import telemetry
from analytics_agent_evals.agent import AnalyticsAgent
from analytics_agent_evals.context import definitions_used, load_metrics, load_schema, render_full
from analytics_agent_evals.guard import ExecutionError, GuardError, execute_guarded
from analytics_agent_evals.runtime import build_agent, ensure_data
from analytics_agent_evals.warehouse import connect

PREVIEW_ROWS = 50
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)

server = MCPServer(
    name="analytics-agent-evals",
    instructions=(
        "Business analytics over a synthetic e-commerce warehouse (orders, returns, "
        "inventory, marketing). Data is complete through 2026-11-30. Use `ask` for a "
        "complete answer, or `describe_context` then `run_sql` to query directly. "
        "Answers from `ask` already apply the governed metric definitions and filters "
        "listed in `definitions_used`, so they can be presented as they are, with their "
        "SQL and definitions, without adding assumptions or caveats that the definitions "
        "already settle. If a definition is unclear, `describe_context` has the full "
        "context; checking it is better than guessing."
    ),
)


@cache
def _agent() -> AnalyticsAgent:
    # Interactive use: allow the server-side refusal fallback where the model supports it.
    return build_agent(refusal_fallback=True)


@cache
def _con():
    load_dotenv()
    telemetry.setup_tracing()
    return connect(ensure_data(Path(os.environ.get("AAE_DATA_DIR", "data/warehouse"))))


@server.tool(annotations=READ_ONLY)
def ask(question: str) -> dict[str, Any]:
    """Answer a business question about orders, returns, inventory or marketing.

    Returns the answer, the decision (answer / decline / clarify), the SQL that was
    run, a preview of the result rows, ``definitions_used`` (the governed definitions
    behind the answer, copied from the context: each metric's description, formula,
    filters, date column and type, unit, the resolved period, and any terms in the
    question with more than one meaning), the trace id, and model, latency and usage.

    The answer already follows these definitions; present it with its SQL and
    definitions rather than adding assumptions they settle. For anything unclear,
    ``describe_context`` has the full context.
    """
    try:
        agent = _agent()
    except RuntimeError as e:  # e.g. no API key: tell the client why instead of a bare error
        return {"error": str(e), "decision": "error"}
    r = agent.ask(question, **{"aae.entrypoint": "mcp"})
    interp = r.interpretation or {}
    defs = definitions_used(
        agent.schema,
        agent.metrics,
        question=question,
        metric_names=interp.get("metrics") or [],
        sql=r.sql,
    )
    if interp.get("time_start") or interp.get("time_end"):
        defs["period"] = {"start": interp.get("time_start"), "end": interp.get("time_end")}
    if r.context_mode == "schema_only":
        defs["note"] = (
            "This server runs the agent with the schema only, so the answer did not see "
            "these definitions; they are for reference."
        )
    return {
        "answer": r.answer,
        "decision": r.decision,
        "sql": r.sql,
        "columns": r.columns,
        "rows": r.rows[:PREVIEW_ROWS],
        "row_count": len(r.rows),
        "definitions_used": defs,
        "error": r.error,
        "trace_id": r.trace_id,
        "model": r.model,
        "served_models": r.served_models,
        "latency_ms": r.latency_ms,
        "usage": r.usage.__dict__,
        "cost_usd": r.usage.cost_usd(r.model or ""),
    }


@server.tool(annotations=READ_ONLY)
def describe_context(domain: str | None = None) -> str:
    """Describe tables, joins, filters and metric definitions.

    domain: optional, one of sales_returns, inventory, marketing.
    """
    return render_full(load_schema(), load_metrics(), domain)


@server.tool(annotations=READ_ONLY)
def run_sql(sql: str) -> dict[str, Any]:
    """Run one read-only DuckDB SELECT on the warehouse through the SQL guardrails."""
    with telemetry.stage("run_sql", **{"aae.entrypoint": "mcp", "aae.sql": sql}):
        try:
            out = execute_guarded(_con(), sql, set(load_schema().tables))
        except (GuardError, ExecutionError) as e:
            return {"error": f"{type(e).__name__}: {e}"}
    return {
        "columns": out.result.columns,
        "rows": [list(r) for r in out.result.rows[:PREVIEW_ROWS]],
        "row_count": len(out.result.rows),
        "truncated": out.truncated,
    }


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
