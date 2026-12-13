"""Read-only SQL execution engine with statement timeouts and row limits."""

from __future__ import annotations

import logging
import sqlite3
import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.pool import ConnectionPoolEntry

from backend.app.core.sql_validator import SQLValidationResult

logger = logging.getLogger(__name__)

CellValue = None | bool | int | float | str


class DatabaseExecutionError(Exception):
    """Safe domain error raised when read-only SQL execution fails."""


class QueryTimeoutError(DatabaseExecutionError):
    """Raised when SQL execution exceeds the configured statement timeout."""


class UnvalidatedQueryError(DatabaseExecutionError):
    """Raised if unvalidated or unsafe SQL is passed to the executor."""


class QueryExecutionResult(BaseModel):
    """Structured read-only query execution output."""

    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, CellValue]] = Field(default_factory=list)
    row_count: int = 0
    execution_time_ms: float = 0.0


def _normalize_cell(value: object) -> CellValue:
    """Convert database cell values into clean JSON-serializable primitives."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return f"<{len(value)} bytes>"
    return str(value)


def _attach_sqlite_query_only(engine: Engine) -> None:
    """Attach a connect listener enforcing SQLite query_only pragma."""

    @event.listens_for(engine, "connect")
    def _set_query_only(
        dbapi_connection: DBAPIConnection,
        _connection_record: ConnectionPoolEntry,
    ) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA query_only = ON")
        cursor.close()


def create_readonly_engine(database_url: str, *, timeout_seconds: float = 10.0) -> Engine:
    """Create a SQLAlchemy Engine configured strictly for read-only access."""
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive.")

    try:
        url = make_url(database_url)
    except Exception as exc:
        raise DatabaseExecutionError("Invalid database connection configuration.") from exc

    backend = url.get_backend_name()
    if backend == "sqlite":
        db_name = url.database
        if not db_name or db_name == ":memory:":
            raise DatabaseExecutionError(
                "Read-only URI mode requires a file-backed SQLite database."
            )

        db_path = Path(db_name).resolve()
        if not db_path.exists():
            raise DatabaseExecutionError("Database file could not be found.")

        ro_uri = f"{db_path.as_uri()}?mode=ro"
        engine = create_engine(
            "sqlite://",
            creator=lambda: sqlite3.connect(
                ro_uri,
                uri=True,
                timeout=timeout_seconds,
                check_same_thread=False,
            ),
            future=True,
        )
        _attach_sqlite_query_only(engine)
        return engine

    if backend.startswith("postgresql"):
        timeout_ms = max(1, int(timeout_seconds * 1000))
        return create_engine(
            database_url,
            connect_args={"options": f"-c statement_timeout={timeout_ms}"},
            future=True,
        )

    return create_engine(database_url, future=True)


def _is_timeout_exception(exc: SQLAlchemyError) -> bool:
    """Detect database timeout/interruption errors across SQLite and PostgreSQL."""
    message = str(exc).lower()
    return (
        "interrupted" in message
        or "statement timeout" in message
        or "canceling statement" in message
    )


def execute_validated_sql(
    validation: SQLValidationResult,
    engine: Engine,
    *,
    timeout_seconds: float = 10.0,
    max_rows: int = 1000,
) -> QueryExecutionResult:
    """Execute a validated read-only SQL query with timeout and row-limit guards."""
    if not validation.is_safe or not validation.sanitized_sql:
        raise UnvalidatedQueryError("Refusing to execute unvalidated or unsafe SQL.")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive.")
    if max_rows < 1:
        raise ValueError("max_rows must be at least 1.")

    sql = validation.sanitized_sql
    start = time.perf_counter()
    dialect_name = engine.dialect.name

    try:
        with engine.connect() as conn:
            if dialect_name == "sqlite":
                conn.execute(text("PRAGMA query_only = ON"))
                raw_conn = getattr(conn.connection, "dbapi_connection", None)
                sqlite_conn = raw_conn if isinstance(raw_conn, sqlite3.Connection) else None
                if sqlite_conn is not None:
                    deadline = time.perf_counter() + timeout_seconds
                    sqlite_conn.set_progress_handler(
                        lambda: 1 if time.perf_counter() > deadline else 0,
                        1000,
                    )
                try:
                    result = conn.execute(text(sql))
                    columns = list(result.keys())
                    fetched = result.fetchmany(max_rows)
                finally:
                    if sqlite_conn is not None:
                        sqlite_conn.set_progress_handler(None, 0)
            elif dialect_name.startswith("postgresql"):
                timeout_ms = max(1, int(timeout_seconds * 1000))
                with conn.begin():
                    conn.execute(text("SET TRANSACTION READ ONLY"))
                    conn.execute(text(f"SET LOCAL statement_timeout = {timeout_ms}"))
                    result = conn.execute(text(sql))
                    columns = list(result.keys())
                    fetched = result.fetchmany(max_rows)
            else:
                result = conn.execute(text(sql))
                columns = list(result.keys())
                fetched = result.fetchmany(max_rows)
    except OperationalError as exc:
        if _is_timeout_exception(exc):
            logger.warning("SQL execution timed out after %.2fs", timeout_seconds)
            raise QueryTimeoutError(
                f"Query execution exceeded the {timeout_seconds:g}s timeout."
            ) from exc
        logger.exception("Database operational error during query execution")
        raise DatabaseExecutionError("Database query execution failed.") from exc
    except SQLAlchemyError as exc:
        if _is_timeout_exception(exc):
            logger.warning("SQL execution timed out after %.2fs", timeout_seconds)
            raise QueryTimeoutError(
                f"Query execution exceeded the {timeout_seconds:g}s timeout."
            ) from exc
        logger.exception("Database error during query execution")
        raise DatabaseExecutionError("Database query execution failed.") from exc

    rows: list[dict[str, CellValue]] = [
        {col: _normalize_cell(val) for col, val in zip(columns, row, strict=True)}
        for row in fetched
    ]
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return QueryExecutionResult(
        columns=columns,
        rows=rows,
        row_count=len(rows),
        execution_time_ms=elapsed_ms,
    )
