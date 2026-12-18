"""Component 1 — Protocol and Grant classes (OOP).

These classes *represent* the owner's instructions. They do not decide
access: deciding is the job of the SWI-Prolog engine. Each object knows how
to express itself as a Prolog term (polymorphic ``to_prolog``), which the
policy compiler uses.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date

from app.exceptions import ValidationFailed

LEVELS = ("existence", "summary", "verbatim")


def prolog_quote(value: str) -> str:
    """Quote any text as a Prolog atom."""
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"


class Selector(ABC):
    """Which entries a grant or denial applies to."""

    @abstractmethod
    def to_prolog(self) -> str: ...

    @abstractmethod
    def describe(self) -> str: ...

    def __eq__(self, other: object) -> bool:
        return type(other) is type(self) and other.to_prolog() == self.to_prolog()

    def __hash__(self) -> int:
        return hash(self.to_prolog())


class MentioningSelector(Selector):
    def __init__(self, name: str):
        self.name = name.lower()
    def to_prolog(self) -> str: return f"mentioning({prolog_quote(self.name)})"
    def describe(self) -> str: return f"entries mentioning {self.name}"


class TaggedSelector(Selector):
    def __init__(self, tag: str):
        self.tag = tag.lower()
    def to_prolog(self) -> str: return f"tagged({prolog_quote(self.tag)})"
    def describe(self) -> str: return f'entries tagged "{self.tag}"'


class AboutSelector(Selector):
    def __init__(self, topic: str):
        self.topic = topic.lower()
    def to_prolog(self) -> str: return f"about({prolog_quote(self.topic)})"
    def describe(self) -> str: return f'entries about "{self.topic}"'


class AllEntriesSelector(Selector):
    def to_prolog(self) -> str: return "all"
    def describe(self) -> str: return "all entries"


@dataclass(frozen=True)
class Grant:
    """``allow`` (or, with ``effect='deny'``, an explicit denial)."""

    beneficiary: str
    level: str
    selector: Selector
    effect: str = "allow"

    def __post_init__(self):
        if self.level not in LEVELS:
            raise ValidationFailed(f"bad level {self.level}")
        if self.effect not in ("allow", "deny"):
            raise ValidationFailed(f"bad effect {self.effect}")

    def to_prolog(self) -> str:
        return f"{self.effect}({prolog_quote(self.beneficiary)}, {self.level}, {self.selector.to_prolog()})."

    def describe(self) -> str:
        verb = {"existence": "see that", "summary": "read summaries of", "verbatim": "read the full text of"}[self.level]
        if self.effect == "deny":
            return f"may NOT {verb} {self.selector.describe()}"
        return f"may {verb} {self.selector.describe()}"


@dataclass(frozen=True)
class ReleaseGrant:
    """``release letter "T" to B when date >= D``.

    Semantics: on or after D, B is granted *verbatim* access (which implies
    summary and existence) to the letter titled T. Before D the letter is
    sealed for everyone.
    """

    title: str
    beneficiary: str
    release_date: date

    def to_prolog(self) -> str:
        d = self.release_date
        return (f"release({prolog_quote(self.title)}, {prolog_quote(self.beneficiary)}, "
                f"date({d.year},{d.month},{d.day})).")


class Protocol:
    """All grants and denials for one beneficiary."""

    def __init__(self, beneficiary: str, grants: tuple[Grant, ...] = ()):
        self._beneficiary = beneficiary
        self._grants: tuple[Grant, ...] = ()
        for g in grants:
            self.add(g)

    @property
    def beneficiary(self) -> str:
        return self._beneficiary

    @property
    def grants(self) -> tuple[Grant, ...]:
        return tuple(g for g in self._grants if g.effect == "allow")

    @property
    def denials(self) -> tuple[Grant, ...]:
        return tuple(g for g in self._grants if g.effect == "deny")

    def add(self, grant: Grant) -> None:
        if grant.beneficiary != self._beneficiary:
            raise ValidationFailed("grant belongs to another beneficiary")
        if grant not in self._grants:
            self._grants = self._grants + (grant,)

    def to_prolog(self) -> list[str]:
        return [f"protocol({prolog_quote(self._beneficiary)})."] + [g.to_prolog() for g in self._grants]

    def describe(self) -> list[str]:
        return [g.describe() for g in self._grants]
