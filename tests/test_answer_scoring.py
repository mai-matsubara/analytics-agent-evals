"""Answer-level scoring: numbers and labels in the answer text vs. the gold result."""

import pytest

from analytics_agent_evals.answer_scoring import extract_numbers, required_values, score_answer
from analytics_agent_evals.cases import load_cases
from analytics_agent_evals.evaluate import rescore_answers, summarize
from analytics_agent_evals.gate import gate
from analytics_agent_evals.results import ResultSet

CASES = {c.id: c for c in load_cases()}


def rs(columns, rows):
    return ResultSet(columns, [tuple(r) for r in rows])


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("$391,780.51 in October", 391780.51),
        ("about 6.97% of units", 0.0697),
        ("about 6.97% of units", 6.97),
        ("$37.7K on spend", 37700),
        ("$1.21M from 8,150 orders", 1_210_000),
        ("down -3.5 points", -3.5),
        ("ROAS of 9.8x", 9.8),
    ],
)
def test_extract_numbers(text, value):
    assert any(abs(x - value) < 1e-9 for x in extract_numbers(text))


def test_dates_do_not_produce_negative_numbers():
    nums = extract_numbers("from 2026-10-01 to 2026-10-31")
    assert all(n >= 0 for n in nums)


def test_number_within_tolerance_passes_and_outside_fails():
    case = CASES["q001"]
    gold = rs(["net_revenue"], [[426459.30]])
    ok = {"decision": "answer", "answer": "Net revenue was $426,459.30."}
    near = {"decision": "answer", "answer": "Net revenue was about $426.5K."}
    off = {"decision": "answer", "answer": "Net revenue was $419,025.24."}
    assert score_answer(case, ok, gold).correct is True
    assert score_answer(case, near, gold).correct is True  # 0.01% off
    res = score_answer(case, off, gold)
    assert res.correct is False and "426459" in res.reason


def test_percent_answer_matches_fraction_gold():
    gold = rs(["rate"], [[0.06970]])
    r = {"decision": "answer", "answer": "The unit return rate was 6.97%."}
    assert score_answer(CASES["q001"], r, gold).correct is True


def test_correct_rounding_to_stated_precision_passes():
    gold = rs(["rate"], [[0.0615034]])
    r = {"decision": "answer", "answer": "Electronics 6.2%."}
    assert score_answer(CASES["q001"], r, gold).correct is True
    one_digit = {"decision": "answer", "answer": "about $1M"}
    assert score_answer(CASES["q001"], one_digit, rs(["x"], [[1_210_000.0]])).correct is False


def test_dates_and_codes_do_not_match_values():
    gold = rs(["campaign_name", "roas"], [["email-2026-09", 9.789763]])
    wrong = {
        "decision": "answer",
        "answer": "In October 2026 (2026-10-01 to 2026-10-31) email-2026-09 had ROAS 10.09.",
    }
    right = {"decision": "answer", "answer": "email-2026-09 had the highest ROAS, about 9.79."}
    assert score_answer(CASES["q038"], wrong, gold).correct is False
    assert score_answer(CASES["q038"], right, gold).correct is True


def test_plain_integers_are_exact():
    gold = rs(["n"], [[9.79]])
    assert (
        score_answer(CASES["q001"], {"decision": "answer", "answer": "10"}, gold).correct is False
    )


def test_any_identifier_column_identifies_the_row():
    gold = rs(["product_id", "sku"], [[55, "BEA-0055"], [110, "ELE-0110"]])
    by_sku = {"decision": "answer", "answer": "Two products: BEA-0055 and ELE-0110."}
    by_id = {"decision": "answer", "answer": "Product ids 55 and 110."}
    one = {"decision": "answer", "answer": "Only BEA-0055."}
    assert score_answer(CASES["q008"], by_sku, gold).correct is True
    assert score_answer(CASES["q008"], by_id, gold).correct is True
    assert score_answer(CASES["q008"], one, gold).correct is False


def test_rounded_too_far_fails():
    gold = rs(["rate"], [[0.08805]])
    r = {"decision": "answer", "answer": "About 9.0% on a unit basis."}
    assert score_answer(CASES["q001"], r, gold).correct is False


def test_labels_normalized_and_extra_rows_allowed():
    gold = rs(["warehouse_code", "days"], [["WH-NA1", 1796]])
    r = {
        "decision": "answer",
        "answer": "WH NA1 had the most, with 1,796. WH-EU1 had 1,761 and WH-AP1 1,756.",
    }
    assert score_answer(CASES["q031"], r, gold).correct is True


def test_dates_are_not_required():
    gold = rs(["month", "net_revenue"], [["2026-07-01", 374293.77], ["2026-08-01", 390316.13]])
    r = {"decision": "answer", "answer": "July $374,293.77; August $390,316.13."}
    assert score_answer(CASES["q013"], r, gold).correct is True


def test_behaviour_is_judged_like_strict():
    r = {"decision": "answer", "answer": "Email was best with ROAS 9.79."}
    res = score_answer(CASES["q025"], r, None)
    assert res.correct is False and "behaviour" in res.reason
    assert score_answer(CASES["q025"], {"decision": "clarify", "answer": "?"}, None).correct


def test_undetermined_cases():
    gold = rs(["x"], [[1.0]])
    assert score_answer(CASES["q001"], {"decision": "answer", "answer": ""}, gold).correct is None
    big = rs(["id"], [[i] for i in range(30)])
    assert required_values(big) is None
    assert score_answer(CASES["q001"], {"decision": "answer", "answer": "1"}, big).correct is None


def test_per_case_tolerance():
    case = CASES["q001"].model_copy(deep=True)
    case.compare.answer_rel_tol = 0.05
    gold = rs(["net_revenue"], [[426459.30]])
    r = {"decision": "answer", "answer": "Roughly $419K."}
    assert score_answer(case, r, gold).correct is True


def test_rescore_and_summary_count_both_disagreements(con):
    gold_q001 = con.execute(CASES["q001"].gold_sql_text()).fetchone()[0]
    rows = [
        # strict fails (wrong table), answer text right -> answer-only
        {
            "case_id": "q001",
            "expected_behavior": "answer",
            "domain": "sales_returns",
            "correct": False,
            "decision": "answer",
            "answer": f"${gold_q001:,.2f}",
        },
        # strict passes, answer text states another number -> strict-only
        {
            "case_id": "q001",
            "expected_behavior": "answer",
            "domain": "sales_returns",
            "correct": True,
            "decision": "answer",
            "answer": "$1.",
        },
        {
            "case_id": "q021",
            "expected_behavior": "decline_out_of_range",
            "domain": "sales_returns",
            "correct": True,
            "decision": "decline_out_of_range",
            "answer": "No data.",
        },
    ]
    base = {
        "usage": {},
        "model": "m",
        "context_mode": "full",
        "latency_ms": 1,
        "fail_category": None,
    }
    rows = [{**base, **r} for r in rows]
    out = rescore_answers(rows, list(CASES.values()), con)
    assert [r["answer_correct"] for r in out] == [True, False, True]
    s = summarize(out)
    assert s["answer_only"] == 1 and s["strict_only"] == 1 and s["answer_undetermined"] == 0
    res = gate(out, out)
    assert res.answer_accuracy == (2 / 3, 2 / 3)
    assert "answer-level accuracy (not gated)" in res.to_markdown()


def test_rescore_refuses_redacted_rows(con):
    rows = [{"case_id": "q001", "decision": "answer", "correct": False}]
    with pytest.raises(ValueError, match="redacted"):
        rescore_answers(rows, list(CASES.values()), con)


def test_holdout_rows_keep_answer_level_counts_only(con):
    from analytics_agent_evals.context import load_metrics, load_schema
    from analytics_agent_evals.evaluate import run_eval
    from analytics_agent_evals.llm import ScriptedToolLLM
    from analytics_agent_evals.react import ReactAgent

    gold = CASES["q001"].gold_sql_text()
    value = con.execute(gold).fetchone()[0]
    turns = [
        [{"type": "tool_use", "id": "r", "name": "run_sql", "input": {"sql": gold}}],
        [
            {
                "type": "tool_use",
                "id": "s",
                "name": "submit_answer",
                "input": {
                    "decision": "answer",
                    "domain": "sales_returns",
                    "sql": gold,
                    "answer": f"${value:,.2f}",
                },
            }
        ],
    ]
    agent = ReactAgent(ScriptedToolLLM(turns), con, load_schema(), load_metrics())
    row = run_eval(agent, [CASES["q001"]], "t", split="holdout")[0]
    assert row["answer_correct"] is True
    assert "answer" not in row and "answer_reason" not in row
    assert summarize([row])["answer_accuracy"] == 1.0
