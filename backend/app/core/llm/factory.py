"""Factory for instantiating the configured LLM provider."""

from __future__ import annotations

from collections.abc import Callable

from backend.app.core.config import Settings, get_settings
from backend.app.core.llm.base import LLMProvider, LLMProviderError
from backend.app.core.llm.gemini import GeminiProvider

ProviderBuilder = Callable[[Settings], LLMProvider]


def _build_gemini(settings: Settings) -> LLMProvider:
    return GeminiProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
    )


_PROVIDER_REGISTRY: dict[str, ProviderBuilder] = {
    "gemini": _build_gemini,
}


def get_llm_provider(
    provider_name: str | None = None,
    *,
    settings: Settings | None = None,
) -> LLMProvider:
    """Create an LLMProvider instance based on LLM_PROVIDER configuration."""
    resolved_settings = settings or get_settings()
    raw_name = provider_name if provider_name is not None else resolved_settings.llm_provider
    normalized = raw_name.strip().lower()

    builder = _PROVIDER_REGISTRY.get(normalized)
    if builder is None:
        supported = ", ".join(sorted(_PROVIDER_REGISTRY))
        raise LLMProviderError(
            f"Unsupported LLM provider '{normalized}'. Supported providers: {supported}."
        )
    return builder(resolved_settings)
