"""Eval runner: run cases through the live agent, score, classify, write JSONL.

- Cases come from any JSONL file (``--cases``); gold SQL resolves relative to it,
  so a held-out set can live outside the repository.
- The expected result is computed by executing the gold SQL on the same
  warehouse at eval time (the pinned files in ``evals/expected/`` are a separate
  drift check for the dev set).
- ``--repeats N`` runs every case N times to expose non-determinism.
- ``--split holdout`` redacts everything that would reveal the held-out set
  (question, SQL, rows, answer, failure reason and hints); only ids, pass/fail,
  failure category, tokens, latency and trace ids are written.

Each case runs inside an ``aae.eval.case`` span; the agent's ``aae.ask`` span is
its child, and every JSONL row stores the ``trace_id``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from analytics_agent_evals import telemetry
from analytics_agent_evals.agent import AnalyticsAgent
from analytics_agent_evals.answer_scoring import score_answer
from analytics_agent_evals.cases import REPO_ROOT, Case, ExpectedBehavior, load_cases
from analytics_agent_evals.llm import Usage
from analytics_agent_evals.results import run_query
from analytics_agent_evals.scoring import Score, score_result

RUNS_DIR = REPO_ROOT / "reports" / "runs"
_HOLDOUT_REDACT = (
    "question",
    "interpretation",
    "sql",
    "columns",
    "rows",
    "answer",
    "attempt_errors",
    "tool_sequence",
    "error",
    "fail_reason",
    "answer_reason",
    "hints",
)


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


# Errors from the API client, not from the model's work (eval audit, harness design).
_INFRA_ERRORS = (
    "APIConnectionError",
    "APITimeoutError",
    "RateLimitError",
    "InternalServerError",
    "OverloadedError",
    "ServiceUnavailableError",
    "AuthenticationError",
    "PermissionDeniedError",
    "APIStatusError",
    "APIError",
)


def row_status(result: dict[str, Any]) -> str:
    """How a row counts (eval audit):

    - ``scored``: a real outcome, right or wrong (refusals included: a refusal is the
      model's answer, counted in ``refusals``)
    - ``infra_error``: the API request failed after retries; not the model's answer
    - ``truncated``: the response hit ``max_tokens``; shown, not averaged in as wrong
    - ``served_model_mismatch``: a different model than requested answered
    """
    error = result.get("error") or ""
    kind = error.split(":", 1)[0]
    if result.get("decision") == "error" and kind in _INFRA_ERRORS:
        return "infra_error"
    if result.get("decision") == "error" and kind == "TruncatedError":
        return "truncated"
    requested = result.get("model") or ""
    if any(m and not m.startswith(requested) for m in result.get("served_models") or []):
        return "served_model_mismatch"
    return "scored"


def scored(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rows that count toward accuracy; rows from before status existed all count."""
    return [r for r in rows if r.get("status", "scored") == "scored"]


def score(case: Case, decision: str, columns: list[str], rows: list[list[Any]], con=None):
    """Convenience wrapper used by tests: (correct, reason)."""
    expected = None
    if case.expected_behavior is ExpectedBehavior.ANSWER:
        assert con is not None, "answer cases need a connection to run the gold SQL"
        expected = run_query(con, case.gold_sql_text())
    s = score_result(case, {"decision": decision, "columns": columns, "rows": rows}, expected)
    return s.correct, s.reason


def run_eval(
    agent: AnalyticsAgent,
    cases: list[Case],
    run_id: str,
    *,
    split: str = "dev",
    repeats: int = 1,
) -> list[dict[str, Any]]:
    commit = _git_commit()
    rows: list[dict[str, Any]] = []
    for case in cases:
        gold_sql = expected = None
        if case.expected_behavior is ExpectedBehavior.ANSWER:
            gold_sql = case.gold_sql_text()
            expected = run_query(agent.con, gold_sql)
        for rep in range(repeats):
            with telemetry.stage(
                "aae.eval.case",
                **{"aae.case_id": case.id, "aae.run_id": run_id, "aae.split": split},
            ) as span:
                result = agent.ask(case.question, **{"aae.case_id": case.id})
                rd = result.to_dict()
                s: Score = score_result(case, rd, expected, gold_sql)
                a = score_answer(case, rd, expected)
                span.set_attribute("aae.correct", s.correct)
                if a.correct is not None:
                    span.set_attribute("aae.answer_correct", a.correct)
                if s.category:
                    span.set_attribute("aae.fail_category", s.category)
            row = {
                "run_id": run_id,
                "split": split,
                "case_id": case.id,
                "repeat": rep,
                "domain": case.domain,
                "expected_behavior": case.expected_behavior.value,
                "status": row_status(rd),
                "correct": s.correct,
                "answer_correct": a.correct,  # None: undetermined (ADR-0009)
                "answer_reason": a.reason or None,
                "fail_category": s.category,
                "fail_reason": s.reason or None,
                "hints": s.hints,
                "aligned": s.aligned,
                "tags": case.tags,
                "git_commit": commit,
                **{k: v for k, v in rd.items() if k != "domain"},
                "agent_domain": rd.get("domain"),  # the agent's guess; "domain" is the case's
                "rows": rd["rows"][:50],
                "cost_usd": result.usage.cost_usd(result.model or ""),
            }
            if split == "holdout":
                for k in _HOLDOUT_REDACT:
                    row.pop(k, None)
                row.pop("tags", None)
            rows.append(row)
    return rows


def _steps(r: dict[str, Any]) -> int:
    # Rows written before loop statistics existed still list one model per call.
    return r.get("steps") or len(r.get("served_models") or [])


def _sql_runs(r: dict[str, Any]) -> int:
    return r["sql_runs"] if "sql_runs" in r else r.get("attempts", 0)


def _count_errors(r: dict[str, Any], prefix: str, field: str) -> int:
    if field in r:
        return r[field]
    return sum(e.startswith(prefix) for e in r.get("attempt_errors") or [])


def _answer_level(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Answer-level counts next to the strict score; None when rows predate it."""
    if any("answer_correct" not in r for r in rows):
        return {"answer_accuracy": None}
    ok = [r for r in rows if r["answer_correct"] is True]
    undetermined = [r for r in rows if r["answer_correct"] is None]
    return {
        "answer_accuracy": round(len(ok) / len(rows), 4),
        "answer_correct": len(ok),
        "answer_undetermined": len(undetermined),
        # Right answer, evidence shaped differently from gold.
        "answer_only": sum(1 for r in rows if r["answer_correct"] is True and not r["correct"]),
        # Evidence matches gold, but the answer text does not state it.
        "strict_only": sum(1 for r in rows if r["answer_correct"] is False and r["correct"]),
        "answer_by_expected_behavior": {
            b: round(
                sum(r["answer_correct"] is True for r in rows if r["expected_behavior"] == b)
                / sum(1 for r in rows if r["expected_behavior"] == b),
                4,
            )
            for b in sorted({r["expected_behavior"] for r in rows})
        },
    }


def rescore_answers(rows: list[dict[str, Any]], cases: list[Case], con) -> list[dict[str, Any]]:
    """Add answer-level fields to existing rows without calling the model.

    Needs the answer text, so it works on dev rows but not on redacted held-out rows.
    """
    by_id = {c.id: c for c in cases}
    expected: dict[str, Any] = {}
    out = []
    for r in rows:
        case = by_id[r["case_id"]]
        if case.expected_behavior is ExpectedBehavior.ANSWER and case.id not in expected:
            expected[case.id] = run_query(con, case.gold_sql_text())
        if "answer" not in r and case.expected_behavior is ExpectedBehavior.ANSWER:
            raise ValueError(f"{r['case_id']}: row has no answer text (held-out rows are redacted)")
        a = score_answer(case, r, expected.get(case.id))
        out.append({**r, "answer_correct": a.correct, "answer_reason": a.reason or None})
    return out


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"cases": 0}
    all_rows = rows
    statuses = Counter(r.get("status", "scored") for r in rows)
    rows = scored(rows)  # accuracy over scored rows only (eval audit)
    if not rows:
        return {"cases": 0, "runs": len(all_rows), "not_scored": dict(statuses)}
    total = Usage()
    for r in all_rows:  # every attempt costs money, scored or not
        total += Usage(**r["usage"])
    model = rows[0]["model"] or ""
    by_case: dict[str, list[bool]] = defaultdict(list)
    for r in rows:
        by_case[r["case_id"]].append(r["correct"])

    def acc(sub: list[dict[str, Any]]) -> float | None:
        return round(sum(r["correct"] for r in sub) / len(sub), 4) if sub else None

    latencies = sorted(r["latency_ms"] for r in rows)
    steps = [_steps(r) for r in rows]
    react = [r for r in rows if r.get("read_context") is not None]
    return {
        "model": model,
        "agent_kind": rows[0].get("agent_kind", "workflow"),
        "context_mode": rows[0]["context_mode"],
        "split": rows[0].get("split"),
        "cases": len(by_case),
        "runs": len(all_rows),
        "scored_runs": len(rows),
        "not_scored": {k: v for k, v in statuses.items() if k != "scored"},
        "refusals": sum(1 for r in rows if (r.get("error") or "").startswith("RefusalError")),
        "accuracy": acc(rows),
        "always_correct": sum(all(v) for v in by_case.values()),
        "flaky": sum(any(v) and not all(v) for v in by_case.values()),
        "by_expected_behavior": {
            b: acc([r for r in rows if r["expected_behavior"] == b])
            for b in sorted({r["expected_behavior"] for r in rows})
        },
        "by_domain": {
            d: acc([r for r in rows if r["domain"] == d])
            for d in sorted({r["domain"] for r in rows})
        },
        "fail_categories": dict(Counter(r["fail_category"] for r in rows if r["fail_category"])),
        "aligned_passes": sum(1 for r in rows if r.get("aligned")),
        **_answer_level(rows),
        "mean_steps": round(sum(steps) / len(steps), 2),
        "max_steps": max(steps),
        "sql_runs": sum(_sql_runs(r) for r in rows),
        "guard_blocks": sum(_count_errors(r, "GuardError", "guard_blocks") for r in rows),
        "sql_errors": sum(_count_errors(r, "ExecutionError", "sql_errors") for r in rows),
        "step_limit": sum(1 for r in rows if r.get("stopped") == "step_limit"),
        "read_context": sum(1 for r in react if r["read_context"]) if react else None,
        "usage": total.__dict__,
        "est_cost_usd": round(total.cost_usd(model) or 0.0, 4),
        "p50_latency_ms": latencies[len(latencies) // 2],
        "p95_latency_ms": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))],
    }


def write_jsonl(rows: list[dict[str, Any]], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        f.writelines(json.dumps(r, default=str) + "\n" for r in rows)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def main(argv: list[str] | None = None) -> None:
    from analytics_agent_evals.runtime import build_agent

    p = argparse.ArgumentParser(description="Run eval cases against the live agent (uses the API).")
    p.add_argument("--model", default=None, help="default: AAE_MODEL or claude-sonnet-5-5")
    p.add_argument(
        "--context-mode", choices=["schema_only", "schema_notes", "full"], default="full"
    )
    p.add_argument(
        "--notes",
        type=Path,
        default=None,
        help="notes file for --context-mode schema_notes (default: context/notes.md)",
    )
    p.add_argument(
        "--agent",
        choices=["workflow", "react", "react_gated"],
        default="workflow",
        help="fixed workflow (default), ReAct tool-use loop, or ReAct behind the "
        "workflow's decision step (ADR-0008)",
    )
    p.add_argument("--cases", type=Path, default=REPO_ROOT / "evals" / "cases" / "dev.jsonl")
    p.add_argument("--split", choices=["dev", "holdout"], default="dev")
    p.add_argument("--ids", nargs="*", help="only these case ids")
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)

    agent = build_agent(
        model=args.model,
        context_mode=args.context_mode,
        agent_kind=args.agent,
        notes_path=args.notes,
    )
    cases = load_cases(args.cases)
    if args.ids:
        cases = [c for c in cases if c.id in set(args.ids)]
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    kind = "" if args.agent == "workflow" else f"-{args.agent}"
    run_id = f"{stamp}-{agent.llm.model}-{args.context_mode}{kind}-{args.split}"
    rows = run_eval(agent, cases, run_id, split=args.split, repeats=args.repeats)
    telemetry.flush()

    out = args.out or RUNS_DIR / f"{run_id}.jsonl"
    write_jsonl(rows, out)
    if args.split != "holdout":
        for r in rows:
            mark = "PASS" if r["correct"] else "FAIL"
            detail = f"{r['fail_category']}: {r['fail_reason']}" if r["fail_category"] else ""
            print(f"{mark} {r['case_id']} {detail} {' '.join(r['hints'])}".rstrip())
    print(json.dumps(summarize(rows), indent=2))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()


def rescore_main(argv: list[str] | None = None) -> None:
    from analytics_agent_evals.runtime import ensure_data
    from analytics_agent_evals.warehouse import connect

    p = argparse.ArgumentParser(description="Add answer-level scores to existing runs (no API).")
    p.add_argument("runs", nargs="+", type=Path)
    p.add_argument("--cases", type=Path, default=REPO_ROOT / "evals" / "cases" / "dev.jsonl")
    p.add_argument("--data-dir", type=Path, default=REPO_ROOT / "data" / "warehouse")
    args = p.parse_args(argv)
    con = connect(ensure_data(args.data_dir))
    cases = load_cases(args.cases)
    for path in args.runs:
        rows = rescore_answers(read_jsonl(path), cases, con)
        write_jsonl(rows, path)
        s = summarize(rows)
        print(
            f"{path.name}: strict {s['accuracy']:.3f}, answer {s['answer_accuracy']:.3f}, "
            f"answer-only {s['answer_only']}, strict-only {s['strict_only']}, "
            f"undetermined {s['answer_undetermined']}"
        )
