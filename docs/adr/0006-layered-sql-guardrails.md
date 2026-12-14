# ADR-0006: Layered SQL guardrails

- **Status**: Accepted
- **Date**: 2026-12-13

## Context

The agent writes SQL that we execute. A parser-based allow-list is easy to get subtly wrong (new syntax, table functions, dialect quirks), so it cannot be the only thing standing between model output and the data. At the same time, a rejected query should come back to the model with a clear reason so it can fix it.

## Decision

Three layers, each enforced independently:

1. **Connection** (`warehouse.py`): tables are loaded into an in-memory DuckDB, then `enable_external_access = false` and `lock_configuration = true`. No file, network or extension access, and the setting cannot be turned back on from SQL.
2. **Static policy** (`guard.check_sql`, sqlglot AST): exactly one statement; it must be a query; no DDL, DML, PRAGMA, SET, COPY, ATTACH or other commands anywhere in the tree; only allow-listed tables (CTE names permitted), no qualified names; no file-reading or environment functions.
3. **Bounded execution** (`guard.execute_guarded`): a timer calls `interrupt()` after the timeout; at most `max_rows` rows are fetched and truncation is flagged.

Guard and execution errors are returned to the model as feedback for a bounded number of retries, and recorded on the `guard_sql` / `execute_sql` spans. The same guard backs the MCP `run_sql` tool, so an MCP client's own model gets identical rules.

## Alternatives considered

| Option | Why not |
|---|---|
| Parser checks only | One missed syntax path is a full bypass. |
| Read-only database file | DuckDB read-only mode still allows reading other files via table functions unless external access is disabled. |
| Wrapping SQL in `SELECT * FROM (...) LIMIT n` | Changes semantics of ORDER BY in some engines; `fetchmany` caps rows without rewriting the query. |

## Consequences

- A test (`test_external_access_blocked_even_if_guard_bypassed`) checks layer 1 directly, so the policy layer can evolve without weakening the boundary.
- Legitimate but unusual SQL (e.g. DuckDB table functions) is rejected; the agent gets the reason and retries.
- Revisit if the warehouse moves to a server database: layer 1 becomes a read-only role with a statement timeout.
