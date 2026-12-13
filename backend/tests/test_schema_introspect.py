"""Tests for demo database seeding and SQLAlchemy schema introspection."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine, text

from backend.app.core.schema_introspect import (
    DatabaseSchema,
    SchemaIntrospectionError,
    clear_schema_cache,
    get_schema,
    introspect_schema,
    refresh_schema,
)
from data.seed import seed_database


@pytest.fixture(autouse=True)
def _reset_cache() -> Iterator[None]:
    """Ensure every test runs with a clean in-memory schema cache."""
    clear_schema_cache()
    yield
    clear_schema_cache()


@pytest.fixture(scope="module")
def seeded_db_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Seed a full 5,000-order SQLite e-commerce database once per test module."""
    db_file: Path = tmp_path_factory.mktemp("askdb") / "test_ecommerce.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    seed_database(db_url)
    return db_url


@pytest.fixture()
def seeded_engine(seeded_db_url: str) -> Iterator[Engine]:
    """Provide a SQLAlchemy Engine connected to the seeded demo database."""
    engine = create_engine(seeded_db_url, future=True)
    try:
        yield engine
    finally:
        engine.dispose()


def test_seed_creates_expected_tables_and_two_year_orders(seeded_engine: Engine) -> None:
    """Verify the seeded database contains all 6 tables and ~5,000 orders over 2 years."""
    with seeded_engine.connect() as conn:
        order_count = conn.execute(text("SELECT COUNT(*) FROM orders")).scalar_one()
        min_max = conn.execute(
            text("SELECT MIN(order_date), MAX(order_date) FROM orders")
        ).one()
        item_count = conn.execute(text("SELECT COUNT(*) FROM order_items")).scalar_one()
        payment_count = conn.execute(text("SELECT COUNT(*) FROM payments")).scalar_one()

    assert order_count == 5000
    assert payment_count == 5000
    assert item_count >= 5000

    min_dt = datetime.fromisoformat(str(min_max[0]))
    max_dt = datetime.fromisoformat(str(min_max[1]))
    span_days = (max_dt - min_dt).days
    assert 720 <= span_days <= 731


def test_introspect_extracts_tables_columns_and_sample_rows(seeded_engine: Engine) -> None:
    """Verify table names, column metadata, nullability, PKs, and 3 sample rows."""
    schema = introspect_schema(seeded_engine, sample_rows=3)

    assert isinstance(schema, DatabaseSchema)
    assert schema.dialect == "sqlite"

    table_map = {tbl.name: tbl for tbl in schema.tables}
    assert set(table_map.keys()) == {
        "categories",
        "customers",
        "orders",
        "order_items",
        "payments",
        "products",
    }

    payments = table_map["payments"]
    assert payments.primary_key == ["id"]
    col_map = {col.name: col for col in payments.columns}
    assert set(col_map.keys()) == {
        "id",
        "order_id",
        "payment_method",
        "status",
        "amount",
        "paid_at",
    }
    assert col_map["id"].primary_key is True
    assert col_map["amount"].nullable is False
    assert col_map["paid_at"].nullable is True

    for tbl in schema.tables:
        assert len(tbl.sample_rows) == 3
        expected_cols = {col.name for col in tbl.columns}
        for row in tbl.sample_rows:
            assert set(row.keys()) == expected_cols


def test_introspect_extracts_foreign_keys(seeded_engine: Engine) -> None:
    """Verify foreign key constraints are captured across all related tables."""
    schema = introspect_schema(seeded_engine)
    table_map = {tbl.name: tbl for tbl in schema.tables}

    def fk_tuples(table_name: str) -> set[tuple[tuple[str, ...], str, tuple[str, ...]]]:
        return {
            (tuple(fk.constrained_columns), fk.referred_table, tuple(fk.referred_columns))
            for fk in table_map[table_name].foreign_keys
        }

    assert fk_tuples("categories") == set()
    assert fk_tuples("customers") == set()
    assert fk_tuples("products") == {(("category_id",), "categories", ("id",))}
    assert fk_tuples("orders") == {(("customer_id",), "customers", ("id",))}
    assert fk_tuples("order_items") == {
        (("order_id",), "orders", ("id",)),
        (("product_id",), "products", ("id",)),
    }
    assert fk_tuples("payments") == {(("order_id",), "orders", ("id",))}


def test_ddl_output_format(seeded_engine: Engine) -> None:
    """Verify compact DDL output includes CREATE TABLE, FKs, and sample rows."""
    schema = introspect_schema(seeded_engine, sample_rows=3)
    ddl = schema.ddl

    for table_name in (
        "categories",
        "customers",
        "orders",
        "order_items",
        "payments",
        "products",
    ):
        assert f"CREATE TABLE {table_name} (" in ddl

    assert "PRIMARY KEY" in ddl
    assert "NOT NULL" in ddl
    assert "FOREIGN KEY (customer_id) REFERENCES customers (id)" in ddl
    assert "FOREIGN KEY (product_id) REFERENCES products (id)" in ddl
    assert "-- Sample rows (3):" in ddl


def test_schema_cache_and_refresh(tmp_path: Path) -> None:
    """Verify get_schema caches results in memory and refresh_schema updates them."""
    db_path = tmp_path / "cache_test.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", future=True)
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE items (id INTEGER PRIMARY KEY, label TEXT NOT NULL)"))

        first = get_schema(engine)
        second = get_schema(engine)
        assert second is first
        assert [t.name for t in first.tables] == ["items"]
        assert "-- Sample rows: (none)" in first.ddl

        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE tags ("
                    "item_id INTEGER NOT NULL, "
                    "tag TEXT NOT NULL, "
                    "PRIMARY KEY (item_id, tag)"
                    ")"
                )
            )

        still_cached = get_schema(engine)
        assert still_cached is first
        assert [t.name for t in still_cached.tables] == ["items"]

        refreshed = refresh_schema(engine)
        assert refreshed is not first
        assert [t.name for t in refreshed.tables] == ["items", "tags"]
        assert "PRIMARY KEY (item_id, tag)" in refreshed.ddl

        after_refresh = get_schema(engine)
        assert after_refresh is refreshed
    finally:
        engine.dispose()


def test_introspect_raises_clean_domain_error_on_failure(tmp_path: Path) -> None:
    """Verify database failures surface as SchemaIntrospectionError without tracebacks."""
    missing_dir = tmp_path / "does_not_exist" / "nested" / "bad.db"
    engine = create_engine(f"sqlite:///{missing_dir.as_posix()}", future=True)
    try:
        with pytest.raises(SchemaIntrospectionError) as exc_info:
            introspect_schema(engine)
        assert "Unable to inspect database schema." in str(exc_info.value)
        assert "Traceback" not in str(exc_info.value)
    finally:
        engine.dispose()
