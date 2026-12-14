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
    assert rows[1]["fail_category"] == "missed_decline"
    assert [r["domain"] for r in rows] == [q001.domain, q010.domain]
    finished = spans.get_finished_spans()
    case_spans = [s for s in finished if s.name == "aae.eval.case"]
    ask_spans = [s for s in finished if s.name == "aae.ask"]
    for row, case_span, ask_span in zip(rows, case_spans, ask_spans):
        assert row["trace_id"] == format(case_span.context.trace_id, "032x")
        assert ask_span.parent.span_id == case_span.context.span_id
        assert case_span.attributes["aae.correct"] is row["correct"]
        assert row["context_version"] and row["prompt_version"]

    s = summarize(rows)
    assert s["cases"] == 2 and s["accuracy"] == 0.5 and s["always_correct"] == 1
    assert s["fail_categories"] == {"missed_decline": 1}


def test_wrong_numbers_fail(con):
    q001 = CASES["q001"]
    script = [interp(), SqlDraft(sql="SELECT 1.0 AS x", assumptions=[]), FinalAnswer(answer="")]
    agent = AnalyticsAgent(ScriptedLLM(script), con, load_schema(), load_metrics())
    (row,) = run_eval(agent, [q001], run_id="t")
    assert row["correct"] is False and "got 1.0" in row["fail_reason"]
    assert row["fail_category"] == "wrong_values"
    assert "missing_test_customer_filter" in row["hints"]


def test_repeats_and_flaky_count(con):
    q010 = CASES["q010"]
    script = [interp(decision="decline_immature")]
    script += [interp(decision="answer"), SqlDraft(sql="SELECT 0.1", assumptions=[])]
    script += [FinalAnswer(answer="10%")]
    agent = AnalyticsAgent(ScriptedLLM(script), con, load_schema(), load_metrics())
    rows = run_eval(agent, [q010], run_id="t", repeats=2)
    assert [r["repeat"] for r in rows] == [0, 1]
    s = summarize(rows)
    assert s["cases"] == 1 and s["runs"] == 2 and s["flaky"] == 1


def test_holdout_split_redacts_content(con):
    q001 = CASES["q001"]
    script = [interp(), SqlDraft(sql="SELECT 1.0 AS x", assumptions=[]), FinalAnswer(answer="1")]
    agent = AnalyticsAgent(ScriptedLLM(script), con, load_schema(), load_metrics())
    (row,) = run_eval(agent, [q001], run_id="t", split="holdout")
    for key in ("question", "sql", "rows", "columns", "answer", "fail_reason", "hints", "tags"):
        assert key not in row
    assert row["correct"] is False and row["fail_category"] == "wrong_values"
    assert row["trace_id"] and row["usage"]
