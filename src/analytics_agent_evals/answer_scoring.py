"""Answer-level scoring: did the user get the right answer in the reply text?

The strict score (``scoring.py``) compares the agent's *result table* with the
gold result. That is the right check for "is the evidence exactly right", but it
fails answers that are correct for the user and only differ in how the evidence
was shaped: an extra column, a wider query the answer was read from, a missing
column the question never asked for. This module scores the *final answer text*
instead, deterministically and without a model (ADR-0009):

- Behaviour is judged exactly as in the strict score. Answering a question that
  should have been declined or clarified is wrong here too.
- For answer cases, every required gold value must appear in the answer text:
  numbers within a relative tolerance (default 0.25%, per case via
  ``compare.answer_rel_tol``) or as the gold value correctly rounded to the
  precision the answer states (at least two significant digits, so "6.2%" matches
  0.0615 but "9.0%" does not match 0.088 and "$1M" does not match 1.21M; plain
  integers get no rounding allowance); labels as normalized substrings. Dates and
  codes such as ``2026-10-31`` or ``email-2026-09`` are not read as numbers. Percent and
  fraction forms are both accepted (``6.97%`` matches 0.0697); ``K`` / ``M``
  suffixes and thousands separators are understood.
- Gold date cells are not required (answers name periods in many forms), and the
  answer may contain extra values (a ranked list that includes the top item).
- If the answer cannot be checked this way (no answer text, no checkable gold
  values, or too many to require), the result is ``None``: undetermined.

Known limits: values are matched independently, so a label paired with the wrong
number still passes; a small integer can match an unrelated number in the text;
an answer that states the gold number as an alternative ("8,506, or 8,150 without
cancellations") passes; a rounded figure can match gold even when the query
behind it was slightly off.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from analytics_agent_evals.cases import Case, ExpectedBehavior
from analytics_agent_evals.results import ResultSet

DEFAULT_REL_TOL = 0.0025
MAX_REQUIRED_VALUES = 24

_NUM = re.compile(
    r"(?<![\w.])(?P<sign>[-+−])?\$?(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?P<suffix>\s*(?:%|percent(?:age points?)?|pp\b|[kK]\b|[mM]\b|million\b|thousand\b)?)"
)
_DATE_LIKE = re.compile(r"^\d{4}-\d{2}(-\d{2})?([ T].*)?$")
# Dates and codes (2026-10-31, email-2026-09, WH-NA1) are not numbers in the answer.
_NOT_NUMBERS = re.compile(r"\b\d{4}-\d{2}(?:-\d{2})?\b|\b[A-Za-z]+(?:[-_][A-Za-z0-9]+)+\b")
_SEP = re.compile(r"[\s_\-/]+")


@dataclass(frozen=True)
class Number:
    value: float
    half_unit: float  # half of the last stated digit, in the same unit as value
    sig_digits: int


@dataclass
class AnswerScore:
    correct: bool | None  # None: undetermined
    reason: str = ""
    missing: list[str] = field(default_factory=list)


def extract(text: str) -> list[Number]:
    """All numbers in ``text`` in every form they may stand for, with their precision."""
    out: list[Number] = []
    for m in _NUM.finditer(_NOT_NUMBERS.sub(" ", text)):
        raw = m.group("num").replace(",", "")
        value = float(raw)
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        half = 0.5 * 10**-decimals
        sig = len(raw.replace(".", "").lstrip("0"))
        if m.group("sign") in ("-", "−"):
            value = -value
        suffix = m.group("suffix").strip().lower()
        if not decimals and not suffix:
            sig = 0  # a plain integer is exact: no rounding allowance
        if suffix in ("k", "thousand"):
            out.append(Number(value * 1_000, half * 1_000, sig))
        elif suffix in ("m", "million"):
            out.append(Number(value * 1_000_000, half * 1_000_000, sig))
        elif suffix.startswith(("%", "percent", "pp")):
            out += [Number(value, half, sig), Number(value / 100, half / 100, sig)]
        else:
            out.append(Number(value, half, sig))
    return out


def extract_numbers(text: str) -> list[float]:
    return [n.value for n in extract(text)]


def _norm(s: str) -> str:
    return _SEP.sub(" ", s.lower()).strip()


def _num_match(gold: float, candidates: list[Number], rel_tol: float) -> bool:
    for n in candidates:
        diff = abs(n.value - gold)
        if gold == 0 and abs(n.value) <= 1e-9:
            return True
        if gold != 0 and diff <= rel_tol * abs(gold):
            return True
        # Correctly rounded to the stated precision (with float slack).
        if n.sig_digits >= 2 and diff <= n.half_unit * (1 + 1e-9):
            return True
    return False


def _checkable(v: Any) -> bool:
    if v is None or isinstance(v, bool):
        return False
    if isinstance(v, str) and _DATE_LIKE.match(v):
        return False
    return not (isinstance(v, float) and not math.isfinite(v))


def _is_identifier(column: str) -> bool:
    c = column.lower()
    return c.endswith(("_id", "sku", "code")) or c in ("id", "sku")


def required_values(expected: ResultSet) -> list[tuple[list[Any], list[Any]]] | None:
    """Per gold row: (identifier cells, other cells), or None if there are too many.

    Identifier columns (``*_id``, ``sku``, ``*code``) are alternatives: a row is
    identified if any one of them appears. Every other checkable cell is required.
    """
    rows: list[tuple[list[Any], list[Any]]] = []
    count = 0
    for row in expected.rows:
        ids, values = [], []
        for col, v in zip(expected.columns, row, strict=True):
            if _checkable(v):
                (ids if _is_identifier(col) else values).append(v)
        count += len(values) + (1 if ids else 0)
        if ids or values:
            rows.append((ids, values))
    if count > MAX_REQUIRED_VALUES:
        return None
    return rows


def _found(v: Any, numbers: list[Number], norm_text: str, rel_tol: float) -> bool:
    if isinstance(v, int | float):
        return _num_match(float(v), numbers, rel_tol)
    return _norm(str(v)) in norm_text


def _show(v: Any) -> str:
    return f"{v:g}" if isinstance(v, float) else str(v)


def score_answer(case: Case, result: dict[str, Any], expected: ResultSet | None) -> AnswerScore:
    """``result`` is an ``AgentResult.to_dict()`` (or an eval row with ``decision`` and ``answer``)."""
    decision = result.get("decision")
    want = case.expected_behavior.value
    if decision == "error":
        return AnswerScore(False, "no answer (error)")
    if decision != want:
        return AnswerScore(False, f"behaviour: got {decision}, expected {want}")
    if case.expected_behavior is not ExpectedBehavior.ANSWER:
        return AnswerScore(True)

    text = result.get("answer") or ""
    if not text.strip():
        return AnswerScore(None, "no answer text")
    if expected is None:
        return AnswerScore(None, "no expected result")
    required = required_values(expected)
    if required is None:
        return AnswerScore(None, f"more than {MAX_REQUIRED_VALUES} gold values")
    if not required:
        return AnswerScore(None, "no checkable gold values")

    rel_tol = (case.compare.answer_rel_tol if case.compare else None) or DEFAULT_REL_TOL
    numbers = extract(text)
    norm_text = _norm(text)
    missing: list[str] = []
    for ids, values in required:
        if ids and not any(_found(v, numbers, norm_text, rel_tol) for v in ids):
            missing.append(" or ".join(_show(v) for v in ids))
        missing += [_show(v) for v in values if not _found(v, numbers, norm_text, rel_tol)]
    if missing:
        return AnswerScore(False, f"not in answer: {', '.join(missing[:5])}", missing)
    return AnswerScore(True)
