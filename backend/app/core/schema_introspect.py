"""SQLAlchemy-based schema introspection with compact LLM DDL formatting and caching."""

from __future__ import annotations

import logging
from datetime import date, datetime
from decimal import Decimal
from threading import RLock

from pydantic import BaseModel, Field
from sqlalchemy import Engine, column, inspect, select, table
from sqlalchemy.engine import Inspector
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

MAX_SAMPLE_CELL_CHARS = 60
SampleValue = None | bool | int | float | str


class SchemaIntrospectionError(Exception):
    """Safe domain error raised when schema introspection fails."""


class ColumnSchema(BaseModel):
    """Metadata describing a single table column."""

    name: str
    type: str
    nullable: bool
    primary_key: bool = False


class ForeignKeySchema(BaseModel):
    """Metadata describing a foreign key constraint."""

    constrained_columns: list[str]
    referred_table: str
    referred_columns: list[str]


class TableSchema(BaseModel):
    """Structured metadata and sample rows for a database table."""

    name: str
    columns: list[ColumnSchema]
    primary_key: list[str]
    foreign_keys: list[ForeignKeySchema]
    sample_rows: list[dict[str, SampleValue]] = Field(default_factory=list)


class DatabaseSchema(BaseModel):
    """Complete introspected database schema with structured models and compact DDL."""

    dialect: str
    tables: list[TableSchema]
    ddl: str


_CacheKey = tuple[str, int | None, int]
_schema_cache: dict[_CacheKey, DatabaseSchema] = {}
_cache_lock = RLock()


def _make_cache_key(engine: Engine, sample_rows: int) -> _CacheKey:
    """Build a collision-free cache key, distinguishing distinct in-memory engines."""
    url_str = engine.url.render_as_string(hide_password=True)
    is_in_memory = engine.dialect.name == "sqlite" and (
        engine.url.database in (None, "", ":memory:")
    )
    engine_token = id(engine) if is_in_memory else None
    return (url_str, engine_token, sample_rows)


def _normalize_sample_value(value: object) -> SampleValue:
    """Convert database values into clean JSON-serializable primitives."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return f"<{len(value)} bytes>"
    return str(value)


def _format_cell(value: SampleValue) -> str:
    """Format a sample row cell compactly for LLM prompt readability."""
    if value is None:
        return "NULL"
    text = str(value).replace("\n", " ").replace("\r", " ")
    if len(text) > MAX_SAMPLE_CELL_CHARS:
        return f"{text[: MAX_SAMPLE_CELL_CHARS - 3]}..."
    return text


def _extract_columns(
    inspector: Inspector,
    table_name: str,
    pk_set: set[str],
) -> list[ColumnSchema]:
    """Extract ordered column metadata for a table."""
    raw_columns = inspector.get_columns(table_name)
    return [
        ColumnSchema(
            name=str(col["name"]),
            type=str(col["type"]),
            nullable=bool(col.get("nullable", True)),
            primary_key=str(col["name"]) in pk_set,
        )
        for col in raw_columns
    ]


def _extract_foreign_keys(inspector: Inspector, table_name: str) -> list[ForeignKeySchema]:
    """Extract foreign key relationships for a table."""
    raw_fks = inspector.get_foreign_keys(table_name)
    return [
        ForeignKeySchema(
            constrained_columns=[str(c) for c in (fk.get("constrained_columns") or [])],
            referred_table=str(fk["referred_table"]),
            referred_columns=[str(c) for c in (fk.get("referred_columns") or [])],
        )
        for fk in raw_fks
        if fk.get("referred_table")
    ]


def _fetch_sample_rows(
    engine: Engine,
    table_name: str,
    column_names: list[str],
    sample_rows: int,
) -> list[dict[str, SampleValue]]:
    """Fetch up to `sample_rows` rows from a table using dialect-safe SQLAlchemy queries."""
    if sample_rows <= 0 or not column_names:
        return []

    table_clause = table(table_name, *(column(name) for name in column_names))
    stmt = select(table_clause).limit(sample_rows)
    with engine.connect() as conn:
        result = conn.execute(stmt)
        return [
            {key: _normalize_sample_value(val) for key, val in row._mapping.items()}
            for row in result
        ]


def _format_table_ddl(tbl: TableSchema) -> str:
    """Render a compact CREATE TABLE block plus sample rows for LLM prompts."""
    lines: list[str] = [f"CREATE TABLE {tbl.name} ("]
    body_lines: list[str] = []
    single_pk = len(tbl.primary_key) == 1

    for col in tbl.columns:
        parts = [f"  {col.name} {col.type}"]
        if not col.nullable:
            parts.append("NOT NULL")
        if single_pk and col.primary_key:
            parts.append("PRIMARY KEY")
        body_lines.append(" ".join(parts))

    if len(tbl.primary_key) > 1:
        pk_cols = ", ".join(tbl.primary_key)
        body_lines.append(f"  PRIMARY KEY ({pk_cols})")

    for fk in tbl.foreign_keys:
        src_cols = ", ".join(fk.constrained_columns)
        ref_cols = ", ".join(fk.referred_columns)
        body_lines.append(f"  FOREIGN KEY ({src_cols}) REFERENCES {fk.referred_table} ({ref_cols})")

    lines.append(",\n".join(body_lines))
    lines.append(");")

    if tbl.sample_rows:
        headers = [col.name for col in tbl.columns]
        lines.append(f"-- Sample rows ({len(tbl.sample_rows)}):")
        lines.append(f"-- {' | '.join(headers)}")
        for row in tbl.sample_rows:
            values = [_format_cell(row.get(h)) for h in headers]
            lines.append(f"-- {' | '.join(values)}")
    else:
        lines.append("-- Sample rows: (none)")

    return "\n".join(lines)


def format_schema_ddl(tables: list[TableSchema]) -> str:
    """Format all tables into a compact DDL-style prompt string."""
    return "\n\n".join(_format_table_ddl(tbl) for tbl in tables)


def introspect_schema(engine: Engine, *, sample_rows: int = 3) -> DatabaseSchema:
    """Introspect tables, columns, keys, and sample rows without reading the cache."""
    if sample_rows < 0:
        raise ValueError("sample_rows must be non-negative.")

    try:
        inspector = inspect(engine)
        table_names = sorted(
            name for name in inspector.get_table_names() if not name.startswith("sqlite_")
        )
        tables: list[TableSchema] = []

        for table_name in table_names:
            pk_constraint = inspector.get_pk_constraint(table_name)
            pk_cols = [str(c) for c in (pk_constraint.get("constrained_columns") or [])]
            columns = _extract_columns(inspector, table_name, set(pk_cols))
            foreign_keys = _extract_foreign_keys(inspector, table_name)
            samples = _fetch_sample_rows(
                engine,
                table_name,
                [col.name for col in columns],
                sample_rows,
            )
            tables.append(
                TableSchema(
                    name=table_name,
                    columns=columns,
                    primary_key=pk_cols,
                    foreign_keys=foreign_keys,
                    sample_rows=samples,
                )
            )

        return DatabaseSchema(
            dialect=engine.dialect.name,
            tables=tables,
            ddl=format_schema_ddl(tables),
        )
    except SQLAlchemyError as exc:
        logger.exception("Database schema introspection failed")
        raise SchemaIntrospectionError("Unable to inspect database schema.") from exc


def get_schema(engine: Engine, *, sample_rows: int = 3) -> DatabaseSchema:
    """Return the cached DatabaseSchema, introspecting on first access."""
    key = _make_cache_key(engine, sample_rows)
    with _cache_lock:
        cached = _schema_cache.get(key)
        if cached is not None:
            return cached

    schema = introspect_schema(engine, sample_rows=sample_rows)
    with _cache_lock:
        _schema_cache[key] = schema
    return schema


def refresh_schema(engine: Engine, *, sample_rows: int = 3) -> DatabaseSchema:
    """Re-introspect the database and update the in-memory schema cache."""
    schema = introspect_schema(engine, sample_rows=sample_rows)
    key = _make_cache_key(engine, sample_rows)
    with _cache_lock:
        _schema_cache[key] = schema
    return schema


def clear_schema_cache() -> None:
    """Clear all cached database schemas from memory."""
    with _cache_lock:
        _schema_cache.clear()
