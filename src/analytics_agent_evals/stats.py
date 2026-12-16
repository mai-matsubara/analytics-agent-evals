"""Confidence intervals for eval results: is a difference larger than the noise?

- ``wilson_ci``: one run's accuracy (Wilson score interval; unlike a bootstrap it
  does not collapse to zero width at 0% or 100%).
- ``bootstrap_ci``: percentile bootstrap of a mean over cases.
- ``paired_bootstrap``: two runs on the same cases; resamples cases and recomputes
  the difference, so the per-case pairing is kept. Also reports the discordant
  cases (passed in only one run), which is where any difference comes from.
- ``unpaired_bootstrap``: the difference between two runs known only as counts
  (held-out results are published as aggregates); wider than the paired version.

Resampling cases measures how much the score depends on which cases happened to
be in the set. It does not measure run-to-run noise from the model; that needs
repeated runs (``aae-eval --repeats``). With one run per configuration, treat these
intervals as a lower bound on the uncertainty.

CLI: ``aae-ci RUN.jsonl [RUN.jsonl ...]`` prints each run's accuracy with a 95%
interval and, for every later run, the paired difference from the first.
"""

from __future__ import annotations

import argparse
import math
import random
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DRAWS = 10_000


@dataclass
class Interval:
    estimate: float
    low: float
    high: float

    def fmt(self, pct: bool = True) -> str:
        if pct:
            return f"{self.estimate:+.0%} [{self.low:+.0%}, {self.high:+.0%}]"
        return f"{self.estimate:.3f} [{self.low:.3f}, {self.high:.3f}]"


def _percentiles(values: list[float], level: float) -> tuple[float, float]:
    values = sorted(values)
    tail = (1 - level) / 2
    lo = values[int(tail * (len(values) - 1))]
    hi = values[round((1 - tail) * (len(values) - 1))]
    return lo, hi


def bootstrap_ci(
    passes: list[float], *, draws: int = DRAWS, level: float = 0.95, seed: int = 0
) -> Interval:
    """95% percentile bootstrap of the mean pass rate, resampling cases."""
    n = len(passes)
    rng = random.Random(seed)
    means = [sum(passes[rng.randrange(n)] for _ in range(n)) / n for _ in range(draws)]
    return Interval(sum(passes) / n, *_percentiles(means, level))


def wilson_ci(correct: float, total: int, z: float = 1.96) -> Interval:
    """95% Wilson score interval for a pass rate."""
    p = correct / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return Interval(p, max(0.0, centre - half), min(1.0, centre + half))


def unpaired_bootstrap(
    a: tuple[int, int],
    b: tuple[int, int],
    *,
    draws: int = DRAWS,
    level: float = 0.95,
    seed: int = 0,
) -> Interval:
    """Difference of pass rates b - a from (correct, total) counts, runs resampled independently."""
    rng = random.Random(seed)
    (ka, na), (kb, nb) = a, b
    xa = [1] * ka + [0] * (na - ka)
    xb = [1] * kb + [0] * (nb - kb)
    diffs = [
        sum(xb[rng.randrange(nb)] for _ in range(nb)) / nb
        - sum(xa[rng.randrange(na)] for _ in range(na)) / na
        for _ in range(draws)
    ]
    return Interval(kb / nb - ka / na, *_percentiles(diffs, level))


@dataclass
class Paired:
    difference: Interval  # b - a
    only_a: list[str]  # passed in a, failed in b
    only_b: list[str]  # passed in b, failed in a
    cases: int

    @property
    def significant(self) -> bool:
        return self.difference.low > 0 or self.difference.high < 0


def case_means(rows: list[dict[str, Any]], field: str = "correct") -> dict[str, float]:
    """Per-case pass rate (the mean over repeats); unscored rows are left out."""
    by_case: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        if r.get("status", "scored") != "scored":
            continue
        by_case[r["case_id"]].append(1.0 if r.get(field) is True else 0.0)
    return {c: sum(v) / len(v) for c, v in by_case.items()}


def paired_bootstrap(
    a: dict[str, float],
    b: dict[str, float],
    *,
    draws: int = DRAWS,
    level: float = 0.95,
    seed: int = 0,
) -> Paired:
    """Difference b - a over the cases both runs scored, resampling cases in pairs."""
    shared = sorted(set(a) & set(b))
    diffs = [b[c] - a[c] for c in shared]
    ci = bootstrap_ci(diffs, draws=draws, level=level, seed=seed)
    return Paired(
        ci,
        [c for c in shared if a[c] > b[c]],
        [c for c in shared if b[c] > a[c]],
        len(shared),
    )


def main(argv: list[str] | None = None) -> None:
    from analytics_agent_evals.evaluate import read_jsonl

    p = argparse.ArgumentParser(
        description="Accuracy with bootstrap intervals; paired differences."
    )
    p.add_argument("runs", nargs="+", type=Path)
    p.add_argument("--field", default="correct", help="correct (strict) or answer_correct")
    args = p.parse_args(argv)
    means = [case_means(read_jsonl(path), args.field) for path in args.runs]
    for path, m in zip(args.runs, means, strict=True):
        ci = wilson_ci(sum(m.values()), len(m))
        print(f"{path.name}: {ci.fmt(pct=False)} over {len(m)} cases")
    for path, m in zip(args.runs[1:], means[1:], strict=True):
        d = paired_bootstrap(means[0], m)
        verdict = "differs" if d.significant else "within noise"
        print(
            f"{path.name} - {args.runs[0].name}: {d.difference.fmt()} ({verdict}); "
            f"only first passed {len(d.only_a)}, only this passed {len(d.only_b)}"
        )


if __name__ == "__main__":
    main()
