"""Comprehensive tests for AST-based SQL validation using sqlglot."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine

from backend.app.core.schema_introspect import DatabaseSchema, introspect_schema
from backend.app.core.sql_validator import SQLValidationResult, validate_sql
from data.seed import seed_database


@pytest.fixture(scope="module")
def demo_schema(tmp_path_factory: pytest.TempPathFactory) -> DatabaseSchema:
    """Create a small seeded SQLite schema for validator tests."""
    db_file: Path = tmp_path_factory.mktemp("validator") / "demo.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    seed_database(db_url, num_orders=10, num_customers=10)
    engine = create_engine(db_url, future=True)
    try:
        return introspect_schema(engine, sample_rows=3)
    finally:
        engine.dispose()


def test_valid_select_injects_limit_1000(demo_schema: DatabaseSchema) -> None:
    """Verify valid SELECT passes and receives LIMIT 1000 when missing."""
    result = validate_sql(
        "SELECT id, total_amount FROM orders WHERE status = 'completed'",
        demo_schema,
    )

    assert isinstance(result, SQLValidationResult)
    assert result.is_safe is True
    assert result.reasons == []
    assert result.sanitized_sql is not None
    assert "LIMIT 1000" in result.sanitized_sql


def test_valid_select_preserves_existing_limit(demo_schema: DatabaseSchema) -> None:
    """Verify existing LIMIT clause is preserved rather than overwritten."""
    result = validate_sql(
        "SELECT id, name FROM customers ORDER BY id LIMIT 25;",
        demo_schema,
    )

    assert result.is_safe is True
    assert result.sanitized_sql is not None
    assert "LIMIT 25" in result.sanitized_sql
    assert "LIMIT 1000" not in result.sanitized_sql


def test_valid_with_cte_and_subquery_passes(demo_schema: DatabaseSchema) -> None:
    """Verify WITH...SELECT CTEs and subqueries over schema tables are allowed."""
    sql = """
    WITH completed_orders AS (
        SELECT customer_id, SUM(total_amount) AS spend
        FROM orders
        WHERE status = 'completed'
        GROUP BY customer_id
    )
    SELECT c.name, co.spend
    FROM customers c
    JOIN completed_orders co ON c.id = co.customer_id
    WHERE co.spend > (SELECT AVG(spend) FROM completed_orders)
    """
    result = validate_sql(sql, demo_schema)

    assert result.is_safe is True
    assert result.reasons == []
    assert result.sanitized_sql is not None
    assert "LIMIT 1000" in result.sanitized_sql


@pytest.mark.parametrize(
    "bad_sql",
    [
        "",
        "   ",
        "SELECT FROM WHERE ???",
        "SELECT * FROM orders WHERE (1 = 1",
    ],
)
def test_rejects_empty_and_unparseable_sql(
    demo_schema: DatabaseSchema,
    bad_sql: str,
) -> None:
    """Verify empty strings and parse failures are rejected cleanly."""
    result = validate_sql(bad_sql, demo_schema)

    assert result.is_safe is False
    assert result.sanitized_sql is None
    assert len(result.reasons) >= 1


def test_rejects_multiple_statements(demo_schema: DatabaseSchema) -> None:
    """Verify stacked queries / multiple statements are rejected."""
    result = validate_sql("SELECT * FROM orders; DROP TABLE orders;", demo_schema)

    assert result.is_safe is False
    assert result.sanitized_sql is None
    assert any("one SQL statement" in reason for reason in result.reasons)


@pytest.mark.parametrize(
    "disallowed_sql",
    [
        "INSERT INTO categories (name, description) VALUES ('X', 'Y')",
        "UPDATE orders SET status = 'cancelled' WHERE id = 1",
        "DELETE FROM orders WHERE id = 1",
        "DROP TABLE orders",
        "ALTER TABLE orders ADD COLUMN hack TEXT",
        "CREATE TABLE evil (id INTEGER)",
        "TRUNCATE TABLE orders",
        "GRANT SELECT ON orders TO public",
        (
            "MERGE INTO orders USING customers "
            "ON orders.customer_id = customers.id WHEN MATCHED THEN DELETE"
        ),
        "COPY orders TO '/tmp/orders.csv'",
        "CALL some_proc()",
        "SET search_path TO public",
        "SELECT * INTO new_orders FROM orders",
    ],
)
def test_rejects_disallowed_statements(
    demo_schema: DatabaseSchema,
    disallowed_sql: str,
) -> None:
    """Verify all mutating/DDL/DCL/command statements are rejected."""
    result = validate_sql(disallowed_sql, demo_schema, dialect="postgresql")

    assert result.is_safe is False
    assert result.sanitized_sql is None
    assert len(result.reasons) >= 1


@pytest.mark.parametrize(
    "nested_mutating_sql",
    [
        "WITH mutated AS (DELETE FROM orders RETURNING *) SELECT * FROM mutated",
        (
            "WITH ins AS (INSERT INTO categories (name, description) "
            "VALUES ('A', 'B') RETURNING *) SELECT * FROM ins"
        ),
        "WITH upd AS (UPDATE customers SET segment = 'vip' RETURNING *) SELECT * FROM upd",
    ],
)
def test_rejects_mutating_operations_hidden_inside_ctes(
    demo_schema: DatabaseSchema,
    nested_mutating_sql: str,
) -> None:
    """Verify walking the full AST catches DML nested inside CTEs."""
    result = validate_sql(nested_mutating_sql, demo_schema, dialect="postgresql")

    assert result.is_safe is False
    assert result.sanitized_sql is None
    assert any("Disallowed SQL operation" in reason for reason in result.reasons)


@pytest.mark.parametrize(
    "fn_call",
    [
        "SELECT pg_sleep(5) FROM orders",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT lo_import('/etc/passwd')",
        "SELECT load_file('/etc/passwd')",
        "SELECT sleep(5)",
        "SELECT benchmark(1000000, 1+1)",
        "SELECT * FROM orders WHERE id IN (SELECT dblink('host=evil', 'SELECT 1'))",
        "SELECT PG_SLEEP(1) FROM customers",
    ],
)
def test_rejects_dangerous_functions(
    demo_schema: DatabaseSchema,
    fn_call: str,
) -> None:
    """Verify dangerous sleep/file/remote functions are blocked anywhere in AST."""
    result = validate_sql(fn_call, demo_schema)

    assert result.is_safe is False
    assert result.sanitized_sql is None
    assert any("Blocked SQL function" in reason for reason in result.reasons)


@pytest.mark.parametrize(
    "unknown_table_sql",
    [
        "SELECT * FROM secrets",
        "SELECT * FROM sqlite_master",
        "SELECT * FROM orders WHERE customer_id IN (SELECT id FROM admin_users)",
        "WITH cte AS (SELECT * FROM hidden_table) SELECT * FROM cte",
        "SELECT * FROM pg_catalog.pg_tables",
        "SELECT * FROM main.orders",
    ],
)
def test_rejects_tables_outside_introspected_schema(
    demo_schema: DatabaseSchema,
    unknown_table_sql: str,
) -> None:
    """Verify tables not in the introspected schema (or qualified external tables) are rejected."""
    result = validate_sql(unknown_table_sql, demo_schema)

    assert result.is_safe is False
    assert result.sanitized_sql is None
    assert len(result.reasons) >= 1


def test_rejects_union_set_operation_when_only_select_allowed(
    demo_schema: DatabaseSchema,
) -> None:
    """Verify non-SELECT root nodes such as UNION are rejected under strict SELECT rule."""
    result = validate_sql(
        "SELECT id FROM orders UNION SELECT id FROM customers",
        demo_schema,
    )

    assert result.is_safe is False
    assert result.sanitized_sql is None
    assert any("Only SELECT or WITH ... SELECT" in reason for reason in result.reasons)


def test_accepts_table_iterable_and_postgresql_dialect() -> None:
    """Verify validator supports explicit table allow-lists and postgresql dialect."""
    result = validate_sql(
        "SELECT DATE_TRUNC('month', order_date) AS m, COUNT(*) FROM orders GROUP BY m",
        ["orders", "customers"],
        dialect="postgresql",
    )

    assert result.is_safe is True
    assert result.sanitized_sql is not None
    assert "LIMIT 1000" in result.sanitized_sql
