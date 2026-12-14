"""Markdown comparison of one or more eval runs (e.g. baseline vs. full context).

uv run aae-report reports/runs/A.jsonl reports/runs/B.jsonl > reports/compare.md
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from typing import Any

from analytics_agent_evals.evaluate import read_jsonl, summarize
from analytics_agent_evals.scoring import CATEGORIES


def _label(rows: list[dict[str, Any]]) -> str:
    r = rows[0]
    return f"{r['model']} / {r['context_mode']} / {r.get('agent_kind', 'workflow')}"


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{x:.0%}"


def render(runs: list[list[dict[str, Any]]]) -> str:
    sums = [summarize(r) for r in runs]
    labels = [_label(r) for r in runs]
    head = "| | " + " | ".join(labels) + " |\n|---|" + "---|" * len(runs)
    out = ["# Eval comparison", "", head]

    def row(name: str, values: list[str]) -> None:
        out.append(f"| {name} | " + " | ".join(values) + " |")

    row("cases x repeats", [f"{s['cases']} x {s['runs'] // max(s['cases'], 1)}" for s in sums])
    row("accuracy (strict)", [_pct(s["accuracy"]) for s in sums])
    if all(s.get("answer_accuracy") is not None for s in sums):
        row("answer-level accuracy", [_pct(s["answer_accuracy"]) for s in sums])
        row(
            "answer-only / strict-only / undetermined",
            [f"{s['answer_only']} / {s['strict_only']} / {s['answer_undetermined']}" for s in sums],
        )
    row("always correct / flaky", [f"{s['always_correct']} / {s['flaky']}" for s in sums])
    behaviours = sorted({b for s in sums for b in s["by_expected_behavior"]})
    for b in behaviours:
        row(f"accuracy: {b}", [_pct(s["by_expected_behavior"].get(b)) for s in sums])
    domains = sorted({d for s in sums for d in s["by_domain"]})
    for d in domains:
        row(f"accuracy: {d}", [_pct(s["by_domain"].get(d)) for s in sums])
    for c in CATEGORIES:
        if any(s["fail_categories"].get(c) for s in sums):
            row(f"fail: {c}", [str(s["fail_categories"].get(c, 0)) for s in sums])
    row(
        "input / output tokens",
        [
            f"{s['usage']['input_tokens'] + s['usage']['cache_read_input_tokens'] + s['usage']['cache_creation_input_tokens']:,} / {s['usage']['output_tokens']:,}"
            for s in sums
        ],
    )
    row("model calls: mean / max", [f"{s['mean_steps']:.1f} / {s['max_steps']}" for s in sums])
    row("SQL runs", [str(s["sql_runs"]) for s in sums])
    row("guard blocks / SQL errors", [f"{s['guard_blocks']} / {s['sql_errors']}" for s in sums])
    row("step_limit", [str(s["step_limit"]) for s in sums])
    row(
        "read context (cases)",
        ["-" if s["read_context"] is None else str(s["read_context"]) for s in sums],
    )
    row("est. cost (USD)", [f"{s['est_cost_usd']:.4f}" for s in sums])
    row(
        "p50 / p95 latency (s)",
        [f"{s['p50_latency_ms'] / 1000:.1f} / {s['p95_latency_ms'] / 1000:.1f}" for s in sums],
    )

    per_case: dict[str, list[str]] = defaultdict(lambda: ["-"] * len(runs))
    for i, rows in enumerate(runs):
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            grouped[r["case_id"]].append(r)
        for cid, rs in grouped.items():
            ok = sum(r["correct"] for r in rs)
            cats = sorted({r["fail_category"] for r in rs if r["fail_category"]})
            per_case[cid][i] = f"{ok}/{len(rs)}" + (f" {', '.join(cats)}" if cats else "")
    out += ["", "## Per case", "", "| case | " + " | ".join(labels) + " |"]
    out.append("|---|" + "---|" * len(runs))
    for cid in sorted(per_case):
        out.append(f"| {cid} | " + " | ".join(per_case[cid]) + " |")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Compare eval runs as a markdown table.")
    p.add_argument("runs", nargs="+", type=Path)
    args = p.parse_args(argv)
    print(render([read_jsonl(path) for path in args.runs]), end="")


if __name__ == "__main__":
    main()
