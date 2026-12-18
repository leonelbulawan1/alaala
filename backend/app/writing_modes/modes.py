"""Component 3 — Writing modes (object-oriented programming).

``WritingMode`` is an abstract base class. ``Verbatim``, ``LightFix`` and
``Review`` are concrete strategies; callers only ever talk to the abstract
interface (``mode.apply(text)``) and the right behaviour is chosen by
polymorphic dispatch. The original text is never modified: every mode
returns a new immutable :class:`WritingResult` that carries it.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar

from app.exceptions import ValidationFailed
from app.functional import pipeline as fp


@dataclass(frozen=True, slots=True)
class Suggestion:
    excerpt: str
    suggestion: str
    explanation: str


@dataclass(frozen=True, slots=True)
class WritingResult:
    mode: str
    original: str
    processed: str
    diff: tuple[fp.DiffOp, ...]
    suggestions: tuple[Suggestion, ...] = ()

    @property
    def changed(self) -> bool:
        return self.original != self.processed

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "original": self.original,
            "processed": self.processed,
            "changed": self.changed,
            "diff": [{"kind": d.kind, "before": d.before, "after": d.after} for d in self.diff],
            "suggestions": [{"excerpt": s.excerpt, "suggestion": s.suggestion,
                             "explanation": s.explanation} for s in self.suggestions],
        }


class WritingMode(ABC):
    """Abstract writing mode."""

    code: ClassVar[str]
    label: ClassVar[str]
    description: ClassVar[str]

    def apply(self, original: str) -> WritingResult:
        """Template method: subclasses provide ``transform``/``suggest``."""
        if not isinstance(original, str):
            raise ValidationFailed("Entry content must be text.")
        processed = self.transform(original)
        return WritingResult(
            mode=self.code,
            original=original,
            processed=processed,
            diff=fp.diff(original, processed),
            suggestions=self.suggest(original, processed),
        )

    @abstractmethod
    def transform(self, original: str) -> str: ...

    def suggest(self, original: str, processed: str) -> tuple[Suggestion, ...]:
        return ()

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.code}>"


class Verbatim(WritingMode):
    code = "verbatim"
    label = "Verbatim"
    description = "Stores exactly what you wrote. No spelling, grammar or punctuation changes."

    def transform(self, original: str) -> str:
        return original


class LightFix(WritingMode):
    code = "light_fix"
    label = "Light Fix"
    description = ("Fixes minor spelling, grammar and punctuation while keeping your words "
                   "and voice.")

    def transform(self, original: str) -> str:
        return fp.correct(fp.normalize(original))


class Review(WritingMode):
    code = "review"
    label = "Review"
    description = ("Produces a reviewed copy with clarity suggestions and explains each "
                   "change. Your original stays untouched.")

    FILLERS: ClassVar[tuple[str, ...]] = ("really", "very", "just", "basically", "actually",
                                         "literally", "kind of", "sort of")
    LONG_SENTENCE_WORDS: ClassVar[int] = 30

    def transform(self, original: str) -> str:
        reviewed = fp.correct(fp.normalize(original))
        reviewed = re.sub(r"\b(very|really) \1\b", r"\1", reviewed, flags=re.IGNORECASE)
        reviewed = re.sub(r"!{2,}", "!", reviewed)
        reviewed = re.sub(r"\?{2,}", "?", reviewed)
        return reviewed

    def suggest(self, original: str, processed: str) -> tuple[Suggestion, ...]:
        out: list[Suggestion] = []
        lightly_fixed = fp.correct(fp.normalize(original))
        if lightly_fixed != fp.normalize(original):
            out.append(Suggestion("(whole entry)", "Spelling, capitalisation and punctuation fixed",
                                  "Minor mechanical corrections; wording was not changed."))
        for sentence in re.split(r"(?<=[.!?])\s+", fp.normalize(original)):
            words = sentence.split()
            if len(words) > self.LONG_SENTENCE_WORDS:
                out.append(Suggestion(" ".join(words[:8]) + "…",
                                      "Consider splitting this sentence",
                                      f"It has {len(words)} words; shorter sentences are easier to read."))
        lowered = original.lower()
        for filler in self.FILLERS:
            count = len(re.findall(rf"\b{filler}\b", lowered))
            if count >= 2:
                out.append(Suggestion(filler, f"Use “{filler}” less often",
                                      f"It appears {count} times and weakens the sentences around it."))
        if re.search(r"\b(very|really) \1\b", lowered):
            out.append(Suggestion("very very / really really", "Removed the repeated intensifier",
                                  "A single intensifier reads more clearly."))
        if re.search(r"[!?]{2,}", original):
            out.append(Suggestion("!! / ??", "Reduced repeated punctuation",
                                  "One mark keeps the emphasis without distraction."))
        return tuple(out)


_MODES: dict[str, type[WritingMode]] = {cls.code: cls for cls in (Verbatim, LightFix, Review)}
WRITING_MODE_CODES: tuple[str, ...] = tuple(_MODES)


def get_writing_mode(code: str) -> WritingMode:
    """Factory used for polymorphic selection."""
    try:
        return _MODES[code]()
    except KeyError:
        raise ValidationFailed(f"Unknown writing mode {code!r}",
                               public_message=f"Unknown writing mode '{code}'.") from None


def describe_modes() -> list[dict]:
    return [{"code": c.code, "label": c.label, "description": c.description} for c in _MODES.values()]
