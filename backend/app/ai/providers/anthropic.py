"""Real language-model provider: Anthropic Claude (Messages API with tool use).

Configured only through backend environment variables:
  ALAALA_AI_PROVIDER=anthropic
  ALAALA_AI_API_KEY=<secret>                (never sent to the browser)
  ALAALA_AI_MODEL=claude-sonnet-5-5         (any Claude model id)
  ALAALA_AI_BASE_URL=https://api.anthropic.com  (optional)

Internally Alaala keeps the conversation in the OpenAI-style format used by
the orchestrator; this class converts it to Anthropic's format and back.
"""

from __future__ import annotations

import json
import time

import httpx

from app.ai.providers.base import LLMProvider, ModelTurn, ToolCall
from app.exceptions import AIProviderError

ANTHROPIC_VERSION = "2023-06-01"
RETRY_STATUS = {429, 500, 502, 503, 504, 529}


def to_anthropic(messages: list[dict]) -> tuple[str, list[dict]]:
    """Convert OpenAI-style messages to (system, anthropic_messages)."""
    system_parts: list[str] = []
    out: list[dict] = []
    pending_results: list[dict] = []

    def flush_results() -> None:
        if pending_results:
            out.append({"role": "user", "content": list(pending_results)})
            pending_results.clear()

    for msg in messages:
        role = msg["role"]
        if role == "system":
            system_parts.append(msg["content"])
        elif role == "tool":
            pending_results.append({"type": "tool_result", "tool_use_id": msg["tool_call_id"],
                                    "content": msg["content"]})
        elif role == "assistant":
            flush_results()
            blocks: list[dict] = []
            if msg.get("content"):
                blocks.append({"type": "text", "text": msg["content"]})
            for tc in msg.get("tool_calls") or []:
                try:
                    args = json.loads(tc["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    args = {}
                blocks.append({"type": "tool_use", "id": tc["id"], "name": tc["function"]["name"], "input": args})
            out.append({"role": "assistant", "content": blocks or [{"type": "text", "text": ""}]})
        else:  # user
            flush_results()
            out.append({"role": "user", "content": msg["content"]})
    flush_results()
    return "\n\n".join(system_parts), out


def tools_to_anthropic(tools: list[dict]) -> list[dict]:
    return [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools]


def from_anthropic(data: dict) -> ModelTurn:
    texts: list[str] = []
    calls: list[ToolCall] = []
    for block in data.get("content") or []:
        if block.get("type") == "text":
            texts.append(block.get("text", ""))
        elif block.get("type") == "tool_use":
            args = block.get("input")
            calls.append(ToolCall(id=block.get("id", ""), name=block.get("name", ""),
                                  arguments=args if isinstance(args, dict) else {"__invalid__": True}))
    text = "".join(texts).strip() or None
    return ModelTurn(text, tuple(calls))


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    is_real_model = True

    def __init__(self, model: str, api_key: str, base_url: str = "", timeout: float = 30.0,
                 max_tokens: int = 1024, client: httpx.Client | None = None):
        if not api_key:
            raise AIProviderError("ALAALA_AI_API_KEY is not set")
        self.model = model or "claude-sonnet-5-5"
        self._api_key = api_key
        self.base_url = (base_url or "https://api.anthropic.com").rstrip("/")
        self.timeout = timeout
        self.max_tokens = max_tokens
        self._client = client

    def _post(self, payload: dict) -> dict:
        headers = {"x-api-key": self._api_key, "anthropic-version": ANTHROPIC_VERSION,
                   "content-type": "application/json"}
        client = self._client or httpx.Client(timeout=self.timeout)
        try:
            for attempt in range(3):
                try:
                    resp = client.post(f"{self.base_url}/v1/messages", json=payload, headers=headers)
                except httpx.HTTPError as exc:
                    if attempt == 2:
                        raise AIProviderError(f"network error: {type(exc).__name__}") from exc
                    time.sleep(0.5 * (attempt + 1))
                    continue
                if resp.status_code in RETRY_STATUS and attempt < 2:
                    time.sleep(float(resp.headers.get("retry-after", 0.5 * (attempt + 1))))
                    continue
                if resp.status_code >= 400:
                    raise AIProviderError(f"anthropic http {resp.status_code}")
                return resp.json()
        finally:
            if self._client is None:
                client.close()
        raise AIProviderError("anthropic: retries exhausted")  # pragma: no cover

    def complete(self, messages: list[dict], tools: list[dict]) -> ModelTurn:
        system, msgs = to_anthropic(messages)
        payload: dict = {"model": self.model, "max_tokens": self.max_tokens, "temperature": 0,
                         "system": system, "messages": msgs}
        if tools:
            payload["tools"] = tools_to_anthropic(tools)
        try:
            return from_anthropic(self._post(payload))
        except (KeyError, TypeError, ValueError) as exc:
            raise AIProviderError(f"unexpected anthropic response: {type(exc).__name__}") from exc
