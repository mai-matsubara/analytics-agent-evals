"""Load and validate the versioned semantic context (``context/*.yaml``)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import duckdb
import yaml
from pydantic import BaseModel, ConfigDict

from analytics_agent_evals.cases import REPO_ROOT

CONTEXT_DIR = REPO_ROOT / "context"


class Column(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str
    description: str


class Table(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grain: str
    primary_key: list[str]
    columns: dict[str, Column]


class Domain(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str
    tables: list[str]


class Join(BaseModel):
    model_config = ConfigDict(extra="forbid")
    left: str
    right: str
    cardinality: str


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    as_of: dt.date
    timezone: str
    domains: dict[str, Domain]
    tables: dict[str, Table]
    joins: list[Join]


class Filter(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str
    sql: str
    columns: list[str]


class Metric(BaseModel):
    model_config = ConfigDict(extra="forbid")
    domain: str
    description: str
    formula: str
    date_column: str
    filters: list[str]
    unit: str
    columns: list[str]
    maturity_days: int | None = None
    caveats: list[str] = []


class Metrics(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    common_filters: dict[str, Filter]
    relative_time: dict[str, str]
    metrics: dict[str, Metric]


def load_schema(path: Path = CONTEXT_DIR / "schema.yaml") -> Schema:
    return Schema.model_validate(yaml.safe_load(path.read_text()))


def load_metrics(path: Path = CONTEXT_DIR / "metrics.yaml") -> Metrics:
    return Metrics.model_validate(yaml.safe_load(path.read_text()))


def warehouse_columns(con: duckdb.DuckDBPyConnection) -> dict[str, dict[str, str]]:
    rows = con.execute(
        "SELECT table_name, column_name, data_type FROM information_schema.columns"
    ).fetchall()
    out: dict[str, dict[str, str]] = {}
    for table, column, dtype in rows:
        out.setdefault(table, {})[column] = dtype
    return out


def validate(schema: Schema, metrics: Metrics, con: duckdb.DuckDBPyConnection) -> list[str]:
    """Return human-readable problems; an empty list means context and data agree."""
    problems: list[str] = []
    actual = warehouse_columns(con)

    def check_ref(ref: str, where: str) -> None:
        table, _, column = ref.partition(".")
        if column not in actual.get(table, {}):
            problems.append(f"{where}: {ref} does not exist in the warehouse")

    if set(schema.tables) != set(actual):
        problems.append(
            f"schema tables {sorted(schema.tables)} != warehouse tables {sorted(actual)}"
        )
    for tname, table in schema.tables.items():
        documented = set(table.columns)
        real = set(actual.get(tname, {}))
        if documented != real:
            problems.append(
                f"{tname}: undocumented {sorted(real - documented)}, "
                f"missing {sorted(documented - real)}"
            )
        for cname, col in table.columns.items():
            real_type = actual.get(tname, {}).get(cname)
            if real_type is not None and real_type != col.type:
                problems.append(f"{tname}.{cname}: documented {col.type}, actual {real_type}")
        for pk in table.primary_key:
            check_ref(f"{tname}.{pk}", f"{tname} primary_key")
    for dname, domain in schema.domains.items():
        for t in domain.tables:
            if t not in schema.tables:
                problems.append(f"domain {dname}: unknown table {t}")
    for j in schema.joins:
        check_ref(j.left, "join")
        check_ref(j.right, "join")

    for fname, flt in metrics.common_filters.items():
        for ref in flt.columns:
            check_ref(ref, f"filter {fname}")
    for mname, metric in metrics.metrics.items():
        if metric.domain not in schema.domains:
            problems.append(f"metric {mname}: unknown domain {metric.domain}")
        check_ref(metric.date_column, f"metric {mname} date_column")
        for ref in metric.columns:
            check_ref(ref, f"metric {mname}")
        for f in metric.filters:
            if f not in metrics.common_filters:
                problems.append(f"metric {mname}: unknown filter {f}")
    return problems
