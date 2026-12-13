"""AST-based SQL safety validator using sqlglot."""

from __future__ import annotations

from collections.abc import Iterable

import sqlglot
from pydantic import BaseModel, Field
from sqlglot import exp
from sqlglot.errors import ParseError

from backend.app.core.schema_introspect import DatabaseSchema

# DESIGN NOTE: Why an AST allow-list is used instead of regex
# ----------------------------------------------------------
# Regex-based SQL filters are brittle and routinely bypassed using SQL comments
# (e.g., `/*!50000 DROP*/`, `--\nDELETE`), string literals, nested CTEs/subqueries,
# unicode/whitespace tricks, or dialect-specific quoting. Parsing into a full
# Abstract Syntax Tree (AST) via `sqlglot` lets us enforce structural invariants:
#   1. Exactly one statement parses cleanly under the target SQL dialect.
#   2. The root AST node is strictly a `SELECT` (including `WITH ... SELECT`).
#   3. Walking every descendant node guarantees no mutating/DDL/DCL operations
#      (`INSERT`, `UPDATE`, `DELETE`, `SELECT INTO`, etc.) hide in CTEs or subqueries.
#   4. Every table and function node is checked directly against allow/block sets.

DEFAULT_ROW_LIMIT = 1000

_DIALECT_MAP: dict[str, str] = {
    "sqlite": "sqlite",
    "postgresql": "postgres",
    "postgres": "postgres",
    "mysql": "mysql",
}

_BLOCKED_FUNCTION_NAMES: frozenset[str] = frozenset(
    {
        "pg_sleep",
        "pg_read_file",
        "lo_import",
        "load_file",
        "sleep",
        "benchmark",
        "dblink",
    }
)

_DISALLOWED_NODE_LABELS: tuple[tuple[str, str], ...] = (
    ("Insert", "INSERT"),
    ("Update", "UPDATE"),
    ("Delete", "DELETE"),
    ("Drop", "DROP"),
    ("Alter", "ALTER"),
    ("Create", "CREATE"),
    ("TruncateTable", "TRUNCATE"),
    ("Grant", "GRANT"),
    ("Merge", "MERGE"),
    ("Copy", "COPY"),
    ("Call", "CALL"),
    ("Set", "SET"),
    ("Into", "SELECT INTO"),
    ("Pragma", "PRAGMA"),
    ("Attach", "ATTACH"),
    ("Detach", "DETACH"),
    ("Transaction", "TRANSACTION"),
    ("Commit", "COMMIT"),
    ("Rollback", "ROLLBACK"),
    ("Analyze", "ANALYZE"),
)

_DISALLOWED_EXPR_TYPES: dict[type[exp.Expression], str] = {
    expr_cls: label
    for attr_name, label in _DISALLOWED_NODE_LABELS
    if (expr_cls := getattr(exp, attr_name, None)) is not None
}

_DISALLOWED_COMMAND_KEYWORDS: frozenset[str] = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "CREATE",
        "TRUNCATE",
        "GRANT",
        "MERGE",
        "COPY",
        "CALL",
        "SET",
        "PRAGMA",
        "EXEC",
        "EXECUTE",
    }
)


class SQLValidationResult(BaseModel):
    """Structured result of SQL AST validation and sanitization."""

    is_safe: bool
    reasons: list[str] = Field(default_factory=list)
    sanitized_sql: str | None = None


def _resolve_sqlglot_dialect(dialect: str) -> str:
    """Map SQLAlchemy dialect names to sqlglot dialect identifiers."""
    normalized = dialect.strip().lower()
    return _DIALECT_MAP.get(normalized, normalized or "sqlite")


def _extract_allowed_tables(schema: DatabaseSchema | Iterable[str]) -> tuple[set[str], str]:
    """Extract lowercase allowed table names and inferred dialect from schema or iterable."""
    if isinstance(schema, DatabaseSchema):
        return {tbl.name.lower() for tbl in schema.tables}, schema.dialect
    return {str(name).strip().lower() for name in schema if str(name).strip()}, "sqlite"


def _check_disallowed_nodes(stmt: exp.Expression, reasons: list[str]) -> None:
    """Walk the full AST to reject mutating statements, SELECT INTO, and unknown commands."""
    for node in stmt.walk():
        if isinstance(node, exp.Command):
            cmd_name = str(node.this or "").strip().upper()
            if cmd_name in _DISALLOWED_COMMAND_KEYWORDS:
                reasons.append(f"Disallowed SQL operation: {cmd_name}.")
            else:
                reasons.append("Disallowed SQL command.")
            continue

        for expr_cls, label in _DISALLOWED_EXPR_TYPES.items():
            if isinstance(node, expr_cls):
                reasons.append(f"Disallowed SQL operation: {label}.")
                break


def _check_blocked_functions(stmt: exp.Expression, reasons: list[str]) -> None:
    """Reject dangerous system, sleep, file-access, or remote-DB functions."""
    for node in stmt.walk():
        if not isinstance(node, exp.Func):
            continue
        candidates = {
            node.sql_name().lower(),
            str(getattr(node, "name", "") or "").lower(),
        }
        if isinstance(node, exp.Anonymous) and isinstance(node.this, str):
            candidates.add(node.this.lower())

        for fn_name in sorted(candidates & _BLOCKED_FUNCTION_NAMES):
            reasons.append(f"Blocked SQL function: {fn_name}.")


def _check_allowed_tables(
    stmt: exp.Expression,
    allowed_tables: set[str],
    reasons: list[str],
) -> None:
    """Ensure every referenced table belongs to the introspected schema or a local CTE."""
    cte_names = {
        cte.alias_or_name.lower()
        for cte in stmt.find_all(exp.CTE)
        if cte.alias_or_name
    }

    for tbl in stmt.find_all(exp.Table):
        if tbl.catalog or tbl.db:
            qualified = ".".join(p for p in (tbl.catalog, tbl.db, tbl.name) if p)
            reasons.append(f"Qualified external table reference is not allowed: {qualified}.")
            continue

        table_name = tbl.name.lower()
        if not table_name:
            reasons.append("Empty or invalid table reference.")
            continue

        if table_name not in cte_names and table_name not in allowed_tables:
            reasons.append(f"Table '{tbl.name}' is not in the allowed database schema.")


def _dedupe_reasons(reasons: list[str]) -> list[str]:
    """Preserve order while removing duplicate rejection messages."""
    return list(dict.fromkeys(reasons))


def validate_sql(
    sql: str,
    schema: DatabaseSchema | Iterable[str],
    *,
    dialect: str | None = None,
    default_limit: int = DEFAULT_ROW_LIMIT,
) -> SQLValidationResult:
    """Validate and sanitize a generated SQL query using an AST allow-list."""
    allowed_tables, inferred_dialect = _extract_allowed_tables(schema)
    target_dialect = _resolve_sqlglot_dialect(dialect or inferred_dialect)

    if not sql or not sql.strip():
        return SQLValidationResult(
            is_safe=False,
            reasons=["SQL query cannot be empty."],
            sanitized_sql=None,
        )

    try:
        parsed = sqlglot.parse(sql, read=target_dialect)
    except ParseError:
        return SQLValidationResult(
            is_safe=False,
            reasons=["SQL syntax could not be parsed."],
            sanitized_sql=None,
        )

    statements = [stmt for stmt in parsed if stmt is not None]
    if len(statements) != 1:
        return SQLValidationResult(
            is_safe=False,
            reasons=["Exactly one SQL statement is required."],
            sanitized_sql=None,
        )

    stmt = statements[0]
    reasons: list[str] = []

    if not isinstance(stmt, exp.Select):
        reasons.append("Only SELECT or WITH ... SELECT statements are allowed.")

    _check_disallowed_nodes(stmt, reasons)
    _check_blocked_functions(stmt, reasons)
    _check_allowed_tables(stmt, allowed_tables, reasons)

    unique_reasons = _dedupe_reasons(reasons)
    if unique_reasons:
        return SQLValidationResult(
            is_safe=False,
            reasons=unique_reasons,
            sanitized_sql=None,
        )

    assert isinstance(stmt, exp.Select)
    if stmt.args.get("limit") is None and default_limit > 0:
        stmt = stmt.limit(default_limit)

    sanitized_sql = stmt.sql(dialect=target_dialect)
    return SQLValidationResult(
        is_safe=True,
        reasons=[],
        sanitized_sql=sanitized_sql,
    )
