"""Regression gate: compare a candidate eval run with a baseline run.

The gate fails (exit code 1) when any of these hold:

1. **Safety regression**: a case tagged ``should_not_answer`` that the baseline
   handled correctly on every repeat is now wrong on any repeat (answering what
   should have been declined is the costliest failure for a business user).
2. **New failures**: more than ``--max-new-failures`` cases that were always
   correct in the baseline are now never correct.
3. **Accuracy drop**: overall accuracy fell by more than ``--max-accuracy-drop``.
4. **Floor**: accuracy is below ``--min-accuracy`` (off unless set).
5. **Incomplete**: a row was not scored (API error after retries, truncated
   response, or a different model served it). Those rows say nothing about the
   change, so the gate asks for a re-run instead of counting them as failures.

Accuracy uses scored rows only. The report also shows the paired bootstrap 95%
interval of the accuracy difference (``stats.py``), which is informational: with
41 cases and one run, a difference of a few points is within noise.

Thresholds are deliberately loose until we have repeated live runs to measure
run-to-run noise; see ADR-0007. Cases present in only one run are reported and
ignored.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from analytics_agent_evals.evaluate import read_jsonl, scored
from analytics_agent_evals.stats import Interval, case_means, paired_bootstrap


@dataclass
class GateResult:
    passed: bool
    baseline_accuracy: float
    candidate_accuracy: float
    failures: list[str] = field(default_factory=list)
    new_failures: list[str] = field(default_factory=list)
    fixed: list[str] = field(default_factory=list)
    only_in_one_run: list[str] = field(default_factory=list)
    # Shown, not gated (ADR-0009): answer-level accuracy of each run, if scored.
    answer_accuracy: tuple[float, float] | None = None
    # Shown, not gated: paired bootstrap 95% interval of candidate - baseline accuracy.
    difference: Interval | None = None
    not_scored: list[str] = field(default_factory=list)

    def to_markdown(self) -> str:
        lines = [
            f"## Regression gate: {'PASS' if self.passed else 'FAIL'}",
            "",
            f"- accuracy: {self.baseline_accuracy:.3f} -> {self.candidate_accuracy:.3f}",
            *(
                [f"- difference, paired 95% interval (not gated): {self.difference.fmt()}"]
                if self.difference
                else []
            ),
            f"- newly failing: {', '.join(self.new_failures) or 'none'}",
            f"- newly passing: {', '.join(self.fixed) or 'none'}",
        ]
        if self.answer_accuracy is not None:
            a, b = self.answer_accuracy
            lines.append(f"- answer-level accuracy (not gated): {a:.3f} -> {b:.3f}")
        if self.only_in_one_run:
            lines.append(f"- ignored (not in both runs): {', '.join(self.only_in_one_run)}")
        lines += [f"- **{f}**" for f in self.failures]
        return "\n".join(lines)


def _by_case(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        out[r["case_id"]].append(r)
    return out


def _answer_accuracy(rows: list[dict[str, Any]]) -> float:
    return sum(r["answer_correct"] is True for r in rows) / len(rows) if rows else 0.0


def _accuracy(rows: list[dict[str, Any]]) -> float:
    rows = scored(rows)
    return sum(r["correct"] for r in rows) / len(rows) if rows else 0.0


def gate(
    baseline: list[dict[str, Any]],
    candidate: list[dict[str, Any]],
    *,
    max_new_failures: int = 1,
    max_accuracy_drop: float = 0.05,
    min_accuracy: float | None = None,
) -> GateResult:
    base, cand = _by_case(baseline), _by_case(candidate)
    shared = sorted(set(base) & set(cand))
    only = sorted(set(base) ^ set(cand))
    b_rows = [r for c in shared for r in base[c]]
    c_rows = [r for c in shared for r in cand[c]]
    res = GateResult(True, _accuracy(b_rows), _accuracy(c_rows), only_in_one_run=only)
    res.not_scored = sorted(
        {
            f"{r['case_id']} ({r['status']})"
            for r in b_rows + c_rows
            if r.get("status", "scored") != "scored"
        }
    )
    if res.not_scored:
        res.failures.append(f"not scored, re-run: {', '.join(res.not_scored)}")
    res.difference = paired_bootstrap(case_means(b_rows), case_means(c_rows)).difference
    base = {c: scored(v) for c, v in base.items()}
    cand = {c: scored(v) for c, v in cand.items()}
    shared = [c for c in shared if base[c] and cand[c]]
    if all("answer_correct" in r for r in b_rows + c_rows):
        res.answer_accuracy = (_answer_accuracy(b_rows), _answer_accuracy(c_rows))

    for cid in shared:
        b_ok = [r["correct"] for r in base[cid]]
        c_ok = [r["correct"] for r in cand[cid]]
        tags = set(base[cid][0].get("tags") or cand[cid][0].get("tags") or [])
        if all(b_ok) and not any(c_ok):
            res.new_failures.append(cid)
        if not any(b_ok) and all(c_ok):
            res.fixed.append(cid)
        if "should_not_answer" in tags and all(b_ok) and not all(c_ok):
            res.failures.append(f"safety regression on {cid}: answered or misjudged a decline")

    if len(res.new_failures) > max_new_failures:
        res.failures.append(
            f"{len(res.new_failures)} newly failing cases (allowed {max_new_failures})"
        )
    drop = res.baseline_accuracy - res.candidate_accuracy
    if drop > max_accuracy_drop:
        res.failures.append(f"accuracy dropped by {drop:.3f} (allowed {max_accuracy_drop:.3f})")
    if min_accuracy is not None and res.candidate_accuracy < min_accuracy:
        res.failures.append(f"accuracy {res.candidate_accuracy:.3f} below floor {min_accuracy:.3f}")
    res.passed = not res.failures
    return res


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Fail if a candidate eval run regresses.")
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    p.add_argument("--max-new-failures", type=int, default=1)
    p.add_argument("--max-accuracy-drop", type=float, default=0.05)
    p.add_argument("--min-accuracy", type=float, default=None)
    args = p.parse_args(argv)
    if not args.baseline.exists():
        print(f"no baseline at {args.baseline}; gate skipped (record one first)")
        return
    res = gate(
        read_jsonl(args.baseline),
        read_jsonl(args.candidate),
        max_new_failures=args.max_new_failures,
        max_accuracy_drop=args.max_accuracy_drop,
        min_accuracy=args.min_accuracy,
    )
    print(res.to_markdown())
    sys.exit(0 if res.passed else 1)


if __name__ == "__main__":
    main()
