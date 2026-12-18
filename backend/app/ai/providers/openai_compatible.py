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
import logging

import httpx

from app.ai.providers.base import LLMProvider, ModelTurn, ToolCall
from app.exceptions import AIProviderError

logger = logging.getLogger("alaala.ai")


class OpenAICompatibleProvider(LLMProvider):
    name = "openai_compatible"
    is_real_model = True

    #: Status codes that mean "this model is busy or unavailable right now" -> try the next model.
    TRANSIENT = (404, 408, 429, 500, 502, 503, 504)

    def __init__(self, model: str, base_url: str, api_key: str, timeout: float = 30.0,
                 reasoning_effort: str = "", client: httpx.Client | None = None):
        # ALAALA_AI_MODEL may list backups, e.g. "gemini-3.7-flash,gemini-3.6-flash".
        self.models = [m.strip() for m in (model or "").split(",") if m.strip()]
        if not self.models:
            raise AIProviderError("ALAALA_AI_MODEL is not set")
        self.model = self.models[0]
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.timeout = timeout
        self.reasoning_effort = reasoning_effort
        self._client = client

    def _payload(self, model: str, messages: list[dict], tools: list[dict]) -> dict:
        payload: dict = {"model": model, "messages": messages, "temperature": 0}
        if tools:  # some providers (e.g. Gemini) reject an empty tools list
            payload["tools"] = [{"type": "function", "function": t} for t in tools]
            payload["tool_choice"] = "auto"
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        return payload

    def complete(self, messages: list[dict], tools: list[dict]) -> ModelTurn:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        client = self._client or httpx.Client(timeout=self.timeout)
        msg = None
        last_error = "no model answered"
        try:
            # Try the model that last worked first, then the others in order.
            order = [self.model] + [m for m in self.models if m != self.model]
            for model in order:
                for attempt in range(2):
                    try:
                        resp = client.post(f"{self.base_url}/chat/completions",
                                           json=self._payload(model, messages, tools), headers=headers)
                    except httpx.TimeoutException:
                        last_error = f"{model}: timeout"
                        break  # a slow model will likely stay slow; move on
                    except httpx.HTTPError as exc:
                        raise AIProviderError(f"provider request failed: {type(exc).__name__}") from exc
                    if resp.status_code in self.TRANSIENT:
                        last_error = f"{model}: HTTP {resp.status_code}"
                        if resp.status_code in (429, 503) and attempt == 0:
                            import time
                            time.sleep(0.8)
                            continue
                        break
                    if resp.status_code >= 400:  # 400/401/403: bad request or key; other models won't help
                        raise AIProviderError(f"provider request failed: HTTPStatusError {resp.status_code}")
                    try:
                        msg = resp.json()["choices"][0]["message"]
                    except (KeyError, IndexError, ValueError, TypeError) as exc:
                        raise AIProviderError(f"provider returned an unexpected response from {model}") from exc
                    self.model = model  # stick with the model that works for the rest of this answer
                    break
                if msg is not None:
                    break
                logger.warning("AI model unavailable (%s); trying next model", last_error)
        finally:
            if self._client is None:
                client.close()
        if msg is None:
            raise AIProviderError(f"provider request failed: {last_error}")
        calls = []
        for tc in msg.get("tool_calls") or []:
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"__invalid__": True}
            calls.append(ToolCall(id=tc.get("id") or f"call_{len(calls) + 1}", name=tc["function"]["name"],
                                  arguments=args, extra=tc.get("extra_content")))
        return ModelTurn(msg.get("content"), tuple(calls))
