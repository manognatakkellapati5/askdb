"""FastAPI route definitions for health, schema, and natural-language SQL queries."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from backend.app.api.dependencies import (
    get_app_settings,
    get_llm,
    get_readonly_engine,
    get_schema_engine,
)
from backend.app.core.config import Settings
from backend.app.core.executor import DatabaseExecutionError
from backend.app.core.llm import LLMProvider
from backend.app.core.pipeline import QueryPipelineResult, run_query_pipeline
from backend.app.core.schema_introspect import DatabaseSchema, get_schema, refresh_schema

router = APIRouter()


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str
    database: str


class QueryRequest(BaseModel):
    """Natural-language query request payload."""

    question: str = Field(..., min_length=1, max_length=1000)


@router.get("/health", response_model=HealthResponse)
def health_check(
    readonly_engine: Annotated[Engine, Depends(get_readonly_engine)],
) -> HealthResponse:
    """Verify API and read-only database connectivity."""
    try:
        with readonly_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise DatabaseExecutionError("Database health check failed.") from exc
    return HealthResponse(status="ok", database="ok")


@router.get("/schema", response_model=DatabaseSchema)
def read_schema(
    schema_engine: Annotated[Engine, Depends(get_schema_engine)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    refresh: Annotated[bool, Query()] = False,
) -> DatabaseSchema:
    """Return the cached database schema, optionally refreshing from the database."""
    if refresh:
        return refresh_schema(schema_engine, sample_rows=settings.schema_sample_rows)
    return get_schema(schema_engine, sample_rows=settings.schema_sample_rows)


@router.post("/query", response_model=QueryPipelineResult)
def query_database(
    payload: QueryRequest,
    schema_engine: Annotated[Engine, Depends(get_schema_engine)],
    readonly_engine: Annotated[Engine, Depends(get_readonly_engine)],
    llm_provider: Annotated[LLMProvider, Depends(get_llm)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> QueryPipelineResult:
    """Translate a natural-language question into validated read-only SQL and execute it."""
    return run_query_pipeline(
        payload.question,
        schema_engine=schema_engine,
        readonly_engine=readonly_engine,
        llm_provider=llm_provider,
        sample_rows=settings.schema_sample_rows,
        timeout_seconds=settings.query_timeout_seconds,
        max_rows=settings.max_result_rows,
    )
