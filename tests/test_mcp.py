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


def _scripted_ask(monkeypatch, con, interpretation, steps, question, mode=None):
    from analytics_agent_evals.agent import AgentConfig, AnalyticsAgent, ContextMode
    from analytics_agent_evals.context import load_metrics, load_schema
    from analytics_agent_evals.llm import ScriptedLLM

    config = AgentConfig(context_mode=ContextMode(mode)) if mode else AgentConfig()
    agent = AnalyticsAgent(
        ScriptedLLM([interpretation, *steps]), con, load_schema(), load_metrics(), config
    )
    monkeypatch.setattr(mcp_server, "_agent", lambda: agent)
    return mcp_server.ask(question)


def test_ask_returns_the_definitions_it_used(monkeypatch, con):
    from test_agent import interp

    from analytics_agent_evals.agent import FinalAnswer, SqlDraft

    i = interp().model_copy(update={"metrics": ["net revenue"]})
    out = _scripted_ask(
        monkeypatch,
        con,
        i,
        [SqlDraft(sql="SELECT 1.0 AS net_revenue", assumptions=[]), FinalAnswer(answer="1")],
        "What was net revenue in October 2026?",
    )
    defs = out["definitions_used"]
    assert [m["name"] for m in defs["metrics"]] == ["net_revenue"]
    m = defs["metrics"][0]
    assert "Refunds are not subtracted" in m["description"]
    assert m["date_column"] == {
        "column": "orders.order_date",
        "type": "DATE",
        "description": m["date_column"]["description"],
    }
    assert {f["name"] for f in m["filters"]} == {
        "exclude_test_customers",
        "exclude_cancelled_orders",
    }
    assert defs["period"] == {"start": "2026-10-01", "end": "2026-10-31"}
    assert defs["as_of"] == "2026-11-30" and "note" not in defs
    assert "ambiguous_terms" not in defs


def test_clarify_returns_both_meanings_of_an_ambiguous_term(monkeypatch, con):
    from test_agent import interp

    i = interp("clarify").model_copy(
        update={"metrics": ["performance"], "time_start": None, "time_end": None}
    )
    out = _scripted_ask(monkeypatch, con, i, [], "Which channel performed best last month?")
    assert out["decision"] == "clarify"
    terms = out["definitions_used"]["ambiguous_terms"]
    assert terms[0]["term"] == "channel"
    assert {x["column"] for x in terms[0]["meanings"]} == {"orders.channel", "campaigns.channel"}
    assert out["definitions_used"]["metrics"] == []


def test_definitions_are_only_the_ones_used(monkeypatch, con):
    from test_agent import interp

    from analytics_agent_evals.agent import FinalAnswer, SqlDraft

    out = _scripted_ask(
        monkeypatch,
        con,
        interp(domain="inventory").model_copy(update={"metrics": ["stockout rate"]}),
        [SqlDraft(sql="SELECT 0.1 AS stockout_rate", assumptions=[]), FinalAnswer(answer="10%")],
        "What was the stockout rate in November 2026?",
    )
    names = [m["name"] for m in out["definitions_used"]["metrics"]]
    assert names == ["stockout_rate"]
    assert out["definitions_used"]["metrics"][0]["filters"] == []


def test_schema_only_marks_definitions_as_reference(monkeypatch, con):
    from test_agent import interp

    from analytics_agent_evals.agent import FinalAnswer, SqlDraft

    out = _scripted_ask(
        monkeypatch,
        con,
        interp(),
        [SqlDraft(sql="SELECT 1.0 AS x", assumptions=[]), FinalAnswer(answer="1")],
        "What was net revenue in October 2026?",
        mode="schema_only",
    )
    assert "reference" in out["definitions_used"]["note"]


def test_server_instructions_point_to_definitions():
    assert "definitions_used" in mcp_server.server.instructions
    tools = {t.name: t for t in asyncio.run(mcp_server.server.list_tools())}
    assert "definitions_used" in tools["ask"].description
