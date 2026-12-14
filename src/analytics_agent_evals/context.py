"""Load and validate the versioned semantic context (``context/*.yaml``)."""

from __future__ import annotations

import datetime as dt
import hashlib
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


# --- rendering for prompts ------------------------------------------------------
# Rendering is deterministic (stable ordering, no timestamps) so the rendered text
# can sit in a cached prompt prefix.


def context_version() -> str:
    """Content hash of every file under context/ (changes iff the context changes)."""
    h = hashlib.sha256()
    for path in sorted(CONTEXT_DIR.glob("*.yaml")):
        h.update(path.name.encode())
        h.update(path.read_bytes())
    return h.hexdigest()[:12]


def render_schema_only(schema: Schema) -> str:
    """Baseline: table and column names with types. No descriptions, no metrics."""
    lines = ["# Tables"]
    for tname in sorted(schema.tables):
        cols = ", ".join(f"{c} {col.type}" for c, col in schema.tables[tname].columns.items())
        lines.append(f"- {tname}({cols})")
    return "\n".join(lines)


def render_domains(schema: Schema) -> str:
    lines = ["# Domains"]
    for dname in sorted(schema.domains):
        d = schema.domains[dname]
        lines.append(f"- {dname}: {d.description} Tables: {', '.join(d.tables)}.")
    return "\n".join(lines)


def render_full(schema: Schema, metrics: Metrics, domain: str | None = None) -> str:
    """Full context, optionally narrowed to one domain's tables and metrics."""
    if domain and domain in schema.domains:
        tables = set(schema.domains[domain].tables)
        metric_names = sorted(m for m, v in metrics.metrics.items() if v.domain == domain)
    else:
        tables = set(schema.tables)
        metric_names = sorted(metrics.metrics)

    out = [render_domains(schema), "", "# Tables (grain, columns)"]
    for tname in sorted(tables):
        t = schema.tables[tname]
        out.append(f"## {tname} -- {t.grain}; primary key ({', '.join(t.primary_key)})")
        for cname, col in t.columns.items():
            out.append(f"- {cname} {col.type}: {col.description}")
    out += ["", "# Joins"]
    for j in schema.joins:
        lt, rt = j.left.split(".")[0], j.right.split(".")[0]
        if lt in tables and rt in tables:
            out.append(f"- {j.left} = {j.right} ({j.cardinality})")
    out += ["", "# Filters that every metric applies unless stated otherwise"]
    for fname in sorted(metrics.common_filters):
        f = metrics.common_filters[fname]
        out.append(f"- {fname}: {f.description} SQL: {f.sql}")
    out += ["", "# Relative time (always resolve against as_of, never the wall clock)"]
    for k in sorted(metrics.relative_time):
        out.append(f"- {k}: {metrics.relative_time[k]}")
    out += ["", "# Metrics"]
    for mname in metric_names:
        m = metrics.metrics[mname]
        out.append(f"## {mname} ({m.unit}) -- {m.description.strip()}")
        out.append(f"- formula: {m.formula}")
        out.append(f"- date column: {m.date_column}")
        out.append(f"- filters: {', '.join(m.filters) or 'none'}")
        if m.maturity_days:
            out.append(
                f"- maturity: a cohort is final only if its last date <= as_of - "
                f"{m.maturity_days} days; decline (no provisional value) if it is not final"
            )
        for c in m.caveats:
            out.append(f"- caveat: {c}")
    return "\n".join(out)
