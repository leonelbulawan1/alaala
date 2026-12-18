"""Select the configured provider (environment-driven)."""

from __future__ import annotations

from app.ai.providers.anthropic import AnthropicProvider
from app.ai.providers.base import LLMProvider
from app.ai.providers.mock import MockProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.core.config import get_settings
from app.exceptions import AIProviderError

_override: LLMProvider | None = None


def set_provider(provider: LLMProvider | None) -> None:
    """Test hook."""
    global _override
    _override = provider


def get_provider() -> LLMProvider:
    if _override is not None:
        return _override
    s = get_settings()
    if s.ai_provider == "mock":
        return MockProvider()
    if s.ai_provider == "anthropic":
        return AnthropicProvider(s.ai_model, s.ai_api_key, s.ai_base_url, s.ai_timeout_seconds)
    if s.ai_provider == "openai_compatible":
        return OpenAICompatibleProvider(s.ai_model, s.ai_base_url or "https://api.openai.com/v1", s.ai_api_key,
                                        s.ai_timeout_seconds, s.ai_reasoning_effort)
    raise AIProviderError(f"unknown provider {s.ai_provider!r}")
