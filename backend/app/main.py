"""FastAPI application factory and clean domain exception handling."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.engine import make_url

from backend.app.api.dependencies import dispose_cached_engines, get_app_settings
from backend.app.api.routes import router
from backend.app.core.config import get_settings
from backend.app.core.executor import (
    DatabaseExecutionError,
    QueryTimeoutError,
    UnvalidatedQueryError,
)
from backend.app.core.llm import LLMProviderError
from backend.app.core.pipeline import SQLValidationRejectedError
from backend.app.core.prompt_builder import PromptBuilderError
from backend.app.core.schema_introspect import SchemaIntrospectionError
from data.seed import seed_database

logger = logging.getLogger(__name__)


def _ensure_demo_database(database_url: str) -> None:
    """Seed the demo SQLite database on startup if the target file is missing or empty."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return
    if not url.database or url.database == ":memory:":
        return

    db_path = Path(url.database)
    if db_path.exists() and db_path.stat().st_size > 0:
        return

    logger.info("SQLite database missing at %s; seeding demo e-commerce data.", db_path)
    seed_database(database_url)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings_provider = app.dependency_overrides.get(get_app_settings, get_settings)
    settings = settings_provider()
    _ensure_demo_database(settings.database_url)
    yield
    dispose_cached_engines()


def _register_exception_handlers(app: FastAPI) -> None:
    """Map domain exceptions to clean HTTP responses without leaking stack traces."""

    @app.exception_handler(PromptBuilderError)
    async def _handle_prompt_error(
        _request: Request,
        exc: PromptBuilderError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": str(exc)},
        )

    @app.exception_handler(SQLValidationRejectedError)
    async def _handle_validation_error(
        _request: Request,
        exc: SQLValidationRejectedError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": "Generated SQL failed safety validation.", "reasons": exc.reasons},
        )

    @app.exception_handler(UnvalidatedQueryError)
    async def _handle_unvalidated_error(
        _request: Request,
        exc: UnvalidatedQueryError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": str(exc)},
        )

    @app.exception_handler(QueryTimeoutError)
    async def _handle_timeout_error(
        _request: Request,
        exc: QueryTimeoutError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(LLMProviderError)
    async def _handle_llm_error(
        _request: Request,
        exc: LLMProviderError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={"detail": str(exc)},
        )

    @app.exception_handler(DatabaseExecutionError)
    async def _handle_db_exec_error(
        _request: Request,
        exc: DatabaseExecutionError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": str(exc)},
        )

    @app.exception_handler(SchemaIntrospectionError)
    async def _handle_schema_error(
        _request: Request,
        exc: SchemaIntrospectionError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": str(exc)},
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected_error(
        _request: Request,
        _exc: Exception,
    ) -> JSONResponse:
        logger.exception("Unhandled server exception")
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error."},
        )


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    application = FastAPI(
        title="AskDB API",
        version="0.1.0",
        description="Natural-language Text-to-SQL interface",
        lifespan=_lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    application.include_router(router)
    _register_exception_handlers(application)
    return application


app = create_app()
