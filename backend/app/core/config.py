"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE_PATH = PROJECT_ROOT / ".env"


def _strip_quotes_and_whitespace(value: object) -> object:
    """Strip surrounding whitespace and matching quotes from string env values."""
    if not isinstance(value, str):
        return value
    cleaned = value.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ('"', "'"):
        cleaned = cleaned[1:-1].strip()
    return cleaned


class Settings(BaseSettings):
    """Configuration values sourced from environment variables or project root .env."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE_PATH,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(default="sqlite:///data/askdb_demo.db")
    schema_sample_rows: int = Field(default=3, ge=0, le=20)
    llm_provider: str = Field(default="gemini")
    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    query_timeout_seconds: float = Field(default=10.0, gt=0.0, le=300.0)
    max_result_rows: int = Field(default=1000, ge=1, le=10000)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    @field_validator("llm_provider", "gemini_api_key", "gemini_model", mode="before")
    @classmethod
    def _clean_string_env_fields(cls, value: object) -> object:
        return _strip_quotes_and_whitespace(value)

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins, falling back to local Vite URLs when empty."""
        parsed = [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip().rstrip("/")
        ]
        return parsed or ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
