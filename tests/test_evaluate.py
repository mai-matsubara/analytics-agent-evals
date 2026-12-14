from test_agent import interp

from analytics_agent_evals.agent import AnalyticsAgent, FinalAnswer, SqlDraft
from analytics_agent_evals.cases import load_cases
from analytics_agent_evals.context import load_metrics, load_schema
from analytics_agent_evals.evaluate import run_eval, summarize
from analytics_agent_evals.llm import ScriptedLLM

CASES = {c.id: c for c in load_cases()}


def test_run_eval_rows_link_to_traces(con, spans):
    q001, q010 = CASES["q001"], CASES["q010"]
    script = [
        interp(),
        SqlDraft(sql=q001.gold_sql_text(), assumptions=[]),
        FinalAnswer(answer="ok"),
        interp(decision="answer"),  # q010 should have declined
        SqlDraft(sql="SELECT 0.1 AS rate", assumptions=[]),
        FinalAnswer(answer="10%"),
    ]
    agent = AnalyticsAgent(ScriptedLLM(script), con, load_schema(), load_metrics())
    rows = run_eval(agent, [q001, q010], run_id="test")

    assert [r["correct"] for r in rows] == [True, False]
    assert "behaviour" in rows[1]["fail_reason"]
    finished = spans.get_finished_spans()
    case_spans = [s for s in finished if s.name == "aae.eval.case"]
    ask_spans = [s for s in finished if s.name == "aae.ask"]
    for row, case_span, ask_span in zip(rows, case_spans, ask_spans):
        assert row["trace_id"] == format(case_span.context.trace_id, "032x")
        assert ask_span.parent.span_id == case_span.context.span_id
        assert case_span.attributes["aae.correct"] is row["correct"]
        assert row["context_version"] and row["prompt_version"]

    s = summarize(rows)
    assert s["cases"] == 2 and s["correct"] == 1 and s["accuracy"] == 0.5


def test_wrong_numbers_fail(con):
    q001 = CASES["q001"]
    script = [interp(), SqlDraft(sql="SELECT 1.0 AS x", assumptions=[]), FinalAnswer(answer="")]
    agent = AnalyticsAgent(ScriptedLLM(script), con, load_schema(), load_metrics())
    (row,) = run_eval(agent, [q001], run_id="t")
    assert row["correct"] is False and "got 1.0" in row["fail_reason"]
