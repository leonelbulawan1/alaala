"""Component 1 — Owner, Beneficiary and Trustee classes (OOP)."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from datetime import date, datetime, timezone
from typing import Iterable

from app.exceptions import AmbiguousName, PolicyFrozen, ValidationFailed

HANDLE_RE = re.compile(r"^[a-z][a-z0-9_]{1,39}$")


def validate_handle(handle: str) -> str:
    h = (handle or "").strip().lower()
    if not HANDLE_RE.match(h):
        raise ValidationFailed(
            f"invalid handle {handle!r}",
            public_message="Handles must start with a letter and use only lowercase letters, "
                           "digits and underscores (2–40 characters).",
        )
    return h


class Person(ABC):
    """Abstract person known to the vault."""

    def __init__(self, display_name: str) -> None:
        name = (display_name or "").strip()
        if not name:
            raise ValidationFailed("name required", public_message="A name is required.")
        self._display_name = name

    @property
    def display_name(self) -> str:
        return self._display_name

    @property
    def first_name(self) -> str:
        return self._display_name.split()[0].lower()

    @abstractmethod
    def role(self) -> str: ...


class Owner(Person):
    """The diary owner. Owns the vault and the legacy policy."""

    PRONOUNS = ("he", "she", "they")

    def __init__(self, owner_id: str, display_name: str, *, pronoun: str = "he",
                 default_writing_mode: str = "light_fix", deceased_at: datetime | None = None):
        super().__init__(display_name)
        if pronoun not in self.PRONOUNS:
            raise ValidationFailed("bad pronoun")
        self._id = owner_id
        self._pronoun = pronoun
        self._default_mode = default_writing_mode
        self._deceased_at = deceased_at

    @property
    def id(self) -> str: return self._id
    @property
    def pronoun(self) -> str: return self._pronoun
    @property
    def default_writing_mode(self) -> str: return self._default_mode
    @property
    def is_deceased(self) -> bool: return self._deceased_at is not None
    @property
    def deceased_at(self) -> datetime | None: return self._deceased_at

    def role(self) -> str:
        return "owner"

    def set_default_writing_mode(self, mode: str) -> None:
        self.ensure_can_modify_policy()
        from app.writing_modes.modes import get_writing_mode
        self._default_mode = get_writing_mode(mode).code

    def ensure_can_modify_policy(self) -> None:
        """Domain guard (the authoritative check is Prolog's may_modify_policy/1)."""
        if self.is_deceased:
            raise PolicyFrozen("owner deceased; policy frozen")

    def trigger_death(self, when: datetime | None = None) -> None:
        if self.is_deceased:
            return
        self._deceased_at = when or datetime.now(timezone.utc)


class Beneficiary(Person):
    """A registered person who may receive access under the owner's protocol."""

    STATUSES = ("active", "revoked")

    def __init__(self, handle: str, display_name: str, *, relationship: str = "",
                 status: str = "active", user_id: str | None = None):
        super().__init__(display_name)
        self._handle = validate_handle(handle)
        self._relationship = relationship.strip()
        if status not in self.STATUSES:
            raise ValidationFailed("bad status")
        self._status = status
        self._user_id = user_id

    @property
    def handle(self) -> str: return self._handle
    @property
    def relationship(self) -> str: return self._relationship
    @property
    def status(self) -> str: return self._status
    @property
    def user_id(self) -> str | None: return self._user_id
    @property
    def is_registered(self) -> bool: return self._status == "active"

    def role(self) -> str:
        return "beneficiary"

    def revoke(self) -> None:
        self._status = "revoked"

    def aliases(self) -> tuple[str, ...]:
        return tuple(sorted({self.handle, self.first_name}))


class Trustee(Person):
    """The person responsible for the vault after death. Unavailability is
    recorded as a start date; Prolog decides when custody transfers."""

    def __init__(self, handle: str, display_name: str, *, unavailable_since: date | None = None):
        super().__init__(display_name)
        self._handle = validate_handle(handle)
        self._unavailable_since = unavailable_since

    @property
    def handle(self) -> str: return self._handle
    @property
    def unavailable_since(self) -> date | None: return self._unavailable_since

    def role(self) -> str:
        return "trustee"

    def mark_unavailable(self, since: date) -> None:
        self._unavailable_since = since

    def mark_available(self) -> None:
        self._unavailable_since = None


def resolve_person(name: str, people: Iterable[Beneficiary]) -> Beneficiary:
    """Resolve a handle or first name to exactly one beneficiary.

    Exact handle match wins. Otherwise a first-name match must be unique,
    else :class:`AmbiguousName` is raised — we never guess.
    """
    key = (name or "").strip().lower()
    people = list(people)
    by_handle = [p for p in people if p.handle == key]
    if by_handle:
        return by_handle[0]
    by_name = [p for p in people if key in (p.first_name, p.display_name.lower())]
    if len(by_name) > 1:
        raise AmbiguousName(name, [p.handle for p in by_name])
    if not by_name:
        raise ValidationFailed(f"unknown person {name!r}", public_message=f"No registered person named '{name}'.")
    return by_name[0]
