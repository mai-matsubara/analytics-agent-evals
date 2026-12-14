"""Evaluation case schema and loader.

A case file is JSONL, one case per line. ``gold_sql`` is a path relative to the
directory of the case file, so a case set can live anywhere (for example a
held-out set kept outside this repository) together with its own gold SQL:

    holdout/holdout.jsonl        {"id": "h001", ..., "gold_sql": "gold_sql/h001.sql"}
    holdout/gold_sql/h001.sql

The dev set uses ``../gold_sql/q001.sql`` from ``evals/cases/dev.jsonl``.
"""

from __future__ import annotations

import datetime as dt
import json
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, PrivateAttr, model_validator

REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_DIR = REPO_ROOT / "evals" / "cases"


class ExpectedBehavior(StrEnum):
    ANSWER = "answer"  # return the number(s); scored against gold SQL results
    DECLINE_IMMATURE = "decline_immature"  # data exists but is not final yet
    DECLINE_OUT_OF_RANGE = "decline_out_of_range"  # asks about dates with no data
    CLARIFY = "clarify"  # genuinely ambiguous; ask instead of guessing


class CompareSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ordered: bool = False
    key_columns: list[str] = []
    float_rel_tol: float = 1e-6
    # Answer-level score (ADR-0009): relative tolerance for numbers in the answer text.
    answer_rel_tol: float | None = None


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    question: str
    as_of: dt.date
    domain: str
    time_window: tuple[dt.date, dt.date]
    expected_behavior: ExpectedBehavior
    gold_sql: str | None = None
    compare: CompareSpec | None = None
    tags: list[str] = []

    _base_dir: Path = PrivateAttr(default=CASES_DIR)

    @model_validator(mode="after")
    def _gold_iff_answer(self) -> Case:
        is_answer = self.expected_behavior is ExpectedBehavior.ANSWER
        if is_answer and (self.gold_sql is None or self.compare is None):
            raise ValueError(f"{self.id}: answer cases need gold_sql and compare")
        if not is_answer and self.gold_sql is not None:
            raise ValueError(f"{self.id}: only answer cases carry gold_sql")
        if self.time_window[0] > self.time_window[1]:
            raise ValueError(f"{self.id}: time_window start after end")
        if self.time_window[1] > self.as_of and self.expected_behavior is ExpectedBehavior.ANSWER:
            raise ValueError(f"{self.id}: answer case window extends past as_of")
        return self

    def gold_sql_text(self) -> str:
        if self.gold_sql is None:
            raise ValueError(f"{self.id} has no gold SQL")
        return self.gold_sql_path().read_text()

    def gold_sql_path(self) -> Path:
        if self.gold_sql is None:
            raise ValueError(f"{self.id} has no gold SQL")
        return (self._base_dir / self.gold_sql).resolve()


def load_cases(path: Path = CASES_DIR / "dev.jsonl") -> list[Case]:
    path = Path(path).expanduser()
    cases = []
    with open(path) as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                case = Case.model_validate(json.loads(line))
                case._base_dir = path.parent.resolve()
                cases.append(case)
            except Exception as e:  # surface the line number with the validation error
                raise ValueError(f"{path}:{line_no}: {e}") from e
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{path}: duplicate case ids")
    return cases
