"""Real language-model provider for any OpenAI-compatible Chat Completions API
(OpenAI, Azure OpenAI, OpenRouter, Groq, Together, a local Ollama/vLLM server...).

Configured only through environment variables (backend side):
  ALAALA_AI_PROVIDER=openai_compatible
  ALAALA_AI_MODEL=<model name>
  ALAALA_AI_BASE_URL=<https://.../v1>
  ALAALA_AI_API_KEY=<secret>

The API key never reaches the frontend.
"""

from __future__ import annotations

import json

import httpx

from app.ai.providers.base import LLMProvider, ModelTurn, ToolCall
from app.exceptions import AIProviderError


class OpenAICompatibleProvider(LLMProvider):
    name = "openai_compatible"
    is_real_model = True

    def __init__(self, model: str, base_url: str, api_key: str, timeout: float = 30.0):
        if not model:
            raise AIProviderError("ALAALA_AI_MODEL is not set")
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.timeout = timeout

    def complete(self, messages: list[dict], tools: list[dict]) -> ModelTurn:
        payload = {
            "model": self.model,
            "messages": messages,
            "tools": [{"type": "function", "function": t} for t in tools],
            "tool_choice": "auto",
            "temperature": 0,
        }
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        try:
            resp = httpx.post(f"{self.base_url}/chat/completions", json=payload, headers=headers,
                              timeout=self.timeout)
            resp.raise_for_status()
            msg = resp.json()["choices"][0]["message"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise AIProviderError(f"provider request failed: {type(exc).__name__}") from exc
        calls = []
        for tc in msg.get("tool_calls") or []:
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"__invalid__": True}
            calls.append(ToolCall(id=tc.get("id", ""), name=tc["function"]["name"], arguments=args))
        return ModelTurn(msg.get("content"), tuple(calls))
