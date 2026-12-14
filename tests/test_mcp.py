import asyncio

import pytest

from analytics_agent_evals import mcp_server


@pytest.fixture(autouse=True)
def _data(monkeypatch, data_dir):
    monkeypatch.setenv("AAE_DATA_DIR", str(data_dir))
    mcp_server._con.cache_clear()
    yield
    mcp_server._con.cache_clear()


def test_tools_are_listed_and_read_only():
    tools = {t.name: t for t in asyncio.run(mcp_server.server.list_tools())}
    assert set(tools) == {"ask", "describe_context", "run_sql"}
    assert all(t.annotations.read_only_hint for t in tools.values())


def test_run_sql_tool_goes_through_guard():
    ok = mcp_server.run_sql("SELECT COUNT(*) AS n FROM warehouses")
    assert ok["rows"] == [[3.0]]
    bad = mcp_server.run_sql("DROP TABLE orders")
    assert "GuardError" in bad["error"]


def test_describe_context_domain():
    text = mcp_server.describe_context("inventory")
    assert "stockout_rate" in text and "## returns" not in text


def test_call_tool_over_protocol_surface():
    result = asyncio.run(
        mcp_server.server.call_tool("run_sql", {"sql": "SELECT region FROM warehouses"})
    )
    assert not result.is_error


def test_ask_without_key_reports_missing_credentials(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.setattr("analytics_agent_evals.runtime.load_dotenv", lambda: None)
    mcp_server._agent.cache_clear()
    out = mcp_server.ask("What was net revenue in October 2026?")
    assert out["decision"] == "error" and "ANTHROPIC_API_KEY" in out["error"]


def test_ask_reports_usage_latency_and_trace(monkeypatch, con):
    from test_agent import interp

    from analytics_agent_evals.agent import AnalyticsAgent, FinalAnswer, SqlDraft
    from analytics_agent_evals.context import load_metrics, load_schema
    from analytics_agent_evals.llm import ScriptedLLM

    script = [interp(), SqlDraft(sql="SELECT 1.0 AS x", assumptions=[]), FinalAnswer(answer="1")]
    agent = AnalyticsAgent(ScriptedLLM(script), con, load_schema(), load_metrics())
    monkeypatch.setattr(mcp_server, "_agent", lambda: agent)
    out = mcp_server.ask("q")
    assert out["decision"] == "answer" and out["trace_id"]
    assert out["usage"]["input_tokens"] > 0 and out["latency_ms"] is not None
    assert "cost_usd" in out
