import json

import pytest

from analytics_agent_evals import gate as gate_mod
from analytics_agent_evals.gate import gate
from analytics_agent_evals.report import render


def run(results, tags=None, repeats=1):
    rows = []
    for cid, ok in results.items():
        for rep in range(repeats):
            rows.append(
                {
                    "case_id": cid,
                    "repeat": rep,
                    "correct": ok if isinstance(ok, bool) else ok[rep],
                    "tags": (tags or {}).get(cid, []),
                    "fail_category": None if (ok is True) else "wrong_values",
                    "expected_behavior": "answer",
                    "domain": "sales_returns",
                    "model": "claude-haiku-5-5",
                    "context_mode": "full",
                    "usage": {"input_tokens": 10, "output_tokens": 2},
                    "latency_ms": 100,
                }
            )
    return rows


def test_identical_runs_pass():
    base = run({"a": True, "b": False})
    assert gate(base, base).passed


def test_one_new_failure_allowed_two_not():
    base = run({f"c{i}": True for i in range(40)})
    one = run({**{f"c{i}": True for i in range(40)}, "c0": False})
    two = run({**{f"c{i}": True for i in range(40)}, "c0": False, "c1": False})
    assert gate(base, one).passed
    res = gate(base, two)
    assert not res.passed and res.new_failures == ["c0", "c1"]


def test_safety_regression_fails_even_when_flaky():
    tags = {"d": ["should_not_answer"]}
    base = run({"d": True}, tags, repeats=2)
    cand = run({"d": [True, False]}, tags, repeats=2)
    res = gate(base, cand, max_new_failures=5, max_accuracy_drop=1.0)
    assert not res.passed and "safety regression on d" in res.failures[0]


def test_accuracy_drop_and_floor():
    base = run({f"c{i}": True for i in range(10)})
    cand = run({f"c{i}": i % 2 == 0 for i in range(10)})
    res = gate(base, cand, max_new_failures=10)
    assert not res.passed and any("accuracy dropped" in f for f in res.failures)
    assert not gate(base, base, min_accuracy=1.1).passed


def test_cases_in_one_run_are_ignored():
    res = gate(run({"a": True}), run({"a": True, "new": False}))
    assert res.passed and res.only_in_one_run == ["new"]


def test_cli_exit_codes(tmp_path, capsys):
    b, c = tmp_path / "b.jsonl", tmp_path / "c.jsonl"
    b.write_text("".join(json.dumps(r) + "\n" for r in run({"a": True, "b": True, "c": True})))
    c.write_text("".join(json.dumps(r) + "\n" for r in run({"a": False, "b": False, "c": True})))
    with pytest.raises(SystemExit) as e:
        gate_mod.main([str(b), str(c)])
    assert e.value.code == 1 and "FAIL" in capsys.readouterr().out
    gate_mod.main([str(tmp_path / "missing.jsonl"), str(c)])  # no baseline: skipped
    assert "gate skipped" in capsys.readouterr().out


def test_report_renders_side_by_side():
    md = render([run({"a": True, "b": False}), run({"a": True, "b": True})])
    assert "| accuracy (strict) | 50% | 100% |" in md
    assert "| b | 0/1 wrong_values | 1/1 |" in md
