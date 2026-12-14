import json

import pytest

from analytics_agent_evals.cases import load_cases


def test_gold_sql_resolves_relative_to_case_file(tmp_path):
    (tmp_path / "gold").mkdir()
    (tmp_path / "gold" / "x1.sql").write_text("SELECT 1 AS one")
    case = {
        "id": "x1",
        "question": "q",
        "as_of": "2026-11-30",
        "domain": "sales_returns",
        "time_window": ["2026-10-01", "2026-10-31"],
        "expected_behavior": "answer",
        "gold_sql": "gold/x1.sql",
        "compare": {"ordered": False, "key_columns": [], "float_rel_tol": 1e-6},
        "tags": [],
    }
    path = tmp_path / "set.jsonl"
    path.write_text(json.dumps(case) + "\n")
    (loaded,) = load_cases(path)
    assert loaded.gold_sql_text() == "SELECT 1 AS one"
    assert loaded.gold_sql_path() == (tmp_path / "gold" / "x1.sql").resolve()


def test_dev_gold_files_exist():
    for c in load_cases():
        if c.gold_sql:
            assert c.gold_sql_path().is_file(), c.id


def test_unknown_field_rejected(tmp_path):
    path = tmp_path / "bad.jsonl"
    path.write_text(json.dumps({"id": "x", "oops": 1}) + "\n")
    with pytest.raises(ValueError, match="bad.jsonl:1"):
        load_cases(path)
