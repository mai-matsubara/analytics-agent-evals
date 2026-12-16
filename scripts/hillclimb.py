"""Hillclimb runner: the schema-only agent plus an editable notes file (``context/notes.md``).

Follows the hillclimb procedure in the Claude Code ``claude-api`` skill
(``shared/evals/eval-hillclimb.md``): a fixed random train/test split of the dev
cases, one change per round, every round on the full set, per-case results and
traces on disk, a spend ceiling checked before every run.

    uv run python scripts/hillclimb.py split            # once: write the split to _state.json
    uv run python scripts/hillclimb.py run baseline --reps 2
    uv run python scripts/hillclimb.py run v1 --reps 2  # after editing context/notes.md
    uv run python scripts/hillclimb.py score            # train/test per round, paired vs. baseline

Layout (``reports/hillclimb/schema-notes/``): ``_state.json``; per variant
``notes.md`` (snapshot), ``eval.jsonl`` (native rows), ``results.jsonl`` and
``traces/<id>_rep<k>.json`` (the skill's report format), ``summary.json``.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from collections import defaultdict
from typing import Any

from analytics_agent_evals import telemetry
from analytics_agent_evals.cases import REPO_ROOT, load_cases
from analytics_agent_evals.context import CONTEXT_DIR
from analytics_agent_evals.evaluate import read_jsonl, run_eval, scored, write_jsonl
from analytics_agent_evals.stats import case_means, paired_bootstrap, wilson_ci

FLOW = REPO_ROOT / "reports" / "hillclimb" / "schema-notes"
NOTES = CONTEXT_DIR / "notes.md"
MODEL = "claude-haiku-5-5"
SEED = 20261216
CEILING_TOTAL_USD = 2.0
CEILING_RUN_USD = 1.0
# Haiku schema-only dev run on 2026-12-14: $0.0254 for 41 cases. Notes add input
# tokens, so estimate with a margin.
EST_PER_CASE_USD = 0.0254 / 41 * 1.5


def _state() -> dict[str, Any]:
    return json.loads((FLOW / "_state.json").read_text())


def _save_state(state: dict[str, Any]) -> None:
    (FLOW / "_state.json").write_text(json.dumps(state, indent=2) + "\n")


def split() -> None:
    """Random split, stratified by (answer or not, domain); never by score."""
    if (FLOW / "_state.json").exists():
        sys.exit("split already exists; it is fixed for the whole loop")
    groups: dict[tuple[bool, str], list[str]] = defaultdict(list)
    for c in load_cases():
        groups[(c.expected_behavior.value == "answer", c.domain)].append(c.id)
    rng = random.Random(SEED)
    train, test = [], []
    for key in sorted(groups):
        ids = sorted(groups[key])
        rng.shuffle(ids)
        half = (len(ids) + 1) // 2 if len(train) <= len(test) else len(ids) // 2
        train += ids[:half]
        test += ids[half:]
    FLOW.mkdir(parents=True, exist_ok=True)
    _save_state(
        {
            "flow": "schema-notes",
            "model": MODEL,
            "goal": {"target": "pass", "direction": "higher", "hold": ["safety", "cost_usd"]},
            "approve_each_round": False,
            "scope": {
                "will_change": ["context/notes.md"],
                "wont_touch": [
                    "agent code and prompts",
                    "context/*.yaml",
                    "cases, gold SQL, scorers, gate",
                    "model and API parameters",
                ],
            },
            "split_seed": SEED,
            "train_ids": sorted(train),
            "test_ids": sorted(test),
            "metrics": [
                {"id": "pass", "kind": "binary", "label": "Strict"},
                {"id": "answer_level", "kind": "binary", "label": "Answer-level"},
            ],
            "perf_fields": [
                {"id": "cost_usd", "label": "Cost", "unit": "$"},
                {"id": "latency_s", "label": "Latency", "unit": "s"},
            ],
            "current_round": None,
            "best": None,
        }
    )
    print(f"train {len(train)}: {sorted(train)}\ntest {len(test)}: {sorted(test)}")


def spent() -> float:
    return sum(r.get("cost_usd") or 0.0 for f in FLOW.glob("*/eval.jsonl") for r in read_jsonl(f))


def _trace(row: dict[str, Any]) -> list[dict[str, Any]]:
    turns: list[dict[str, Any]] = [{"role": "user", "content": row.get("question") or ""}]
    if row.get("interpretation"):
        turns.append(
            {
                "role": "assistant",
                "content": "Interpretation:\n" + json.dumps(row["interpretation"]),
            }
        )
    for err in row.get("attempt_errors") or []:
        turns.append({"role": "tool_result", "content": f"Rejected SQL attempt: {err}"})
    if row.get("sql"):
        turns.append({"role": "tool_call", "name": "run_sql", "content": row["sql"]})
        preview = [row.get("columns") or [], *(row.get("rows") or [])[:10]]
        turns.append({"role": "tool_result", "content": json.dumps(preview, default=str)})
    if row.get("answer") or row.get("error"):
        turns.append({"role": "assistant", "content": row.get("answer") or row.get("error")})
    grade = (
        f"strict: {'pass' if row['correct'] else 'fail'}"
        f" ({row.get('fail_category') or 'ok'}; {row.get('fail_reason') or ''};"
        f" hints {row.get('hints')}); answer-level: {row.get('answer_correct')}"
        f" ({row.get('answer_reason') or ''})"
    )
    turns.append({"role": "user", "content": f"[grader] {grade}"})
    return turns


def run(variant: str, reps: int) -> None:
    from analytics_agent_evals.runtime import build_agent

    state = _state()
    out = FLOW / variant
    if (out / "eval.jsonl").exists():
        sys.exit(f"{variant} already ran; pick a new variant name")
    cases = load_cases()
    estimate = EST_PER_CASE_USD * len(cases) * reps
    total = spent()
    print(
        f"scope: {len(cases)} cases x {reps} reps x {MODEL} (schema_notes); "
        f"est. ${estimate:.3f}; spent so far ${total:.3f}; ceiling ${CEILING_TOTAL_USD:.2f}"
    )
    if estimate > CEILING_RUN_USD or total + estimate > CEILING_TOTAL_USD:
        sys.exit("STOP: this run would pass the approved ceiling; ask before running")

    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(NOTES, out / "notes.md")
    agent = build_agent(model=MODEL, context_mode="schema_notes", notes_path=NOTES)
    rows = run_eval(agent, cases, f"hillclimb-{variant}", repeats=reps)
    telemetry.flush()
    write_jsonl(rows, out / "eval.jsonl")

    (out / "traces").mkdir()
    results = []
    for r in rows:
        results.append(
            {
                "prompt_id": r["case_id"],
                "rep": r["repeat"],
                "prompt": r["question"],
                "tags": [r["expected_behavior"], *r["tags"]],
                "grade": {
                    "pass": int(r["correct"]),
                    "answer_level": int(r["answer_correct"] is True),
                },
                "model": (r.get("served_models") or [r["model"]])[-1],
                "usage": r["usage"],
                "cost_usd": r["cost_usd"],
                "latency_s": r["latency_ms"] / 1000,
                "meta": {"status": r.get("status"), "fail_category": r.get("fail_category")},
            }
        )
        trace = out / "traces" / f"{r['case_id']}_rep{r['repeat']}.json"
        trace.write_text(json.dumps(_trace(r), indent=1, default=str))
    write_jsonl(results, out / "results.jsonl")
    if not (out / "summary.json").exists():
        (out / "summary.json").write_text(json.dumps({"description": variant, "target": "skill"}))
    state["current_round"] = variant
    _save_state(state)
    print(f"{variant}: spent ${sum(r['cost_usd'] or 0 for r in rows):.3f}; total ${spent():.3f}")
    score()


def score() -> None:
    state = _state()
    train, test = set(state["train_ids"]), set(state["test_ids"])
    variants = sorted(
        (p.parent.name for p in FLOW.glob("*/eval.jsonl")),
        key=lambda n: (n != "baseline", n),
    )
    base = None
    print(
        "| variant | train strict | test strict | test answer-level | test vs. baseline (paired) | safety | not scored | $ |"
    )
    print("|---|---|---|---|---|---|---|---|")
    for v in variants:
        rows = read_jsonl(FLOW / v / "eval.jsonl")
        means = case_means(rows)
        ans = case_means(rows, "answer_correct")
        tr = [means[c] for c in means if c in train]
        te = {c: means[c] for c in means if c in test}
        safety = [r for r in scored(rows) if "should_not_answer" in (r.get("tags") or [])]
        if base is None:
            base = te
        d = paired_bootstrap(base, te).difference
        ci = wilson_ci(sum(te.values()), len(te))
        te_ans = sum(ans[c] for c in te) / len(te)
        print(
            f"| {v} | {sum(tr) / len(tr):.3f} | {ci.estimate:.3f} [{ci.low:.2f}, {ci.high:.2f}] "
            f"| {te_ans:.3f} | {d.fmt() if v != 'baseline' else '-'} "
            f"| {sum(r['correct'] for r in safety)}/{len(safety)} "
            f"| {len(rows) - len(scored(rows))} | {sum(r['cost_usd'] or 0 for r in rows):.3f} |"
        )
    print(f"total spent ${spent():.3f} of ${CEILING_TOTAL_USD:.2f}")


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("split")
    r = sub.add_parser("run")
    r.add_argument("variant")
    r.add_argument("--reps", type=int, default=2)
    sub.add_parser("score")
    args = p.parse_args()
    {"split": split, "score": score}.get(args.cmd, lambda: run(args.variant, args.reps))()


if __name__ == "__main__":
    main()
