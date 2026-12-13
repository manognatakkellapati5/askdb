"""Tests for LLM provider abstraction, Gemini provider (mocked), factory, and prompt builder."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.genai import types
from google.genai.errors import APIError
from sqlalchemy import create_engine

from backend.app.core.config import get_settings
from backend.app.core.llm import (
    GeminiProvider,
    LLMProvider,
    LLMProviderError,
    get_llm_provider,
    strip_markdown_fences,
)
from backend.app.core.prompt_builder import (
    FEW_SHOT_EXAMPLES,
    BuiltPrompt,
    PromptBuilderError,
    build_prompt,
    build_system_prompt,
)
from backend.app.core.schema_introspect import DatabaseSchema, clear_schema_cache, introspect_schema
from data.seed import seed_database


@pytest.fixture(autouse=True)
def _reset_settings_and_cache() -> Iterator[None]:
    """Reset cached settings and schema cache around every test."""
    get_settings.cache_clear()
    clear_schema_cache()
    yield
    get_settings.cache_clear()
    clear_schema_cache()


class _FakeModels:
    """In-memory fake for google.genai.Client.models."""

    def __init__(self, response_text: str | None = None, exc: Exception | None = None) -> None:
        self._response_text = response_text
        self._exc = exc
        self.calls: list[dict[str, object]] = []

    def generate_content(
        self,
        *,
        model: str,
        contents: str,
        config: types.GenerateContentConfig | None = None,
    ) -> SimpleNamespace:
        self.calls.append({"model": model, "contents": contents, "config": config})
        if self._exc is not None:
            raise self._exc
        return SimpleNamespace(text=self._response_text)


class _FakeGenAIClient:
    """In-memory fake google.genai.Client."""

    def __init__(self, models: _FakeModels) -> None:
        self.models = models


@pytest.fixture(scope="module")
def demo_schema(tmp_path_factory: pytest.TempPathFactory) -> DatabaseSchema:
    """Introspect a small seeded demo SQLite DB for prompt builder tests."""
    db_file: Path = tmp_path_factory.mktemp("prompt") / "demo.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    seed_database(db_url, num_orders=25, num_customers=15)
    engine = create_engine(db_url, future=True)
    try:
        return introspect_schema(engine, sample_rows=3)
    finally:
        engine.dispose()


def test_strip_markdown_fences_handles_sql_and_plain_fences() -> None:
    """Verify markdown SQL fences and extra whitespace are stripped cleanly."""
    assert strip_markdown_fences("```sql\nSELECT 1;\n```") == "SELECT 1;"
    assert strip_markdown_fences("```\nSELECT id FROM orders;\n```") == "SELECT id FROM orders;"
    assert strip_markdown_fences("  SELECT COUNT(*) FROM customers;  ") == (
        "SELECT COUNT(*) FROM customers;"
    )


def test_gemini_provider_uses_temp_zero_and_strips_fences() -> None:
    """Verify GeminiProvider calls gemini-3.5-flash-lite at temperature 0 and strips fences."""
    fake_models = _FakeModels(response_text="```sql\nSELECT COUNT(*) FROM orders;\n```")
    provider = GeminiProvider(
        api_key="test-key",
        client=_FakeGenAIClient(fake_models),
    )

    assert isinstance(provider, LLMProvider)
    assert provider.model == "gemini-3.5-flash-lite"

    sql = provider.generate_sql("How many orders?", system_prompt="Return one SELECT.")
    assert sql == "SELECT COUNT(*) FROM orders;"

    assert len(fake_models.calls) == 1
    call = fake_models.calls[0]
    assert call["model"] == "gemini-3.5-flash-lite"
    assert call["contents"] == "How many orders?"
    config = call["config"]
    assert isinstance(config, types.GenerateContentConfig)
    assert config.temperature == 0.0
    assert config.system_instruction == "Return one SELECT."


def test_gemini_provider_requires_api_key_without_injected_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify missing GEMINI_API_KEY raises a clean LLMProviderError."""
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    with pytest.raises(LLMProviderError, match="GEMINI_API_KEY is not configured"):
        GeminiProvider()


def test_settings_strips_quotes_and_whitespace_from_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify surrounding whitespace and quotes in GEMINI_API_KEY are stripped."""
    monkeypatch.setenv("GEMINI_API_KEY", '  "quoted-test-key"  ')
    monkeypatch.setenv("GEMINI_MODEL", " 'gemini-3.5-flash-lite' ")
    get_settings.cache_clear()

    settings = get_settings()
    assert settings.gemini_api_key == "quoted-test-key"
    assert settings.gemini_model == "gemini-3.5-flash-lite"


def test_gemini_provider_wraps_api_errors_cleanly() -> None:
    """Verify SDK APIError and empty responses surface as safe LLMProviderError."""
    api_err = APIError(code=503, response_json={"error": {"message": "upstream down"}})
    failing_provider = GeminiProvider(
        api_key="test-key",
        client=_FakeGenAIClient(_FakeModels(exc=api_err)),
    )
    with pytest.raises(LLMProviderError, match="LLM provider request failed"):
        failing_provider.generate_sql("SELECT 1")

    empty_provider = GeminiProvider(
        api_key="test-key",
        client=_FakeGenAIClient(_FakeModels(response_text="   ")),
    )
    with pytest.raises(LLMProviderError, match="empty SQL response"):
        empty_provider.generate_sql("SELECT 1")


def test_factory_selects_provider_from_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify get_llm_provider selects Gemini by default and validates LLM_PROVIDER."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-env-key")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    get_settings.cache_clear()

    default_provider = get_llm_provider()
    assert isinstance(default_provider, GeminiProvider)
    assert default_provider.model == "gemini-3.5-flash-lite"

    monkeypatch.setenv("LLM_PROVIDER", "GEMINI")
    get_settings.cache_clear()
    explicit_provider = get_llm_provider()
    assert isinstance(explicit_provider, GeminiProvider)

    monkeypatch.setenv("LLM_PROVIDER", "unknown-llm")
    get_settings.cache_clear()
    with pytest.raises(LLMProviderError, match="Unsupported LLM provider 'unknown-llm'"):
        get_llm_provider()


def test_prompt_builder_includes_dialect_ddl_few_shots_and_strict_rule(
    demo_schema: DatabaseSchema,
) -> None:
    """Verify build_prompt includes dialect rules, schema DDL, 3 examples, and strict rules."""
    assert len(FEW_SHOT_EXAMPLES) == 3

    built = build_prompt("What are total sales by country?", demo_schema)
    assert isinstance(built, BuiltPrompt)

    sys_prompt = built.system_prompt
    assert "sqlite" in sys_prompt.lower()
    assert "strftime('%Y-%m', col)" in sys_prompt
    assert "Return exactly one SELECT statement, no explanation." in sys_prompt
    assert "CREATE TABLE orders (" in sys_prompt
    assert "CREATE TABLE customers (" in sys_prompt

    for idx, (question, sql) in enumerate(FEW_SHOT_EXAMPLES, start=1):
        assert f"Example {idx}:" in sys_prompt
        assert question in sys_prompt
        assert sql in sys_prompt

    assert "Question: What are total sales by country?" in built.user_prompt
    assert built.full_prompt.startswith(sys_prompt)


def test_prompt_builder_rejects_blank_question_or_empty_ddl(
    demo_schema: DatabaseSchema,
) -> None:
    """Verify PromptBuilderError is raised for empty questions or empty DDL."""
    with pytest.raises(PromptBuilderError, match="Question cannot be empty"):
        build_prompt("   ", demo_schema)

    empty_schema = DatabaseSchema(dialect="sqlite", tables=[], ddl="")
    with pytest.raises(PromptBuilderError, match="DDL cannot be empty"):
        build_system_prompt(empty_schema)


def test_mocked_end_to_end_prompt_to_sql(demo_schema: DatabaseSchema) -> None:
    """Verify prompt builder output integrates cleanly with a mocked LLMProvider."""

    class _MockProvider(LLMProvider):
        def __init__(self) -> None:
            self.last_prompt = ""
            self.last_system: str | None = None

        def generate_sql(self, prompt: str, *, system_prompt: str | None = None) -> str:
            self.last_prompt = prompt
            self.last_system = system_prompt
            return strip_markdown_fences(
                "```sql\nSELECT country, COUNT(*) AS customers "
                "FROM customers GROUP BY country;\n```"
            )

    built = build_prompt("How many customers are in each country?", demo_schema)
    mock_provider = _MockProvider()
    sql = mock_provider.generate_sql(built.user_prompt, system_prompt=built.system_prompt)

    assert sql == "SELECT country, COUNT(*) AS customers FROM customers GROUP BY country;"
    assert "How many customers are in each country?" in mock_provider.last_prompt
    assert mock_provider.last_system is not None
    assert "CREATE TABLE customers (" in mock_provider.last_system
