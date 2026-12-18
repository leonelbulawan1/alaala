"""Deterministic MOCK provider for development and automated tests.

This is NOT a language model. It is a small rule-based planner that drives
the same restricted tool interface a real model would use, so the whole
authorization → retrieval → citation pipeline can be exercised without
network access or API keys. The UI and API label it as a mock.
"""

from __future__ import annotations

import json
import re

from app.ai.prompts.system_prompt import NEUTRAL_RESPONSE
from app.ai.providers.base import LLMProvider, ModelTurn, ToolCall

_EXISTENCE_RE = re.compile(
    r"\b(write|wrote|written|mention|mentioned|mentions|talk|talked)\b.*\b(me|my name|about me)\b"
    r"|\b(about|mention|mentions|mentioned)\s+me\b",
    re.IGNORECASE,
)
_LETTER_RE = re.compile(r"\bletters?\b", re.IGNORECASE)


def _fmt_date(iso: str) -> str:
    from datetime import date
    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B %Y')}"


class MockProvider(LLMProvider):
    name = "mock"
    model = "deterministic-rule-planner"
    is_real_model = False

    def __init__(self) -> None:
        self._counter = 0

    def _call(self, name: str, **arguments) -> ToolCall:
        self._counter += 1
        return ToolCall(id=f"call_{self._counter}", name=name, arguments=arguments)

    def complete(self, messages: list[dict], tools: list[dict]) -> ModelTurn:
        question = next(m["content"] for m in reversed(messages) if m["role"] == "user")
        results = [(m["name"], json.loads(m["content"])) for m in messages if m["role"] == "tool"]

        # ---- step 1: plan the first tool call
        if not results:
            if _EXISTENCE_RE.search(question) and not _LETTER_RE.search(question):
                return ModelTurn(None, (self._call("count_entries_mentioning", person="me"),))
            if _LETTER_RE.search(question):
                return ModelTurn(None, (self._call("search_authorized_entries", query=question, kind="letter"),))
            return ModelTurn(None, (self._call("search_authorized_entries", query=question),))

        last_name, last = results[-1]

        # ---- step 2: after a search, retrieve at the permitted level
        if last_name == "search_authorized_entries":
            hits = last.get("results", [])
            if not hits:
                return ModelTurn(NEUTRAL_RESPONSE)
            calls = []
            for hit in hits[:5]:
                tool = "get_entry_content" if hit["level"] == "verbatim" else "get_entry_summary"
                calls.append(self._call(tool, ref=hit["ref"]))
            return ModelTurn(None, tuple(calls))

        # ---- step 3: compose the final answer from tool output only
        counts = [r for n, r in results if n == "count_entries_mentioning"]
        if counts:
            c = counts[-1]
            if c.get("error") or not c.get("count"):
                return ModelTurn(NEUTRAL_RESPONSE)
            n = c["count"]
            noun = "entry" if n == 1 else "entries"
            verb = "is" if n == 1 else "are"
            return ModelTurn(f"Yes. There {verb} {n} diary {noun} that mention you. Your access lets me "
                             f"confirm that they exist, but I can't share what they say.")

        contents = [r for n, r in results if n == "get_entry_content" and r.get("content")]
        summaries = [r for n, r in results if n == "get_entry_summary" and r.get("summary")]
        if not contents and not summaries:
            return ModelTurn(NEUTRAL_RESPONSE)
        parts: list[str] = []
        if contents:
            for c in contents:
                kind = "letter" if c.get("entry_type") == "letter" else "entry"
                parts.append(f"Here is the {kind} “{c['title']}” from {_fmt_date(c['date'])}, "
                             f"shown exactly as written [{c['ref']}].")
        if summaries:
            parts.append("Here is what I can share. These are summaries, not exact quotations:")
            for s in summaries:
                parts.append(f"• {_fmt_date(s['date'])} [{s['ref']}]: {s['summary']}")
        return ModelTurn("\n".join(parts))
