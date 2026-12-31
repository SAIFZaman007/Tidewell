"""Settings, read from environment variables or backend/.env."""

import logging
import secrets
from datetime import datetime
from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://tidewell:tidewell@localhost:5432/tidewell"

    # AI model. Set one key. "auto" picks the first key set, in the order below;
    # see app/services/agent/llm.py.
    llm_provider: Literal["auto", "anthropic", "openai", "gemini"] = "auto"
    llm_model: str = ""  # empty: the provider's default (DEFAULT_MODELS in agent/llm.py)
    # Thinking effort for reasoning models (OpenAI, Gemini). Empty: a tuned default
    # (DEFAULT_EFFORT in agent/llm.py). Lower is faster.
    llm_reasoning_effort: Literal["", "none", "minimal", "low", "medium", "high"] = ""
    anthropic_api_key: SecretStr = SecretStr("")
    openai_api_key: SecretStr = SecretStr("")
    gemini_api_key: SecretStr = Field(
        default=SecretStr(""), validation_alias=AliasChoices("gemini_api_key", "google_api_key")
    )

    # Dashboard login. There is deliberately no fixed default secret or password.
    # Empty means a random secret per start: fine for a demo, sessions end on restart.
    jwt_secret: SecretStr = Field(default=SecretStr(""), min_length=32, validate_default=True)
    # Optional first admin, created on startup if the username does not exist yet.
    admin_username: str | None = None
    admin_password: SecretStr | None = Field(default=None, min_length=12)
    # Demo mode creates the documented demo accounts. Never enable it in production.
    seed_demo: bool = False
    jwt_ttl_minutes: int = 480
    cookie_secure: bool = False  # set true behind HTTPS

    # The brief fixes "today" at 1 December 2026.
    app_now: datetime = datetime(2026, 12, 1, 9, 0)

    # Abuse and cost limits.
    chat_per_minute: int = 15
    chat_per_day: int = 1000
    max_messages_per_conversation: int = 40

    @field_validator("jwt_secret", mode="before")
    @classmethod
    def _random_secret_when_empty(cls, value: object) -> object:
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        if not raw:
            logging.getLogger("tidewell.config").warning(
                "JWT_SECRET is not set: using a random one. Set it in production."
            )
            return secrets.token_hex(32)
        return value


def _explain(item: dict) -> str:
    """Plain wording for length rules (pydantic says "items" for secret strings)."""
    if item["type"] == "too_short":
        return f"must be at least {item['ctx']['min_length']} characters"
    return item["msg"]


class SettingsError(RuntimeError):
    """A setting in .env or the environment is missing or invalid."""


@lru_cache
def get_settings() -> Settings:
    """Load settings once. A bad value stops start-up with one readable line per problem,
    naming the variable but never printing its value (it may be a password or key)."""
    try:
        return Settings()
    except ValidationError as error:
        problems = "\n".join(
            f"  {'.'.join(str(part) for part in item['loc']).upper()}: {_explain(item)}"
            for item in error.errors(include_input=False, include_url=False)
        )
        raise SettingsError(f"Fix these values in backend/.env:\n{problems}") from None
