"""End-to-end Text-to-SQL orchestration pipeline."""

from __future__ import annotations

from pydantic import BaseModel, Field
from sqlalchemy import Engine

from backend.app.core.chart_selector import ChartRecommendation, select_chart
from backend.app.core.executor import CellValue, execute_validated_sql
from backend.app.core.llm import LLMProvider
from backend.app.core.prompt_builder import build_prompt
from backend.app.core.schema_introspect import get_schema
from backend.app.core.sql_validator import validate_sql


class SQLValidationRejectedError(Exception):
    """Raised when generated SQL fails AST safety validation."""

    def __init__(self, reasons: list[str]) -> None:
        self.reasons = reasons
        summary = "; ".join(reasons) if reasons else "Generated SQL failed safety validation."
        super().__init__(summary)


class QueryPipelineResult(BaseModel):
    """Structured output returned by the end-to-end Text-to-SQL pipeline."""

    question: str
    sql: str
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, CellValue]] = Field(default_factory=list)
    row_count: int = 0
    execution_time_ms: float = 0.0
    chart: ChartRecommendation


def run_query_pipeline(
    question: str,
    *,
    schema_engine: Engine,
    readonly_engine: Engine,
    llm_provider: LLMProvider,
    sample_rows: int = 3,
    timeout_seconds: float = 10.0,
    max_rows: int = 1000,
) -> QueryPipelineResult:
    """Execute question -> prompt -> LLM -> validate -> read-only execute."""
    cleaned_question = question.strip()
    schema = get_schema(schema_engine, sample_rows=sample_rows)
    built_prompt = build_prompt(cleaned_question, schema)
    raw_sql = llm_provider.generate_sql(
        built_prompt.user_prompt,
        system_prompt=built_prompt.system_prompt,
    )
    validation = validate_sql(
        raw_sql,
        schema,
        dialect=schema.dialect,
        default_limit=max_rows,
    )
    if not validation.is_safe or not validation.sanitized_sql:
        raise SQLValidationRejectedError(validation.reasons)

    exec_result = execute_validated_sql(
        validation,
        readonly_engine,
        timeout_seconds=timeout_seconds,
        max_rows=max_rows,
    )
    chart = select_chart(
        exec_result.columns,
        exec_result.rows,
        title=cleaned_question,
    )
    return QueryPipelineResult(
        question=cleaned_question,
        sql=validation.sanitized_sql,
        columns=exec_result.columns,
        rows=exec_result.rows,
        row_count=exec_result.row_count,
        execution_time_ms=exec_result.execution_time_ms,
        chart=chart,
    )
