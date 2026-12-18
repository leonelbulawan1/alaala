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

    def __init__(self, model: str, base_url: str, api_key: str, timeout: float = 30.0,
                 reasoning_effort: str = "", client: httpx.Client | None = None):
        if not model:
            raise AIProviderError("ALAALA_AI_MODEL is not set")
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.timeout = timeout
        self.reasoning_effort = reasoning_effort
        self._client = client

    def complete(self, messages: list[dict], tools: list[dict]) -> ModelTurn:
        payload: dict = {"model": self.model, "messages": messages, "temperature": 0}
        if tools:  # some providers (e.g. Gemini) reject an empty tools list
            payload["tools"] = [{"type": "function", "function": t} for t in tools]
            payload["tool_choice"] = "auto"
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        client = self._client or httpx.Client(timeout=self.timeout)
        try:
            msg = None
            for attempt in range(3):
                resp = client.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                    import time
                    time.sleep(0.6 * (attempt + 1))
                    continue
                resp.raise_for_status()
                msg = resp.json()["choices"][0]["message"]
                break
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", "")
            raise AIProviderError(f"provider request failed: {type(exc).__name__} {status}".strip()) from exc
        finally:
            if self._client is None:
                client.close()
        if msg is None:
            raise AIProviderError("provider request failed: retries exhausted")
        calls = []
        for tc in msg.get("tool_calls") or []:
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"__invalid__": True}
            calls.append(ToolCall(id=tc.get("id") or f"call_{len(calls) + 1}", name=tc["function"]["name"],
                                  arguments=args, extra=tc.get("extra_content")))
        return ModelTurn(msg.get("content"), tuple(calls))
