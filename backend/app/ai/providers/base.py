"""Component 6 — AI model abstraction.

Messages use the widely supported OpenAI chat format:
  {"role": "system"|"user"|"assistant"|"tool", "content": ..., "tool_calls": [...], "tool_call_id": ...}
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass(frozen=True)
class ModelTurn:
    text: str | None
    tool_calls: tuple[ToolCall, ...] = field(default_factory=tuple)


class LLMProvider(ABC):
    name: str = "abstract"
    model: str = ""
    is_real_model: bool = False

    @abstractmethod
    def complete(self, messages: list[dict], tools: list[dict]) -> ModelTurn:
        """Return either tool calls or final text. Raise AIProviderError on failure."""

    def describe(self) -> dict:
        return {"provider": self.name, "model": self.model, "is_real_model": self.is_real_model}
