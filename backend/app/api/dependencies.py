"""FastAPI dependency providers for settings, database engines, and LLM."""

from __future__ import annotations

from threading import RLock
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine, create_engine

from backend.app.core.config import Settings, get_settings
from backend.app.core.executor import create_readonly_engine
from backend.app.core.llm import LLMProvider, get_llm_provider

_engine_lock = RLock()
_schema_engines: dict[str, Engine] = {}
_readonly_engines: dict[tuple[str, float], Engine] = {}


def _get_or_create_schema_engine(database_url: str) -> Engine:
    with _engine_lock:
        engine = _schema_engines.get(database_url)
        if engine is None:
            engine = create_engine(database_url, future=True)
            _schema_engines[database_url] = engine
        return engine


def _get_or_create_readonly_engine(database_url: str, timeout_seconds: float) -> Engine:
    key = (database_url, timeout_seconds)
    with _engine_lock:
        engine = _readonly_engines.get(key)
        if engine is None:
            engine = create_readonly_engine(database_url, timeout_seconds=timeout_seconds)
            _readonly_engines[key] = engine
        return engine


def dispose_cached_engines() -> None:
    """Dispose and clear all cached SQLAlchemy engines."""
    with _engine_lock:
        for engine in _schema_engines.values():
            engine.dispose()
        for engine in _readonly_engines.values():
            engine.dispose()
        _schema_engines.clear()
        _readonly_engines.clear()


def get_app_settings() -> Settings:
    """Provide application settings."""
    return get_settings()


def get_schema_engine(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> Engine:
    """Provide the SQLAlchemy engine used for schema introspection and health checks."""
    return _get_or_create_schema_engine(settings.database_url)


def get_readonly_engine(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> Engine:
    """Provide the read-only SQLAlchemy engine used for executing validated SQL."""
    return _get_or_create_readonly_engine(
        settings.database_url,
        settings.query_timeout_seconds,
    )


def get_llm(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> LLMProvider:
    """Provide the configured LLMProvider instance."""
    return get_llm_provider(settings=settings)
