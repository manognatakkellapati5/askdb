"""Abstract base class and shared utilities for LLM SQL providers."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod

_FENCE_BLOCK_RE = re.compile(
    r"^\s*```(?:[a-zA-Z0-9_-]+)?\s*\n?(.*?)\n?\s*```\s*$",
    re.DOTALL,
)


class LLMProviderError(Exception):
    """Safe domain error raised when an LLM provider fails or is misconfigured."""


def strip_markdown_fences(raw_text: str) -> str:
    """Remove surrounding markdown code fences and whitespace from LLM SQL output."""
    cleaned = raw_text.strip()
    match = _FENCE_BLOCK_RE.match(cleaned)
    if match:
        cleaned = match.group(1).strip()
    return cleaned


class LLMProvider(ABC):
    """Abstract interface for Text-to-SQL LLM providers."""

    @abstractmethod
    def generate_sql(self, prompt: str, *, system_prompt: str | None = None) -> str:
        """Generate a SQL query string from the given prompt."""
