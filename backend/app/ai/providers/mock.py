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
    r"\b(write|wrote|written|mention|mentioned|mentions|talk|talked|say|said)\b.*\b(me|my name)\b"
    r"|\b(about|mention|mentions|mentioned)\s+me\b|\bam i (in|mentioned)\b",
    re.IGNORECASE,
)
_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2}|21\d{2})\b")
_FOLLOW_UP_RE = re.compile(r"^\s*(tell me more|more|and|what else|go on|continue|why|how so)\b", re.IGNORECASE)


def split_context(content: str) -> tuple[str, list[str]]:
    """Return (current question, earlier questions) from the orchestrator's user message."""
    if "Current question:" not in content:
        return content, []
    head, current = content.rsplit("Current question:", 1)
    earlier = [ln[2:].strip() for ln in head.splitlines() if ln.startswith("- ")]
    return current.strip(), earlier
_LETTER_RE = re.compile(r"\bletters?\b", re.IGNORECASE)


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
        question, earlier = split_context(next(m["content"] for m in reversed(messages) if m["role"] == "user"))
        results = [(m["name"], json.loads(m["content"])) for m in messages if m["role"] == "tool"]

        # ---- step 1: plan the first tool call
        if not results:
            if _EXISTENCE_RE.search(question) and not _LETTER_RE.search(question):
                return ModelTurn(None, (self._call("count_entries_mentioning", person="me"),))
            query = question
            if earlier and (_FOLLOW_UP_RE.search(question) or len(question.split()) <= 4):
                query = f"{earlier[-1]} {question}"  # follow-up: reuse the previous question's subject
            if _LETTER_RE.search(question):
                return ModelTurn(None, (self._call("search_authorized_entries", query=query, kind="letter"),))
            args = {"query": query}
            year = _YEAR_RE.search(question)
            if year:
                args["year"] = int(year.group(1))
            return ModelTurn(None, (self._call("search_authorized_entries", **args),))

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
                parts.append(f"Here is the {kind} “{c['title']}”, shown exactly as written [{c['ref']}].")
        if summaries:
            parts.append("Here is what I can share. These are summaries, not exact quotations:")
            for s in summaries:
                parts.append(f"• {s['summary']} [{s['ref']}]")
        return ModelTurn("\n".join(parts))
