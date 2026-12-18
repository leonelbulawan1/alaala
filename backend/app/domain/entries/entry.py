"""Component 1 — Diary model: the Entry hierarchy (object-oriented programming).

* **Abstraction**: ``Entry`` is an abstract base class; it cannot be
  instantiated and declares the operations every entry must provide.
* **Encapsulation**: state lives in name-mangled private attributes exposed
  through read-only properties. There are no setters; the original content
  can never be reassigned. ``__setattr__`` blocks writes after construction.
* **Inheritance**: ``TextEntry`` and ``LetterEntry`` reuse identity, hashing,
  versioning and validation from ``Entry``.
* **Polymorphism**: ``render(level)``, ``prolog_type``, ``describe()`` and
  ``search_text()`` behave differently per subtype; callers never switch on
  the concrete class.
"""

from __future__ import annotations

import re
import uuid
from abc import ABC, abstractmethod
from datetime import date, datetime, timezone
from typing import Any, ClassVar

from app.exceptions import AppendOnlyViolation, ValidationFailed
from app.functional import pipeline as fp

PERMISSION_LEVELS: tuple[str, ...] = ("existence", "summary", "verbatim")
_TAG_RE = re.compile(r"^[a-z0-9][a-z0-9 _\-]{0,39}$")


def _clean_tags(tags) -> tuple[str, ...]:
    cleaned = sorted({str(t).strip().lower() for t in tags or () if str(t).strip()})
    for t in cleaned:
        if not _TAG_RE.match(t):
            raise ValidationFailed(f"Invalid tag {t!r}", public_message=f"Invalid tag '{t}'.")
    return tuple(cleaned)


class Entry(ABC):
    """Abstract diary entry."""

    entry_type: ClassVar[str]
    MAX_TITLE = 200
    MAX_CONTENT = 50_000

    __slots__ = ("_Entry__id", "_Entry__owner_id", "_Entry__title", "_Entry__content",
                 "_Entry__processed", "_Entry__mode", "_Entry__entry_date", "_Entry__created_at",
                 "_Entry__tags", "_Entry__names", "_Entry__topics", "_Entry__supersedes",
                 "_Entry__sequence", "_Entry__previous_hash", "_Entry__hash", "_sealed")

    def __init__(
        self,
        *,
        owner_id: str,
        title: str,
        content: str,
        entry_date: date,
        tags=(),
        processed_content: str | None = None,
        writing_mode: str = "verbatim",
        names=(),
        topics=(),
        entry_id: str | None = None,
        created_at: datetime | None = None,
        supersedes_id: str | None = None,
        sequence: int | None = None,
        previous_hash: str | None = None,
        entry_hash: str | None = None,
    ) -> None:
        object.__setattr__(self, "_sealed", False)
        title = (title or "").strip()
        if not title:
            raise ValidationFailed("title required", public_message="A title is required.")
        if len(title) > self.MAX_TITLE:
            raise ValidationFailed("title too long", public_message="The title is too long.")
        if not isinstance(content, str) or not content.strip():
            raise ValidationFailed("content required", public_message="Entry content cannot be empty.")
        if len(content) > self.MAX_CONTENT:
            raise ValidationFailed("content too long", public_message="The entry is too long.")
        if not isinstance(entry_date, date):
            raise ValidationFailed("entry_date must be a date")
        self.__id = entry_id or f"e_{uuid.uuid4().hex}"
        self.__owner_id = owner_id
        self.__title = title
        self.__content = content
        self.__processed = processed_content if processed_content is not None else content
        self.__mode = writing_mode
        self.__entry_date = entry_date
        self.__created_at = created_at or datetime.now(timezone.utc).replace(microsecond=0)
        self.__tags = _clean_tags(tags)
        self.__names = tuple(sorted({n.lower() for n in names}))
        self.__topics = tuple(sorted({t.lower() for t in topics}))
        self.__supersedes = supersedes_id
        self.__sequence = sequence
        self.__previous_hash = previous_hash
        self.__hash = entry_hash
        self._validate_subtype()
        object.__setattr__(self, "_sealed", True)

    # ---- encapsulation: block mutation after construction ----
    def __setattr__(self, name: str, value: Any) -> None:
        if getattr(self, "_sealed", False):
            raise AppendOnlyViolation(f"Entry attribute {name!r} is read-only")
        object.__setattr__(self, name, value)

    def __delattr__(self, name: str) -> None:
        raise AppendOnlyViolation("Entries cannot be deleted")

    # ---- read-only properties ----
    @property
    def id(self) -> str: return self.__id
    @property
    def owner_id(self) -> str: return self.__owner_id
    @property
    def title(self) -> str: return self.__title
    @property
    def original_content(self) -> str: return self.__content
    @property
    def processed_content(self) -> str: return self.__processed
    @property
    def writing_mode(self) -> str: return self.__mode
    @property
    def entry_date(self) -> date: return self.__entry_date
    @property
    def created_at(self) -> datetime: return self.__created_at
    @property
    def tags(self) -> tuple[str, ...]: return self.__tags
    @property
    def names(self) -> tuple[str, ...]: return self.__names
    @property
    def topics(self) -> tuple[str, ...]: return self.__topics
    @property
    def supersedes_id(self) -> str | None: return self.__supersedes
    @property
    def sequence(self) -> int | None: return self.__sequence
    @property
    def previous_hash(self) -> str | None: return self.__previous_hash
    @property
    def entry_hash(self) -> str | None: return self.__hash

    # ---- shared behaviour ----
    def hash_record(self) -> dict:
        """Fields that participate in the hash chain (see functional.hashing)."""
        return {
            "entry_id": self.id, "owner_id": self.owner_id, "sequence": self.sequence,
            "entry_type": self.entry_type, "title": self.title,
            "entry_date": self.entry_date.isoformat(), "original_content": self.original_content,
            "processed_content": self.processed_content, "writing_mode": self.writing_mode,
            "tags": list(self.tags), "supersedes_id": self.supersedes_id,
            "created_at": self.created_at.isoformat(), "previous_hash": self.previous_hash,
            "entry_hash": self.entry_hash,
        }

    def sealed_copy(self, *, sequence: int, previous_hash: str, entry_hash: str) -> "Entry":
        """Return a new entry with chain metadata (used by the Vault)."""
        return type(self)(**{**self._ctor_kwargs(), "sequence": sequence,
                             "previous_hash": previous_hash, "entry_hash": entry_hash})

    def revise(self, *, content: str, processed_content: str | None = None,
               writing_mode: str | None = None, title: str | None = None) -> "Entry":
        """Corrections never overwrite: they create a new entry that supersedes this one."""
        kwargs = self._ctor_kwargs()
        kwargs.update(content=content, processed_content=processed_content,
                      writing_mode=writing_mode or self.writing_mode,
                      title=title or self.title, entry_id=None, created_at=None,
                      supersedes_id=self.id, sequence=None, previous_hash=None, entry_hash=None)
        return type(self)(**kwargs)

    def _ctor_kwargs(self) -> dict:
        return dict(owner_id=self.owner_id, title=self.title, content=self.original_content,
                    entry_date=self.entry_date, tags=self.tags,
                    processed_content=self.processed_content, writing_mode=self.writing_mode,
                    names=self.names, topics=self.topics, entry_id=self.id,
                    created_at=self.created_at, supersedes_id=self.supersedes_id,
                    sequence=self.sequence, previous_hash=self.previous_hash,
                    entry_hash=self.entry_hash, **self._subtype_kwargs())

    def search_text(self) -> str:
        return f"{self.title}\n{self.processed_content}\n{' '.join(self.tags)}"

    def render(self, level: str, *, pronoun: str = "he") -> dict:
        """Polymorphic rendering according to permission level.

        ``existence`` returns no content at all. Subclasses specialise the
        summary and verbatim shapes.
        """
        if level not in PERMISSION_LEVELS:
            raise ValidationFailed(f"unknown permission level {level!r}")
        if level == "existence":
            return {"level": "existence"}
        if level == "summary":
            return {"level": "summary", "date": self.entry_date.isoformat(),
                    "summary": self.summary(pronoun=pronoun)}
        return {"level": "verbatim", "date": self.entry_date.isoformat(), "title": self.title,
                **self._verbatim_body()}

    def summary(self, *, pronoun: str = "he") -> str:
        return fp.summarize(self.processed_content, pronoun=pronoun, topics=self.topics)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Entry) and other.id == self.id and other.entry_hash == self.entry_hash

    def __hash__(self) -> int:
        return hash((self.id, self.entry_hash))

    def __repr__(self) -> str:  # never leak content into logs
        return f"<{type(self).__name__} {self.id} seq={self.sequence}>"

    # ---- abstract / hook methods ----
    @property
    @abstractmethod
    def prolog_type(self) -> str: ...

    @abstractmethod
    def describe(self) -> str: ...

    @abstractmethod
    def _verbatim_body(self) -> dict: ...

    def _subtype_kwargs(self) -> dict:
        return {}

    def _validate_subtype(self) -> None:
        return None


class TextEntry(Entry):
    """An ordinary daily diary entry."""

    entry_type = "text"
    __slots__ = ()

    @property
    def prolog_type(self) -> str:
        return "text"

    def describe(self) -> str:
        return f"Diary entry from {self.entry_date.isoformat()}"

    def _verbatim_body(self) -> dict:
        return {"content": self.original_content}


class LetterEntry(Entry):
    """A personal letter addressed to someone. Letters are governed by
    ``release`` statements in the legacy policy."""

    entry_type = "letter"
    __slots__ = ("_LetterEntry__recipient",)

    def __init__(self, *, recipient: str, **kwargs) -> None:
        object.__setattr__(self, "_sealed", False)
        object.__setattr__(self, "_LetterEntry__recipient", (recipient or "").strip().lower())
        super().__init__(**kwargs)

    @property
    def recipient(self) -> str:
        return self.__recipient

    @property
    def prolog_type(self) -> str:
        return "letter"

    def describe(self) -> str:
        return f"Letter “{self.title}” addressed to {self.recipient}"

    def _verbatim_body(self) -> dict:
        return {"content": self.original_content, "recipient": self.recipient,
                "kind": "letter"}

    def summary(self, *, pronoun: str = "he") -> str:
        return f"A personal letter. {super().summary(pronoun=pronoun)}"

    def _subtype_kwargs(self) -> dict:
        return {"recipient": self.recipient}

    def _validate_subtype(self) -> None:
        if not self.__recipient:
            raise ValidationFailed("letter recipient required",
                                   public_message="A letter needs a recipient.")


ENTRY_CLASSES: dict[str, type[Entry]] = {"text": TextEntry, "letter": LetterEntry}


def build_entry(entry_type: str, **kwargs) -> Entry:
    try:
        cls = ENTRY_CLASSES[entry_type]
    except KeyError:
        raise ValidationFailed(f"unknown entry type {entry_type!r}",
                               public_message="Unknown entry type.") from None
    if cls is TextEntry:
        kwargs.pop("recipient", None)
    return cls(**kwargs)
