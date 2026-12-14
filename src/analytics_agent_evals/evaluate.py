"""Minimal eval runner: run cases through the agent, score, write JSONL.

Phase 2 scope: exact behaviour match and value-based result comparison
(``results.compare``) only. The failure taxonomy, held-out split, multi-run
statistics and the CI gate arrive in Phase 3.

Each case runs inside an ``aae.eval.case`` span; the agent's ``aae.ask`` trace is
its child, and the JSONL row stores the ``trace_id`` so a failing row can be
opened in Jaeger or Langfuse.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
from pathlib import Path
from typing import Any

from analytics_agent_evals import telemetry
from analytics_agent_evals.agent import AnalyticsAgent
from analytics_agent_evals.cases import REPO_ROOT, Case, ExpectedBehavior, load_cases
from analytics_agent_evals.gold import load_expected
from analytics_agent_evals.llm import Usage
from analytics_agent_evals.results import ResultSet, compare

RUNS_DIR = REPO_ROOT / "reports" / "runs"


def _git_commit() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def score(case: Case, decision: str, columns: list[str], rows: list[list[Any]]) -> tuple[bool, str]:
    expected = case.expected_behavior.value
    if decision != expected:
        return False, f"behaviour: got {decision}, expected {expected}"
    if case.expected_behavior is not ExpectedBehavior.ANSWER:
        return True, ""
    assert case.compare is not None
    cmp = compare(
        load_expected(case),
        ResultSet(columns, [tuple(r) for r in rows]),
        ordered=case.compare.ordered,
        rel_tol=case.compare.float_rel_tol,
    )
    return cmp.match, cmp.reason


def run_eval(agent: AnalyticsAgent, cases: list[Case], run_id: str) -> list[dict[str, Any]]:
    commit = _git_commit()
    rows: list[dict[str, Any]] = []
    for case in cases:
        with telemetry.stage(
            "aae.eval.case", **{"aae.case_id": case.id, "aae.run_id": run_id}
        ) as span:
            result = agent.ask(case.question, **{"aae.case_id": case.id})
            correct, reason = score(case, result.decision, result.columns, result.rows)
            span.set_attribute("aae.correct", correct)
            if reason:
                span.set_attribute("aae.fail_reason", reason)
        rows.append(
            {
                "run_id": run_id,
                "case_id": case.id,
                "expected_behavior": case.expected_behavior.value,
                "correct": correct,
                "fail_reason": reason or None,
                "tags": case.tags,
                "git_commit": commit,
                **result.to_dict(),
                "rows": result.rows[:50],
                "cost_usd": result.usage.cost_usd(result.model or ""),
            }
        )
    return rows


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total = Usage()
    for r in rows:
        total += Usage(**r["usage"])
    model = rows[0]["model"] if rows else ""
    return {
        "cases": len(rows),
        "correct": sum(r["correct"] for r in rows),
        "accuracy": (sum(r["correct"] for r in rows) / len(rows)) if rows else None,
        "usage": total.__dict__,
        "est_cost_usd": total.cost_usd(model),
        "p50_latency_ms": sorted(r["latency_ms"] for r in rows)[len(rows) // 2] if rows else None,
    }


def main(argv: list[str] | None = None) -> None:
    from analytics_agent_evals.runtime import build_agent

    p = argparse.ArgumentParser(description="Run eval cases against the live agent (uses the API).")
    p.add_argument("--model", default=None, help="default: AAE_MODEL or claude-sonnet-5-5")
    p.add_argument("--context-mode", choices=["schema_only", "full"], default="full")
    p.add_argument("--cases", type=Path, default=REPO_ROOT / "evals" / "cases" / "dev.jsonl")
    p.add_argument("--ids", nargs="*", help="only these case ids")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)

    agent = build_agent(model=args.model, context_mode=args.context_mode)
    cases = load_cases(args.cases)
    if args.ids:
        cases = [c for c in cases if c.id in set(args.ids)]
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{stamp}-{agent.llm.model}-{args.context_mode}"
    rows = run_eval(agent, cases, run_id)
    telemetry.flush()

    out = args.out or RUNS_DIR / f"{run_id}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        f.writelines(json.dumps(r, default=str) + "\n" for r in rows)
    for r in rows:
        mark = "PASS" if r["correct"] else "FAIL"
        print(f"{mark} {r['case_id']} {r['fail_reason'] or ''}")
    print(json.dumps(summarize(rows), indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
