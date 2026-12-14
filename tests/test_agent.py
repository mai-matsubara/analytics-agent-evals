"""Agent loop with a scripted model: control flow, context modes, and spans."""

import datetime as dt

import pytest

from analytics_agent_evals.agent import (
    AgentConfig,
    AnalyticsAgent,
    ContextMode,
    FinalAnswer,
    Interpretation,
    SqlDraft,
)
from analytics_agent_evals.cases import load_cases
from analytics_agent_evals.context import load_metrics, load_schema
from analytics_agent_evals.evaluate import score
from analytics_agent_evals.llm import ScriptedLLM

CASES = {c.id: c for c in load_cases()}
STAGES = ["interpret", "retrieve_context", "generate_sql", "guard_sql", "execute_sql", "answer"]


def interp(decision="answer", domain="sales_returns"):
    return Interpretation(
        domain=domain,
        metrics=["net_revenue"],
        time_start=dt.date(2026, 10, 1),
        time_end=dt.date(2026, 10, 31),
        decision=decision,
        rationale="because",
    )


def make_agent(con, script, mode=ContextMode.FULL, max_attempts=3):
    llm = ScriptedLLM(script)
    agent = AnalyticsAgent(
        llm,
        con,
        load_schema(),
        load_metrics(),
        AgentConfig(context_mode=mode, max_attempts=max_attempts),
    )
    return agent, llm


def test_happy_path_scores_correct_and_traces_every_stage(con, spans):
    gold = CASES["q001"].gold_sql_text()
    agent, _llm = make_agent(
        con, [interp(), SqlDraft(sql=gold, assumptions=[]), FinalAnswer(answer="$426k")]
    )
    r = agent.ask(CASES["q001"].question)

    assert r.decision == "answer" and r.attempts == 1 and r.error is None
    assert score(CASES["q001"], r.decision, r.columns, r.rows, con) == (True, "")
    assert r.usage.input_tokens == 300  # 3 scripted calls x 100

    finished = spans.get_finished_spans()
    names = [s.name for s in finished]
    assert names[-1] == "aae.ask"
    assert [n for n in names if n in STAGES] == STAGES
    root = finished[-1]
    assert format(root.context.trace_id, "032x") == r.trace_id
    assert all(s.context.trace_id == root.context.trace_id for s in finished)
    assert all(s.parent.span_id == root.context.span_id for s in finished if s.name in STAGES)
    assert root.attributes["aae.context_mode"] == "full"
    assert root.attributes["aae.decision"] == "answer"


def test_guard_rejection_feeds_back_and_retries(con, spans):
    gold = CASES["q001"].gold_sql_text()
    agent, llm = make_agent(
        con,
        [
            interp(),
            SqlDraft(sql="DROP TABLE orders", assumptions=[]),
            SqlDraft(sql=gold, assumptions=[]),
            FinalAnswer(answer="ok"),
        ],
    )
    r = agent.ask("q")
    assert r.decision == "answer" and r.attempts == 2
    assert "GuardError" in r.attempt_errors[0]
    retry_prompt = llm.calls[2]["messages"][0]["content"]
    assert "previous SQL failed" in retry_prompt and "only queries" in retry_prompt
    guard_spans = [s for s in spans.get_finished_spans() if s.name == "guard_sql"]
    assert guard_spans[0].attributes["aae.guard.rejected"] is True
    assert guard_spans[0].status.is_ok is False


def test_execution_error_retries(con):
    gold = CASES["q001"].gold_sql_text()
    agent, _ = make_agent(
        con,
        [
            interp(),
            SqlDraft(sql="SELECT nope FROM orders", assumptions=[]),
            SqlDraft(sql=gold, assumptions=[]),
            FinalAnswer(answer="ok"),
        ],
    )
    r = agent.ask("q")
    assert r.attempts == 2 and "ExecutionError" in r.attempt_errors[0]


def test_gives_up_after_max_attempts(con):
    bad = SqlDraft(sql="SELECT * FROM secrets", assumptions=[])
    agent, _ = make_agent(con, [interp(), bad, bad], max_attempts=2)
    r = agent.ask("q")
    assert r.decision == "error" and r.attempts == 2 and "no valid SQL" in r.error


def test_decline_skips_sql(con, spans):
    agent, llm = make_agent(con, [interp(decision="decline_immature")])
    r = agent.ask(CASES["q010"].question)
    assert r.decision == "decline_immature" and r.sql is None and len(llm.calls) == 1
    assert score(CASES["q010"], r.decision, r.columns, r.rows) == (True, "")
    assert "generate_sql" not in [s.name for s in spans.get_finished_spans()]


def test_model_exception_is_recorded_not_raised(con, spans):
    agent, _ = make_agent(con, [])  # ScriptedLLM raises: out of outputs
    r = agent.ask("q")
    assert r.decision == "error" and "ran out" in r.error
    root = spans.get_finished_spans()[-1]
    assert root.name == "aae.ask" and not root.status.is_ok


@pytest.mark.parametrize(
    "mode, present, absent",
    [
        (ContextMode.SCHEMA_ONLY, ["orders(", "is_test BOOLEAN"], ["maturity", "# Metrics"]),
        (ContextMode.FULL, ["# Metrics", "maturity", "exclude_test_customers"], []),
    ],
)
def test_context_modes(con, mode, present, absent):
    agent, llm = make_agent(con, [interp(decision="clarify")], mode=mode)
    agent.ask("q")
    system = llm.calls[0]["system"]
    assert "2026-11-30" in system
    for s in present:
        assert s in system
    for s in absent:
        assert s not in system


def test_sql_context_is_narrowed_to_domain(con):
    agent, llm = make_agent(
        con,
        [
            interp(domain="inventory"),
            SqlDraft(sql="SELECT 1 AS x", assumptions=[]),
            FinalAnswer(answer="ok"),
        ],
    )
    agent.ask("q")
    sql_system = llm.calls[1]["system"]
    assert "## inventory_daily" in sql_system and "## returns" not in sql_system


def test_system_prompt_is_stable_across_questions(con):
    """Cache-friendly: the system prompt does not depend on the question."""
    agent, llm = make_agent(con, [interp(decision="clarify"), interp(decision="clarify")])
    agent.ask("first question")
    agent.ask("a different question")
    assert llm.calls[0]["system"] == llm.calls[1]["system"]
