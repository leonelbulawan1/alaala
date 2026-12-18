"""Runtime fact generation for the Prolog knowledge base.

Turns database state (entries' metadata, beneficiaries, owner status,
trustee) into Prolog facts. Only *metadata* is written — never entry
content. The entry content is not needed to decide access.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

from app.authorization.prolog_engine import prolog_date
from app.domain.protocols.protocol import prolog_quote as q


@dataclass(frozen=True)
class EntryMeta:
    id: str
    entry_type: str
    entry_date: date
    title: str
    tags: tuple[str, ...] = ()
    mentions: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()


@dataclass(frozen=True)
class KnowledgeBase:
    owner_handle: str
    deceased: bool
    policy_frozen: bool
    beneficiaries: tuple[str, ...]
    entries: tuple[EntryMeta, ...]
    trusted_entry_ids: frozenset[str]
    trustee: str | None = None
    trustee_unavailable_since: date | None = None
    policy_facts: str = ""
    last_checkin: date | None = None
    extra: tuple[str, ...] = field(default_factory=tuple)

    def runtime_facts(self) -> str:
        lines = ["% Runtime facts generated from the database (metadata only)."]
        lines.append(f"owner({q(self.owner_handle)}).")
        lines.append(f"owner_status({'deceased' if self.deceased else 'alive'}).")
        if self.policy_frozen:
            lines.append("policy_frozen.")
        for b in self.beneficiaries:
            lines.append(f"beneficiary({q(b)}).")
        for e in self.entries:
            lines.append(f"entry({q(e.id)}, {e.entry_type}, {prolog_date(e.entry_date)}).")
            lines.append(f"entry_title({q(e.id)}, {q(e.title)}).")
            lines.extend(f"entry_tag({q(e.id)}, {q(t)})." for t in e.tags)
            lines.extend(f"entry_mentions({q(e.id)}, {q(n)})." for n in e.mentions)
            lines.extend(f"entry_topic({q(e.id)}, {q(t)})." for t in e.topics)
            if e.id in self.trusted_entry_ids:
                lines.append(f"integrity_ok({q(e.id)}).")
        if self.last_checkin:
            lines.append(f"last_checkin({prolog_date(self.last_checkin)}).")
        if self.trustee:
            lines.append(f"trustee({q(self.trustee)}).")
            if self.trustee_unavailable_since:
                lines.append(f"trustee_unavailable_since({q(self.trustee)}, "
                             f"{prolog_date(self.trustee_unavailable_since)}).")
        lines.extend(self.extra)
        return "\n".join(lines) + "\n"

    def all_facts(self) -> str:
        return self.policy_facts + "\n" + self.runtime_facts()


def entry_types_ok(entries: Iterable[EntryMeta]) -> bool:
    return all(e.entry_type in ("text", "letter") for e in entries)
