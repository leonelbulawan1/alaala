"""Application settings, read from environment variables / backend/.env."""

from __future__ import annotations

import secrets
import warnings
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
                                      env_prefix="ALAALA_", extra="ignore")

    env: str = "development"  # development | test | production
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'alaala.db').as_posix()}"
    secret_key: str = ""
    access_token_minutes: int = 120
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    swipl: str = "swipl"
    prolog_timeout_seconds: float = 10.0

    # AI provider: "mock" (deterministic, no network) or "openai_compatible"
    ai_provider: str = "mock"
    ai_model: str = ""
    ai_base_url: str = "https://api.openai.com/v1"
    ai_api_key: str = ""
    ai_timeout_seconds: float = 30.0

    # Simulation tools (death trigger, simulated date). Never enable in production.
    allow_simulation: bool = True

    login_rate_limit_per_minute: int = 10
    ask_rate_limit_per_minute: int = 30

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def effective_secret(self) -> str:
        if self.secret_key:
            return self.secret_key
        if self.env == "production":
            raise RuntimeError("ALAALA_SECRET_KEY must be set in production")
        warnings.warn("ALAALA_SECRET_KEY not set; using an ephemeral development key", stacklevel=2)
        self.secret_key = secrets.token_urlsafe(48)
        return self.secret_key


@lru_cache
def get_settings() -> Settings:
    return Settings()
