"""Unit and integration tests for read-only executor, pipeline, and FastAPI endpoints."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from backend.app.api.dependencies import (
    dispose_cached_engines,
    get_app_settings,
    get_llm,
    get_readonly_engine,
    get_schema_engine,
)
from backend.app.core.config import Settings, get_settings
from backend.app.core.executor import (
    DatabaseExecutionError,
    QueryExecutionResult,
    QueryTimeoutError,
    UnvalidatedQueryError,
    create_readonly_engine,
    execute_validated_sql,
)
from backend.app.core.llm import LLMProvider, LLMProviderError
from backend.app.core.schema_introspect import clear_schema_cache, introspect_schema
from backend.app.core.sql_validator import SQLValidationResult, validate_sql
from backend.app.main import create_app
from data.seed import seed_database


@pytest.fixture(autouse=True)
def _clean_caches() -> Iterator[None]:
    """Reset settings, schema, and engine caches around every test."""
    get_settings.cache_clear()
    clear_schema_cache()
    dispose_cached_engines()
    yield
    get_settings.cache_clear()
    clear_schema_cache()
    dispose_cached_engines()


@pytest.fixture(scope="module")
def seeded_db_url(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Create a seeded SQLite DB once for executor and API tests."""
    db_file: Path = tmp_path_factory.mktemp("api") / "askdb_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    seed_database(db_url, num_orders=80, num_customers=20)
    return db_url


@pytest.fixture()
def schema_engine(seeded_db_url: str) -> Iterator[Engine]:
    """Provide a standard SQLAlchemy engine for schema introspection."""
    engine = create_engine(seeded_db_url, future=True)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def readonly_engine(seeded_db_url: str) -> Iterator[Engine]:
    """Provide a SQLite read-only URI engine."""
    engine = create_readonly_engine(seeded_db_url, timeout_seconds=5.0)
    try:
        yield engine
    finally:
        engine.dispose()


class _StubLLMProvider(LLMProvider):
    """Deterministic mocked LLMProvider for API integration tests."""

    def __init__(self, sql_to_return: str = "", exc: Exception | None = None) -> None:
        self._sql = sql_to_return
        self._exc = exc
        self.prompts_seen: list[tuple[str, str | None]] = []

    def generate_sql(self, prompt: str, *, system_prompt: str | None = None) -> str:
        self.prompts_seen.append((prompt, system_prompt))
        if self._exc is not None:
            raise self._exc
        return self._sql


def test_readonly_sqlite_uri_blocks_write_attempts(readonly_engine: Engine) -> None:
    """Verify the read-only SQLite URI engine rejects write operations at the DB layer."""
    with pytest.raises(SQLAlchemyError):
        with readonly_engine.begin() as conn:
            conn.execute(
                text("INSERT INTO categories (name, description) VALUES ('Hack', 'Blocked')")
            )


def test_executor_runs_validated_sql_and_enforces_max_rows(
    schema_engine: Engine,
    readonly_engine: Engine,
) -> None:
    """Verify executor returns columns, rows, row_count, timing, and enforces max_rows."""
    schema = introspect_schema(schema_engine)
    validation = validate_sql("SELECT id, status, total_amount FROM orders ORDER BY id", schema)
    assert validation.is_safe is True

    result = execute_validated_sql(validation, readonly_engine, max_rows=5)
    assert isinstance(result, QueryExecutionResult)
    assert result.columns == ["id", "status", "total_amount"]
    assert result.row_count == 5
    assert len(result.rows) == 5
    assert result.execution_time_ms >= 0.0
    assert isinstance(result.rows[0]["total_amount"], float)


def test_executor_refuses_unvalidated_sql(readonly_engine: Engine) -> None:
    """Verify UnvalidatedQueryError is raised if unsafe validation result is passed."""
    unsafe = SQLValidationResult(is_safe=False, reasons=["Disallowed"], sanitized_sql=None)
    with pytest.raises(UnvalidatedQueryError):
        execute_validated_sql(unsafe, readonly_engine)


def test_executor_enforces_statement_timeout_on_slow_query(readonly_engine: Engine) -> None:
    """Verify SQLite progress handler aborts slow queries with QueryTimeoutError."""
    slow_sql = (
        "WITH RECURSIVE cnt(x) AS ("
        "SELECT 1 UNION ALL SELECT x + 1 FROM cnt WHERE x < 5000000"
        ") SELECT COUNT(*) AS total FROM cnt"
    )
    validation = SQLValidationResult(is_safe=True, reasons=[], sanitized_sql=slow_sql)

    with pytest.raises(QueryTimeoutError, match="exceeded the"):
        execute_validated_sql(validation, readonly_engine, timeout_seconds=0.01)


def test_executor_missing_sqlite_file_raises_clean_error(tmp_path: Path) -> None:
    """Verify missing SQLite database raises DatabaseExecutionError without tracebacks."""
    missing = tmp_path / "missing.db"
    with pytest.raises(DatabaseExecutionError, match="Database file could not be found"):
        create_readonly_engine(f"sqlite:///{missing.as_posix()}")


def _make_test_client(
    seeded_db_url: str,
    schema_engine: Engine,
    readonly_engine: Engine,
    llm: LLMProvider,
    *,
    timeout_seconds: float = 10.0,
    max_rows: int = 1000,
) -> TestClient:
    """Build a TestClient wired to the temp seeded DB and mocked LLMProvider."""
    app = create_app()
    test_settings = Settings(
        database_url=seeded_db_url,
        schema_sample_rows=3,
        query_timeout_seconds=timeout_seconds,
        max_result_rows=max_rows,
    )
    app.dependency_overrides[get_app_settings] = lambda: test_settings
    app.dependency_overrides[get_schema_engine] = lambda: schema_engine
    app.dependency_overrides[get_readonly_engine] = lambda: readonly_engine
    app.dependency_overrides[get_llm] = lambda: llm
    return TestClient(app)


def test_api_health_and_schema_endpoints(
    seeded_db_url: str,
    schema_engine: Engine,
    readonly_engine: Engine,
) -> None:
    """Verify GET /health and GET /schema endpoints return expected payloads."""
    llm = _StubLLMProvider("SELECT 1")
    with _make_test_client(seeded_db_url, schema_engine, readonly_engine, llm) as client:
        health_resp = client.get("/health")
        assert health_resp.status_code == 200
        assert health_resp.json() == {"status": "ok", "database": "ok"}

        schema_resp = client.get("/schema")
        assert schema_resp.status_code == 200
        schema_data = schema_resp.json()
        assert schema_data["dialect"] == "sqlite"
        table_names = {t["name"] for t in schema_data["tables"]}
        assert table_names == {
            "categories",
            "customers",
            "orders",
            "order_items",
            "payments",
            "products",
        }
        assert "CREATE TABLE orders (" in schema_data["ddl"]

        refresh_resp = client.get("/schema?refresh=true")
        assert refresh_resp.status_code == 200
        assert refresh_resp.json()["dialect"] == "sqlite"


def test_api_post_query_end_to_end_with_mocked_llm(
    seeded_db_url: str,
    schema_engine: Engine,
    readonly_engine: Engine,
) -> None:
    """Verify POST /query executes question -> prompt -> LLM -> validate -> execute."""
    sql = (
        "SELECT c.name AS category, COUNT(p.id) AS product_count "
        "FROM categories c "
        "JOIN products p ON c.id = p.category_id "
        "GROUP BY c.id, c.name "
        "ORDER BY product_count DESC"
    )
    llm = _StubLLMProvider(sql_to_return=sql)

    with _make_test_client(seeded_db_url, schema_engine, readonly_engine, llm) as client:
        resp = client.post("/query", json={"question": "How many products are in each category?"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["question"] == "How many products are in each category?"
    assert "LIMIT 1000" in body["sql"]
    assert body["columns"] == ["category", "product_count"]
    assert body["row_count"] == 8
    assert len(body["rows"]) == 8
    assert body["execution_time_ms"] >= 0.0
    assert body["chart"]["chart_type"] == "bar"
    assert body["chart"]["x_column"] == "category"
    assert body["chart"]["y_column"] == "product_count"
    assert len(llm.prompts_seen) == 1
    assert "CREATE TABLE categories (" in (llm.prompts_seen[0][1] or "")


def test_api_post_query_blocks_unsafe_llm_sql_cleanly(
    seeded_db_url: str,
    schema_engine: Engine,
    readonly_engine: Engine,
) -> None:
    """Verify unsafe SQL from LLM is rejected with 400 and no stack traces."""
    llm = _StubLLMProvider(sql_to_return="DROP TABLE orders;")

    with _make_test_client(seeded_db_url, schema_engine, readonly_engine, llm) as client:
        resp = client.post("/query", json={"question": "Delete everything"})

    assert resp.status_code == 400
    body = resp.json()
    assert body["detail"] == "Generated SQL failed safety validation."
    assert len(body["reasons"]) >= 1
    assert "Traceback" not in resp.text


def test_api_post_query_handles_llm_error_and_timeout_cleanly(
    seeded_db_url: str,
    schema_engine: Engine,
    readonly_engine: Engine,
) -> None:
    """Verify LLM failures return 502 and query timeouts return 504 with clean JSON."""
    failing_llm = _StubLLMProvider(exc=LLMProviderError("LLM provider request failed."))
    with _make_test_client(seeded_db_url, schema_engine, readonly_engine, failing_llm) as client:
        llm_err_resp = client.post("/query", json={"question": "Total orders?"})
    assert llm_err_resp.status_code == 502
    assert llm_err_resp.json() == {"detail": "LLM provider request failed."}

    slow_llm = _StubLLMProvider(
        sql_to_return=(
            "WITH RECURSIVE cnt(x) AS ("
            "SELECT 1 UNION ALL SELECT x + 1 FROM cnt WHERE x < 5000000"
            ") SELECT COUNT(*) AS total FROM cnt"
        )
    )
    with _make_test_client(
        seeded_db_url,
        schema_engine,
        readonly_engine,
        slow_llm,
        timeout_seconds=0.01,
    ) as client:
        timeout_resp = client.post("/query", json={"question": "Run slow query"})
    assert timeout_resp.status_code == 504
    assert "exceeded the" in timeout_resp.json()["detail"]
    assert "Traceback" not in timeout_resp.text


def test_app_startup_auto_seeds_missing_sqlite_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify FastAPI startup creates and seeds a missing SQLite database automatically."""
    fresh_db = tmp_path / "ephemeral" / "askdb_demo.db"
    assert not fresh_db.exists()

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{fresh_db.as_posix()}")
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as client:
        assert fresh_db.exists()
        assert fresh_db.stat().st_size > 0
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "database": "ok"}

        schema_resp = client.get("/schema")
        assert schema_resp.status_code == 200
        table_names = {t["name"] for t in schema_resp.json()["tables"]}
        assert "orders" in table_names


def test_cors_origins_normalizes_trailing_slashes_and_empty_fallback() -> None:
    """Verify CORS_ORIGINS strips trailing slashes and falls back when empty."""
    custom = Settings(cors_origins="https://askdb.onrender.com/, http://localhost:5173/ ")
    assert custom.cors_origins_list == [
        "https://askdb.onrender.com",
        "http://localhost:5173",
    ]

    empty = Settings(cors_origins="   ")
    assert empty.cors_origins_list == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
