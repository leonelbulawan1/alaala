"""Component 1 — the Vault (OOP), an append-only, hash-chained entry store.

The Vault is an in-memory aggregate. The persistence layer
(``app.database.repository``) loads entries into a Vault, appends through
it, and stores the sealed result, so the chaining rules live in one place.
"""

from __future__ import annotations

from typing import Iterator

from app.domain.entries.entry import Entry
from app.exceptions import AppendOnlyViolation, ValidationFailed
from app.functional.hashing import GENESIS_HASH, ChainReport, assert_chain_valid, compute_hash, verify_chain


class Vault:
    def __init__(self, owner_id: str, entries: tuple[Entry, ...] = ()):
        self._owner_id = owner_id
        self._entries: tuple[Entry, ...] = tuple(sorted(entries, key=lambda e: e.sequence or 0))

    # ---- read side ----
    @property
    def owner_id(self) -> str:
        return self._owner_id

    @property
    def head_hash(self) -> str:
        return self._entries[-1].entry_hash if self._entries else GENESIS_HASH

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[Entry]:
        return iter(self._entries)

    def get(self, entry_id: str) -> Entry:
        for e in self._entries:
            if e.id == entry_id:
                return e
        raise KeyError(entry_id)

    def current_entries(self) -> tuple[Entry, ...]:
        """Latest version of every entry (superseded versions stay in history)."""
        superseded = {e.supersedes_id for e in self._entries if e.supersedes_id}
        return tuple(e for e in self._entries if e.id not in superseded)

    def history(self, entry_id: str) -> tuple[Entry, ...]:
        """All versions in the revision chain that contains ``entry_id`` (oldest first)."""
        by_id = {e.id: e for e in self._entries}
        children = {e.supersedes_id: e for e in self._entries if e.supersedes_id}
        root = by_id[entry_id]
        while root.supersedes_id and root.supersedes_id in by_id:
            root = by_id[root.supersedes_id]
        chain = [root]
        while chain[-1].id in children:
            chain.append(children[chain[-1].id])
        return tuple(chain)

    # ---- write side: append only ----
    def append(self, entry: Entry) -> Entry:
        if entry.owner_id != self._owner_id:
            raise ValidationFailed("entry belongs to another owner")
        if entry.sequence is not None or entry.entry_hash is not None:
            raise AppendOnlyViolation("entry already sealed")
        if entry.supersedes_id:
            current_ids = {e.id for e in self.current_entries()}
            if entry.supersedes_id not in current_ids:
                raise AppendOnlyViolation("can only supersede the latest version of an entry")
        sequence = len(self._entries) + 1
        provisional = entry.sealed_copy(sequence=sequence, previous_hash=self.head_hash, entry_hash="")
        record = provisional.hash_record()
        sealed = entry.sealed_copy(sequence=sequence, previous_hash=self.head_hash,
                                   entry_hash=compute_hash(record))
        self._entries = self._entries + (sealed,)
        return sealed

    def update(self, *_args, **_kwargs):
        raise AppendOnlyViolation("Vault does not support update; append a revision instead")

    def delete(self, *_args, **_kwargs):
        raise AppendOnlyViolation("Vault does not support delete")

    # ---- integrity ----
    def records(self) -> list[dict]:
        return [e.hash_record() for e in self._entries]

    def verify(self, expected_head: str | None = None) -> ChainReport:
        return verify_chain(self.records(), expected_head)

    def assert_valid(self, expected_head: str | None = None) -> ChainReport:
        return assert_chain_valid(self.records(), expected_head)
