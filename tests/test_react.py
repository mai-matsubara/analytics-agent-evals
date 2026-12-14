"""ReAct agent with a scripted tool-use model: tools, limits, scoring and spans."""

from analytics_agent_evals.cases import load_cases
from analytics_agent_evals.context import load_metrics, load_schema
from analytics_agent_evals.evaluate import run_eval, score, summarize
from analytics_agent_evals.llm import ScriptedToolLLM
from analytics_agent_evals.react import TOOLS, ReactAgent, ReactConfig
from analytics_agent_evals.report import render
from analytics_agent_evals.scoring import CATEGORIES, score_result

CASES = {c.id: c for c in load_cases()}


def tool(name, input_, id_=None):
    return {"type": "tool_use", "id": id_ or f"t-{name}", "name": name, "input": input_}


def ctx(domain="sales_returns", id_="c1"):
    return [tool("describe_context", {"domain": domain}, id_)]


def run(sql, id_="r1"):
    return [tool("run_sql", {"sql": sql}, id_)]


def submit(decision="answer", sql="", answer="ok", domain="sales_returns", id_="s1"):
    return [
        tool(
            "submit_answer",
            {"decision": decision, "domain": domain, "sql": sql, "answer": answer},
            id_,
        )
    ]


def make(con, script, **cfg):
    llm = ScriptedToolLLM(script)
    return ReactAgent(llm, con, load_schema(), load_metrics(), ReactConfig(**cfg)), llm


def test_tools_are_strict_and_closed():
    assert [t["name"] for t in TOOLS] == ["describe_context", "run_sql", "submit_answer"]
    for t in TOOLS:
        assert t["strict"] is True
        assert t["input_schema"]["additionalProperties"] is False


def test_answer_path_scores_correct_and_records_loop_stats(con, spans):
    gold = CASES["q001"].gold_sql_text()
    agent, llm = make(con, [ctx(), run(gold), submit(sql=gold)])
    r = agent.ask(CASES["q001"].question)
    assert r.decision == "answer" and r.agent_kind == "react"
    assert r.steps == 3 and r.sql_runs == 1 and r.guard_blocks == 0
    assert r.tool_calls == {"describe_context": 1, "run_sql": 1, "submit_answer": 1}
    assert r.read_context is True
    assert score(CASES["q001"], r.decision, r.columns, r.rows, con)[0]
    # The second call saw the context as a tool result, replayed with its tool_use id.
    second = llm.calls[1]["messages"]
    assert second[-1]["content"][0]["tool_use_id"] == "c1"
    names = [s.name for s in spans.get_finished_spans()]
    assert names.count("aae.llm_call") == 3
    for n in ("aae.tool.describe_context", "aae.tool.run_sql", "aae.tool.submit_answer"):
        assert n in names
    root = next(s for s in spans.get_finished_spans() if s.name == "aae.ask")
    assert root.attributes["aae.agent_kind"] == "react"


def test_context_mode_controls_describe_context(con):
    from analytics_agent_evals.agent import ContextMode

    agent, llm = make(con, [ctx("all"), submit("clarify")], context_mode=ContextMode.SCHEMA_ONLY)
    agent.ask("What about stuff?")
    shown = llm.calls[1]["messages"][-1]["content"][0]["content"]
    assert "orders" in shown and "maturity" not in shown.lower()


def test_guard_block_is_returned_as_tool_error_and_counted(con):
    gold = CASES["q001"].gold_sql_text()
    agent, llm = make(con, [run("DELETE FROM orders"), run(gold, "r2"), submit(sql=gold)])
    r = agent.ask("q")
    assert r.decision == "answer"
    assert r.guard_blocks == 1 and r.sql_errors == 0 and r.sql_runs == 2
    err = llm.calls[1]["messages"][-1]["content"][0]
    assert err["is_error"] is True and "GuardError" in err["content"]


def test_answer_must_cite_sql_that_ran(con):
    gold = CASES["q001"].gold_sql_text()
    agent, llm = make(con, [submit(sql=gold), run(gold), submit(sql=gold, id_="s2")])
    r = agent.ask("q")
    first = llm.calls[1]["messages"][-1]["content"][0]
    assert first["is_error"] is True and "has not run" in first["content"]
    assert r.decision == "answer" and r.steps == 3


def test_same_turn_run_and_submit_counts_the_run(con):
    gold = CASES["q001"].gold_sql_text()
    agent, _ = make(con, [run(gold) + submit(sql=gold)])
    r = agent.ask("q")
    assert r.decision == "answer" and r.steps == 1


def test_decline_without_sql(con):
    agent, _ = make(con, [ctx(), submit("decline_out_of_range", answer="no data")])
    r = agent.ask(CASES["q021"].question)
    assert r.decision == "decline_out_of_range" and r.sql is None
    assert score(CASES["q021"], r.decision, [], [])[0]


def test_step_limit_on_model_calls(con):
    agent, _ = make(con, [ctx(id_=f"c{i}") for i in range(3)], max_steps=3)
    r = agent.ask("q")
    assert r.decision == "error" and r.stopped == "step_limit" and r.steps == 3
    s = score_result(CASES["q001"], r.to_dict(), None)
    assert s.category == "step_limit"


def test_step_limit_on_failed_sql(con):
    script = [run(f"SELECT * FROM nope{i}", f"r{i}") for i in range(4)]
    agent, _ = make(con, script, max_sql_errors=4)
    r = agent.ask("q")
    assert r.stopped == "step_limit" and r.guard_blocks == 4 and r.steps == 4


def test_one_nudge_then_step_limit(con):
    text = [{"type": "text", "text": "The answer is 42."}]
    agent, llm = make(con, [text, text])
    r = agent.ask("q")
    assert llm.calls[1]["messages"][-1]["content"].startswith("You have not called")
    assert r.stopped == "step_limit" and "nudge" in r.error


def test_nudge_can_recover(con):
    text = [{"type": "text", "text": "Hmm."}]
    agent, _ = make(con, [text, submit("clarify", answer="Which metric?")])
    assert agent.ask("q").decision == "clarify"


def test_eval_summary_and_report_include_loop_stats(con):
    gold = CASES["q001"].gold_sql_text()
    agent, _ = make(con, [ctx(), run(gold), submit(sql=gold)])
    rows = run_eval(agent, [CASES["q001"]], "t-react")
    s = summarize(rows)
    assert s["agent_kind"] == "react" and s["accuracy"] == 1.0
    assert s["mean_steps"] == 3 and s["sql_runs"] == 1 and s["read_context"] == 1
    md = render([rows])
    assert "/ react" in md and "model calls: mean / max" in md and "step_limit" in md


def test_holdout_redacts_tool_sequence(con):
    gold = CASES["q001"].gold_sql_text()
    agent, _ = make(con, [run(gold), submit(sql=gold)])
    row = run_eval(agent, [CASES["q001"]], "t", split="holdout")[0]
    assert "tool_sequence" not in row and "sql" not in row
    assert row["tool_calls"] == {"run_sql": 1, "submit_answer": 1}


def test_step_limit_is_a_category():
    assert "step_limit" in CATEGORIES and len(CATEGORIES) == 8


def test_workflow_reports_the_same_loop_stats(con):
    from analytics_agent_evals.agent import AnalyticsAgent, FinalAnswer, SqlDraft
    from analytics_agent_evals.llm import ScriptedLLM

    gold = CASES["q001"].gold_sql_text()
    from test_agent import interp

    script = [interp(), SqlDraft(sql="DROP TABLE orders", assumptions=[])]
    script += [SqlDraft(sql=gold, assumptions=[]), FinalAnswer(answer="x")]
    agent = AnalyticsAgent(ScriptedLLM(script), con, load_schema(), load_metrics())
    r = agent.ask("q")
    assert r.agent_kind == "workflow" and r.read_context is None
    assert r.steps == 4 and r.sql_runs == 2 and r.guard_blocks == 1


def test_tool_log_is_content_free_and_ordered(con):
    gold = CASES["q001"].gold_sql_text()
    script = [ctx(), run("DELETE FROM orders"), run(gold, "r2"), submit(sql="SELECT 1", id_="s0")]
    script += [run(gold, "r3"), submit(sql=gold)]
    agent, _ = make(con, script)
    r = agent.ask("q")
    log = r.tool_log
    assert [e["tool"] for e in log] == r.tool_sequence
    assert [e["outcome"] for e in log] == [
        "ok",
        "guard_block",
        "ok",
        "rejected_unverified_sql",
        "ok",
        "submitted",
    ]
    assert [e["step"] for e in log] == [1, 2, 3, 4, 5, 6]
    assert log[4]["repeat"] is True and log[2]["repeat"] is False
    assert "SELECT" not in str(log) and "DELETE" not in str(log)
    row = run_eval(
        make(con, [run(gold), submit(sql=gold)])[0], [CASES["q001"]], "t", split="holdout"
    )[0]
    assert [e["outcome"] for e in row["tool_log"]] == ["ok", "submitted"]


class HybridLLM:
    """Structured calls from one script, tool-use turns from another."""

    def __init__(self, parsed, turns):
        from analytics_agent_evals.llm import ScriptedLLM

        self.model = "scripted"
        self._p, self._t = ScriptedLLM(parsed), ScriptedToolLLM(turns)
        self.parse, self.chat = self._p.parse, self._t.chat


def make_gated(con, parsed, turns, **cfg):
    from analytics_agent_evals.react import GatedReactAgent

    llm = HybridLLM(parsed, turns)
    return GatedReactAgent(llm, con, load_schema(), load_metrics(), ReactConfig(**cfg)), llm


def test_gated_clarify_ends_before_any_tool(con):
    from test_agent import interp

    agent, _ = make_gated(con, [interp("clarify", "marketing")], [])
    r = agent.ask(CASES["q025"].question)
    assert r.agent_kind == "react_gated" and r.decision == "clarify"
    assert r.steps == 1 and r.tool_calls == {} and r.read_context is False
    assert score(CASES["q025"], r.decision, [], [])[0]


def test_gated_answer_enters_loop_with_interpretation(con, spans):
    from test_agent import interp

    gold = CASES["q001"].gold_sql_text()
    agent, llm = make_gated(con, [interp()], [run(gold), submit(sql=gold)])
    r = agent.ask(CASES["q001"].question)
    assert r.decision == "answer" and r.steps == 3
    first = llm._t.calls[0]["messages"][0]["content"]
    assert "Already decided" in first and "2026-10-01" in first and "rationale" not in first
    assert score(CASES["q001"], r.decision, r.columns, r.rows, con)[0]
    names = [s.name for s in spans.get_finished_spans()]
    assert "interpret" in names and names.count("aae.llm_call") == 2


def test_gated_loop_keeps_its_own_step_budget(con):
    from test_agent import interp

    turns = [ctx(id_=f"c{i}") for i in range(3)]
    agent, _ = make_gated(con, [interp()], turns, max_steps=3)
    r = agent.ask("q")
    assert r.stopped == "step_limit" and r.steps == 4  # 1 decision call + 3 loop calls
