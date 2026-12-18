"""Application settings, read from environment variables / backend/.env."""

from __future__ import annotations

import secrets
import warnings
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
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
    # Optional regex for extra allowed origins, e.g. Vercel preview deployments:
    # ^https://alaala-[a-z0-9-]+\.vercel\.app$
    cors_origin_regex: str = ""

    # First administrator, created at start-up if it does not exist yet.
    admin_email: str = ""
    admin_password: str = ""
    # Load the fictional demonstration vault at start-up (only if the database has no owners).
    seed_demo: bool = False
    # Password for every demo account. Required when env=production and seed_demo=true.
    demo_password: str = ""

    swipl: str = "swipl"
    prolog_timeout_seconds: float = 10.0

    # AI provider: "mock" (deterministic, no network), "anthropic" (Claude) or "openai_compatible"
    ai_provider: str = "mock"
    ai_model: str = ""
    ai_base_url: str = ""
    ai_api_key: str = ""
    ai_timeout_seconds: float = 30.0
    # Optional, for OpenAI-compatible providers: "none" | "low" | "medium" | "high" (e.g. Gemini thinking)
    ai_reasoning_effort: str = ""
    # With a real model, summary-level entries are summarised by an isolated model call
    # (output checked for verbatim copying; falls back to the deterministic summary).
    ai_model_summaries: bool = True
    # Previous questions (never previous answers) passed as context for follow-ups.
    ai_context_questions: int = 4
    # If the real model fails (bad key, outage, no credit), answer with the built-in
    # deterministic assistant instead of an error. Authorization is identical either way.
    ai_fallback_to_builtin: bool = True

    # Testing tools (simulated date, tamper demonstration). Defaults to off in production.
    allow_simulation: bool | None = None

    # Public address of the web app, used in invitation links (e.g. https://alaala-nine.vercel.app).
    public_app_url: str = "http://localhost:5173"
    # Email delivery for beneficiary invitations: "" (off: the owner copies the link),
    # "console" (log only), "brevo" (HTTPS API, free tier) or "smtp".
    email_provider: str = ""
    email_from: str = ""
    email_from_name: str = "MMK – Maalaala Mo Kaya"
    brevo_api_key: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    invite_valid_days: int = 7

    login_rate_limit_per_minute: int = 10
    ask_rate_limit_per_minute: int = 30

    @field_validator("demo_password", "admin_email", "admin_password", "ai_api_key", "brevo_api_key",
                     "smtp_password", "email_from", "public_app_url", mode="before")
    @classmethod
    def _strip(cls, v):
        # A space accidentally pasted into a hosting dashboard should not lock anyone out.
        return v.strip() if isinstance(v, str) else v

    @property
    def simulation_enabled(self) -> bool:
        return self.allow_simulation if self.allow_simulation is not None else self.env != "production"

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
