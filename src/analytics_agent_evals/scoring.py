"""Score one agent result against a case and classify the failure.

Scoring is deterministic: behaviour must match ``expected_behavior`` exactly, and
for ``answer`` cases the executed result must match the gold result (see
``results.compare``). Failures get one *category* (what went wrong, from the
outcome) and zero or more *hints* (probable cause, from comparing the agent's SQL
with the gold SQL). Hints are heuristics for triage, not verdicts.

Categories:

- ``unnecessary_decline``: expected an answer, the agent declined or asked to clarify
- ``missed_decline``: expected a decline or clarification, the agent answered
- ``wrong_decline_type``: declined/clarified, but not the way the case expects
- ``no_valid_sql``: every SQL attempt was rejected by the guard or failed to run
- ``model_error``: the model call failed (API error, refusal, unparsable output)
- ``step_limit``: the ReAct loop hit its model-call or failed-SQL limit, or stopped
  without submitting (ADR-0008)
- ``shape_mismatch``: wrong number of rows or columns (often grain or join errors)
- ``wrong_values``: right shape, wrong numbers or labels
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from analytics_agent_evals.cases import Case, ExpectedBehavior
from analytics_agent_evals.results import ResultSet, compare

CATEGORIES = (
    "unnecessary_decline",
    "missed_decline",
    "wrong_decline_type",
    "no_valid_sql",
    "model_error",
    "step_limit",
    "shape_mismatch",
    "wrong_values",
)
_NON_ANSWER = {b.value for b in ExpectedBehavior if b is not ExpectedBehavior.ANSWER}


@dataclass
class Score:
    correct: bool
    category: str | None = None
    reason: str = ""
    hints: list[str] = field(default_factory=list)
    aligned: bool = False  # passed only after column alignment


def _has(sql: str, pattern: str) -> bool:
    return re.search(pattern, sql, re.IGNORECASE) is not None


def sql_hints(case: Case, agent_sql: str | None, gold_sql: str | None) -> list[str]:
    """Probable causes of a wrong answer, from what the gold SQL does and the agent's does not."""
    if not agent_sql or not gold_sql:
        return []
    hints = []
    checks = [
        (r"\bis_test\b", "missing_test_customer_filter"),
        (r"'cancelled'", "missing_cancelled_filter"),
        (r"'rejected'", "missing_rejected_return_filter"),
        (r"\breturn_date\b", "missing_return_date_basis"),
        (r"\bcampaigns\b", "missing_marketing_channel_join"),
    ]
    for pattern, hint in checks:
        if _has(gold_sql, pattern) and not _has(agent_sql, pattern):
            hints.append(hint)
    if _has(agent_sql, r"\bcampaigns\b") and not _has(gold_sql, r"\bcampaigns\b"):
        hints.append("used_marketing_channel_instead_of_storefront")
    start, end = (d.isoformat() for d in case.time_window)
    if not (start in agent_sql and end in agent_sql):
        hints.append("time_window_not_literal_or_different")
    if _has(agent_sql, r"\bcurrent_date\b|\bnow\s*\(|\btoday\s*\("):
        hints.append("used_wall_clock_date")
    return hints


def score_result(
    case: Case,
    result: dict[str, Any],
    expected: ResultSet | None,
    gold_sql: str | None = None,
) -> Score:
    """``result`` is an ``AgentResult.to_dict()``; ``expected`` the gold result (answer cases)."""
    decision = result.get("decision")
    want = case.expected_behavior.value

    if decision == "error":
        if result.get("stopped") == "step_limit":
            return Score(False, "step_limit", result.get("error") or "", [])
        errors = result.get("attempt_errors") or []
        if errors and result.get("attempts", 0) > 0:
            return Score(False, "no_valid_sql", result.get("error") or "", [])
        return Score(False, "model_error", result.get("error") or "", [])

    if decision != want:
        if want == "answer":
            category = "unnecessary_decline"
        elif decision == "answer":
            category = "missed_decline"
        else:
            category = "wrong_decline_type"
        return Score(False, category, f"behaviour: got {decision}, expected {want}")

    if case.expected_behavior is not ExpectedBehavior.ANSWER:
        return Score(True)

    assert case.compare is not None and expected is not None
    actual = ResultSet(result.get("columns") or [], [tuple(r) for r in result.get("rows") or []])
    cmp = compare(
        expected, actual, ordered=case.compare.ordered, rel_tol=case.compare.float_rel_tol
    )
    if cmp.match:
        return Score(True, aligned=cmp.projection is not None)
    shape = "row count" in cmp.reason or "column count" in cmp.reason
    return Score(
        False,
        "shape_mismatch" if shape else "wrong_values",
        cmp.reason,
        sql_hints(case, result.get("sql"), gold_sql),
    )
