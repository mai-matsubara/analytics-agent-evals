"""Run the gold SQL and pin its results.

``uv run aae-gold`` (check mode) regenerates nothing: it runs every gold query
against the warehouse in ``--data`` and compares with ``evals/expected/``.
``uv run aae-gold --update`` rewrites the expected files after an intentional
change to the generator or to a gold query; review the diff before committing.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import duckdb

from analytics_agent_evals import datagen
from analytics_agent_evals.cases import REPO_ROOT, Case, ExpectedBehavior, load_cases
from analytics_agent_evals.results import ResultSet, compare, run_query
from analytics_agent_evals.warehouse import connect, data_fingerprint

EXPECTED_DIR = REPO_ROOT / "evals" / "expected"
FINGERPRINT_FILE = EXPECTED_DIR / "data_fingerprint.json"


def answer_cases(cases: list[Case]) -> list[Case]:
    return [c for c in cases if c.expected_behavior is ExpectedBehavior.ANSWER]


def run_gold(con: duckdb.DuckDBPyConnection, case: Case) -> ResultSet:
    return run_query(con, case.gold_sql_text())


def expected_path(case: Case) -> Path:
    return EXPECTED_DIR / f"{case.id}.json"


def load_expected(case: Case) -> ResultSet:
    return ResultSet.from_json(json.loads(expected_path(case).read_text()))


def _dump(obj: object, path: Path) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=False) + "\n")


def check(con: duckdb.DuckDBPyConnection, cases: list[Case]) -> list[str]:
    problems = []
    stored = json.loads(FINGERPRINT_FILE.read_text())
    current = data_fingerprint(con)
    for table, fp in current.items():
        if stored.get(table) != fp:
            problems.append(f"data drift in {table}: {fp} != stored {stored.get(table)}")
    for case in answer_cases(cases):
        assert case.compare is not None
        result = compare(
            load_expected(case),
            run_gold(con, case),
            ordered=case.compare.ordered,
            rel_tol=case.compare.float_rel_tol,
        )
        if not result.match:
            problems.append(f"{case.id}: {result.reason}")
    return problems


def update(con: duckdb.DuckDBPyConnection, cases: list[Case]) -> None:
    EXPECTED_DIR.mkdir(parents=True, exist_ok=True)
    _dump(data_fingerprint(con), FINGERPRINT_FILE)
    for case in answer_cases(cases):
        assert case.compare is not None
        result = run_gold(con, case)
        if not case.compare.ordered:
            result = result.canonical()
        _dump(result.to_json(), expected_path(case))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run gold SQL and check/pin expected results.")
    parser.add_argument("--data", type=Path, default=Path("data/warehouse"))
    parser.add_argument("--update", action="store_true", help="rewrite evals/expected/")
    args = parser.parse_args(argv)

    if not args.data.exists():
        datagen.write(datagen.generate(), args.data)
    con = connect(args.data)
    cases = load_cases()
    if args.update:
        update(con, cases)
        print(f"updated {EXPECTED_DIR}")
        return
    problems = check(con, cases)
    for p in problems:
        print(f"FAIL {p}")
    n = len(answer_cases(cases))
    failed_cases = {p.split(":")[0] for p in problems if not p.startswith("data drift")}
    print(f"{n - len(failed_cases)}/{n} gold queries match expected")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
