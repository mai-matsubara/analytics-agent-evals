"""Checks added after the eval health audit (reports/2026-12-16-eval-audit.md).

- Oracle: the gold result itself passes the scorer on every dev case, and a
  readable statement of the gold values passes the answer-level score.
- Null baselines: an agent that always errors, always answers with nothing, or
  always declines scores no better than the share of cases that expect it.
- Harness: API errors, truncated responses and served-model mismatches are not
  scored as wrong answers; the gate asks for a re-run instead.
- Intervals: the bootstrap and Wilson intervals behave at the edges.
"""

from __future__ import annotations

import pytest
from test_gate import run

from analytics_agent_evals.answer_scoring import score_answer
from analytics_agent_evals.cases import ExpectedBehavior, load_cases
from analytics_agent_evals.evaluate import row_status, summarize
from analytics_agent_evals.gate import gate
from analytics_agent_evals.results import run_query
from analytics_agent_evals.scoring import score_result
from analytics_agent_evals.stats import (
    bootstrap_ci,
    case_means,
    paired_bootstrap,
    unpaired_bootstrap,
    wilson_ci,
)

CASES = load_cases()
ANSWER = [c for c in CASES if c.expected_behavior is ExpectedBehavior.ANSWER]


@pytest.fixture(scope="module")
def gold(con):
    return {c.id: run_query(con, c.gold_sql_text()) for c in ANSWER}


def _oracle(case, expected):
    if case.expected_behavior is not ExpectedBehavior.ANSWER:
        return {"decision": case.expected_behavior.value, "columns": [], "rows": [], "answer": ""}
    text = "; ".join(", ".join(str(v) for v in row) for row in expected.rows)
    return {
        "decision": "answer",
        "columns": expected.columns,
        "rows": [list(r) for r in expected.rows],
        "answer": text,
    }


def test_oracle_passes_every_case_strict(gold):
    for case in CASES:
        expected = gold.get(case.id)
        assert score_result(case, _oracle(case, expected), expected).correct, case.id


def test_oracle_passes_answer_level_or_is_undetermined(gold):
    for case in CASES:
        expected = gold.get(case.id)
        a = score_answer(case, _oracle(case, expected), expected)
        assert a.correct is not False, (case.id, a.reason)


@pytest.mark.parametrize(
    "null",
    [
        {"decision": "error", "error": "ValueError: no output"},
        {"decision": "answer", "columns": [], "rows": [], "answer": ""},
        {"decision": "answer", "columns": ["x"], "rows": [[0]], "answer": "0"},
    ],
)
def test_null_agents_fail_every_answer_case(gold, null):
    for case in ANSWER:
        assert not score_result(case, null, gold[case.id]).correct, case.id
        assert score_answer(case, null, gold[case.id]).correct is not True, case.id


@pytest.mark.parametrize("decision", ["decline_immature", "decline_out_of_range", "clarify"])
def test_constant_decline_scores_only_its_own_cases(gold, decision):
    passed = [
        c.id for c in CASES if score_result(c, {"decision": decision}, gold.get(c.id)).correct
    ]
    assert passed == [c.id for c in CASES if c.expected_behavior.value == decision]
    assert len(passed) <= 3  # at most 3 of 41 (7%): the set is not won by refusing


@pytest.mark.parametrize(
    ("result", "status"),
    [
        ({"decision": "answer", "model": "m", "served_models": ["m"]}, "scored"),
        ({"decision": "error", "error": "RateLimitError: 429", "model": "m"}, "infra_error"),
        ({"decision": "error", "error": "APITimeoutError: timed out", "model": "m"}, "infra_error"),
        (
            {"decision": "error", "error": "TruncatedError: hit max_tokens", "model": "m"},
            "truncated",
        ),
        ({"decision": "error", "error": "RefusalError: declined", "model": "m"}, "scored"),
        ({"decision": "error", "error": "ValueError: unparsable", "model": "m"}, "scored"),
        (
            {"decision": "answer", "model": "m", "served_models": ["m", "other"]},
            "served_model_mismatch",
        ),
        ({"decision": "answer", "model": "m", "served_models": ["m-20261101"]}, "scored"),
    ],
)
def test_row_status(result, status):
    assert row_status(result) == status


def test_unscored_rows_are_left_out_of_accuracy_and_block_the_gate():
    base = run({"a": True, "b": True, "c": True})
    cand = run({"a": True, "b": True, "c": False})
    cand[2]["status"] = "infra_error"
    s = summarize(cand)
    assert s["accuracy"] == 1.0 and s["not_scored"] == {"infra_error": 1}
    res = gate(base, cand)
    assert not res.passed and any("re-run" in f for f in res.failures)
    assert "c" not in res.new_failures


def test_truncation_is_raised_not_scored(con):
    from test_agent import interp

    from analytics_agent_evals.agent import AnalyticsAgent
    from analytics_agent_evals.context import load_metrics, load_schema
    from analytics_agent_evals.llm import LLMResponse, ScriptedLLM

    class Truncating(ScriptedLLM):
        def parse(self, **kw):
            resp = super().parse(**kw)
            return LLMResponse(None, resp.model, "max_tokens", resp.usage)

    agent = AnalyticsAgent(Truncating([interp()]), con, load_schema(), load_metrics())
    r = agent.ask("What was net revenue in October 2026?").to_dict()
    assert r["error"].startswith("TruncatedError") and row_status(r) == "truncated"


def test_wilson_does_not_collapse_at_the_edges():
    top = wilson_ci(41, 41)
    assert top.high == 1.0 and 0.85 < top.low < 0.95
    assert wilson_ci(0, 20).high > 0.1


def test_bootstrap_matches_the_mean_and_is_seeded():
    xs = [1.0] * 13 + [0.0] * 28
    a, b = bootstrap_ci(xs, draws=2000), bootstrap_ci(xs, draws=2000)
    assert a == b and a.low < 13 / 41 < a.high


def test_paired_bootstrap_counts_discordant_cases():
    a = case_means(run({"a": True, "b": True, "c": False, "d": True}))
    b = case_means(run({"a": True, "b": False, "c": False, "d": True}))
    p = paired_bootstrap(a, b, draws=2000)
    assert p.only_a == ["b"] and p.only_b == [] and p.cases == 4
    assert p.difference.estimate == -0.25


def test_paired_is_narrower_than_unpaired_for_the_same_counts():
    # Both 30/41 with 28 shared passes: the pairing removes the case-to-case spread.
    ids = [f"c{i}" for i in range(41)]
    a = {c: float(i < 30) for i, c in enumerate(ids)}
    b = {c: float(2 <= i < 32) for i, c in enumerate(ids)}
    paired = paired_bootstrap(a, b, draws=4000).difference
    unpaired = unpaired_bootstrap((30, 41), (30, 41), draws=4000)
    assert (paired.high - paired.low) < 0.6 * (unpaired.high - unpaired.low)


def test_schema_notes_mechanism_is_wired(con, tmp_path):
    """Empty notes render exactly the schema-only prompt; written notes reach the model."""
    from analytics_agent_evals.agent import AgentConfig, AnalyticsAgent, ContextMode
    from analytics_agent_evals.context import load_metrics, load_schema
    from analytics_agent_evals.llm import ScriptedLLM

    notes = tmp_path / "notes.md"
    notes.write_text("")

    def agent(mode):
        return AnalyticsAgent(
            ScriptedLLM([]),
            con,
            load_schema(),
            load_metrics(),
            AgentConfig(context_mode=mode, notes_path=notes),
        )

    empty = agent(ContextMode.SCHEMA_NOTES)
    assert empty._context(None) == agent(ContextMode.SCHEMA_ONLY)._context(None)
    assert empty.context_version.endswith("+notes:empty")
    notes.write_text("Exclude test customers (customers.is_test).")
    written = agent(ContextMode.SCHEMA_NOTES)
    assert "# Notes\nExclude test customers" in written._context("sales_returns")
    assert written.context_version != empty.context_version
