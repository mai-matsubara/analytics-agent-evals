"""Gold SQL: well-formed, read-only, allow-listed, and pinned to expected results."""

import datetime as dt

import pytest
import sqlglot
from sqlglot import exp

from analytics_agent_evals.cases import ExpectedBehavior, load_cases
from analytics_agent_evals.context import load_metrics, load_schema
from analytics_agent_evals.gold import answer_cases, check, load_expected, run_gold

CASES = load_cases()
ANSWER = answer_cases(CASES)


def test_dev_set_covers_every_domain_and_behaviour():
    assert len(CASES) >= 40
    assert {c.domain for c in CASES} == set(load_schema().domains)
    assert {c.expected_behavior.value for c in CASES} == {
        "answer",
        "decline_immature",
        "decline_out_of_range",
        "clarify",
    }
    declines = [c for c in CASES if c.expected_behavior.value != "answer"]
    assert all("should_not_answer" in c.tags for c in declines)


def test_every_case_uses_the_same_as_of():
    assert {c.as_of for c in CASES} == {load_schema().as_of}


@pytest.mark.parametrize("case", ANSWER, ids=lambda c: c.id)
def test_gold_is_single_select_on_known_tables(case):
    statements = sqlglot.parse(case.gold_sql_text(), read="duckdb")
    assert len(statements) == 1
    tree = statements[0]
    assert isinstance(tree, (exp.Select, exp.Union, exp.Query))
    ctes = {c.alias_or_name for c in tree.find_all(exp.CTE)}
    tables = {t.name for t in tree.find_all(exp.Table)} - ctes
    assert tables <= set(load_schema().tables)
    for banned in (exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop):
        assert tree.find(banned) is None


@pytest.mark.parametrize("case", ANSWER, ids=lambda c: c.id)
def test_gold_runs_and_is_non_empty(con, case):
    result = run_gold(con, case)
    assert result.rows
    assert all(v is not None for row in result.rows for v in row)


def test_gold_matches_pinned_expected(con):
    assert check(con, CASES) == []


def test_planted_return_spike_is_the_answer():
    by_id = {c.id: c for c in CASES}
    assert load_expected(by_id["q003"]).rows[0][0] == "Apparel"


def test_planted_full_stockouts_present():
    by_id = {c.id: c for c in CASES}
    assert len(load_expected(by_id["q008"]).rows) >= 4


def test_immature_case_really_is_immature():
    """q010 must sit inside the maturity window, otherwise 'decline' is the wrong label."""
    maturity = load_metrics().metrics["unit_return_rate"].maturity_days
    for case in CASES:
        if case.expected_behavior is ExpectedBehavior.DECLINE_IMMATURE:
            assert case.time_window[1] > case.as_of - dt.timedelta(days=maturity)


def test_answer_cases_with_return_rates_are_mature():
    maturity = load_metrics().metrics["unit_return_rate"].maturity_days
    for case in ANSWER:
        if "return_rate" in case.tags:
            assert case.time_window[1] <= case.as_of - dt.timedelta(days=maturity), case.id
