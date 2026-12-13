"""Google Gemini LLM provider using the google-genai SDK."""

from __future__ import annotations

import logging
from typing import Protocol

from google import genai
from google.genai import types
from google.genai.errors import APIError

from backend.app.core.config import get_settings
from backend.app.core.llm.base import LLMProvider, LLMProviderError, strip_markdown_fences

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"


def _clean_credential(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ('"', "'"):
        cleaned = cleaned[1:-1].strip()
    return cleaned


class _GenerateResponse(Protocol):
    """Minimal structural protocol for Gemini generate_content responses."""

    @property
    def text(self) -> str | None: ...


class _ModelsClient(Protocol):
    """Minimal structural protocol for Gemini models resource."""

    def generate_content(
        self,
        *,
        model: str,
        contents: str,
        config: types.GenerateContentConfig | None = None,
    ) -> _GenerateResponse: ...


class _GenAIClient(Protocol):
    """Minimal structural protocol for google.genai.Client."""

    @property
    def models(self) -> _ModelsClient: ...


class GeminiProvider(LLMProvider):
    """Text-to-SQL provider backed by Google Gemini via google-genai."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        client: _GenAIClient | None = None,
    ) -> None:
        settings = get_settings()
        raw_key = settings.gemini_api_key if api_key is None else api_key
        resolved_key = _clean_credential(raw_key)
        resolved_model = _clean_credential(
            model or settings.gemini_model or DEFAULT_GEMINI_MODEL
        )

        if client is None and not resolved_key:
            raise LLMProviderError("GEMINI_API_KEY is not configured.")

        self._model = resolved_model
        self._client: _GenAIClient = (
            client if client is not None else genai.Client(api_key=resolved_key)
        )

    @property
    def model(self) -> str:
        """Return the configured Gemini model name."""
        return self._model

    def generate_sql(self, prompt: str, *, system_prompt: str | None = None) -> str:
        """Generate a single SQL query at temperature 0 and strip markdown fences."""
        if not prompt.strip():
            raise LLMProviderError("Prompt cannot be empty.")

        config = types.GenerateContentConfig(
            temperature=0.0,
            system_instruction=system_prompt if system_prompt else None,
        )

        try:
            response = self._client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=config,
            )
        except APIError as exc:
            logger.exception("Gemini API request failed")
            raise LLMProviderError("LLM provider request failed.") from exc
        except Exception as exc:
            logger.exception("Unexpected error calling Gemini provider")
            raise LLMProviderError("Unexpected LLM provider error.") from exc

        raw_text = response.text or ""
        sql = strip_markdown_fences(raw_text)
        if not sql:
            raise LLMProviderError("LLM provider returned an empty SQL response.")
        return sql
