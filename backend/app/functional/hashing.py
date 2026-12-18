"""Hash chaining for diary records (pure functions + immutable reports).

Each record's hash = SHA-256 over a *canonical* JSON serialisation
(sorted keys, no insignificant whitespace, UTF-8, NFC strings, sorted tag
lists) of the fields that define the record, including the previous
record's hash. Changing any field of any record, re-ordering records, or
removing a record breaks verification.

Limitations (documented in docs/DESIGN_REPORT.md): an attacker with full
database write access can recompute the *entire* chain. Hash chaining
detects tampering relative to a trusted head hash (we keep one in the vault
table and in audit events); it is not a substitute for off-site anchoring
or digital signatures.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from app.exceptions import TamperDetected

GENESIS_HASH = "0" * 64
HASHED_FIELDS: tuple[str, ...] = (
    "entry_id", "owner_id", "sequence", "entry_type", "title", "entry_date",
    "original_content", "processed_content", "writing_mode", "tags",
    "supersedes_id", "created_at", "previous_hash",
)


def _canon(value: Any) -> Any:
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, (list, tuple, set, frozenset)):
        items = [_canon(v) for v in value]
        return sorted(items) if isinstance(value, (set, frozenset)) else items
    if isinstance(value, Mapping):
        return {k: _canon(v) for k, v in value.items()}
    return value


def canonical_payload(record: Mapping[str, Any]) -> bytes:
    data = {k: _canon(record.get(k)) for k in HASHED_FIELDS}
    data["tags"] = sorted(data["tags"] or [])
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compute_hash(record: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_payload(record)).hexdigest()


@dataclass(frozen=True, slots=True)
class RecordCheck:
    entry_id: str
    sequence: int
    hash_ok: bool
    link_ok: bool

    @property
    def ok(self) -> bool:
        return self.hash_ok and self.link_ok


@dataclass(frozen=True, slots=True)
class ChainReport:
    checks: tuple[RecordCheck, ...]
    head_hash: str
    expected_head: str | None = None

    @property
    def tampered(self) -> tuple[str, ...]:
        return tuple(c.entry_id for c in self.checks if not c.hash_ok)

    @property
    def broken_links(self) -> tuple[str, ...]:
        return tuple(c.entry_id for c in self.checks if not c.link_ok)

    @property
    def head_ok(self) -> bool:
        return self.expected_head is None or self.expected_head == self.head_hash

    @property
    def valid(self) -> bool:
        return all(c.ok for c in self.checks) and self.head_ok

    @property
    def trusted_ids(self) -> frozenset[str]:
        """Records that verify *and* whose whole prefix verifies."""
        trusted: list[str] = []
        for c in self.checks:
            if not c.ok:
                break
            trusted.append(c.entry_id)
        return frozenset(trusted)

    def to_dict(self) -> dict:
        return {
            "valid": self.valid,
            "record_count": len(self.checks),
            "verified_count": len(self.trusted_ids),
            "tampered_sequences": [c.sequence for c in self.checks if not c.hash_ok],
            "broken_link_sequences": [c.sequence for c in self.checks if not c.link_ok],
            "head_hash": self.head_hash,
            "head_matches_vault": self.head_ok,
        }


def verify_chain(records: Sequence[Mapping[str, Any]], expected_head: str | None = None) -> ChainReport:
    """Verify records ordered by ``sequence``. Each record must carry the
    stored ``entry_hash`` and ``previous_hash``. Pure: returns a report."""
    checks: list[RecordCheck] = []
    previous = GENESIS_HASH
    for index, rec in enumerate(records):
        hash_ok = compute_hash(rec) == rec.get("entry_hash")
        link_ok = rec.get("previous_hash") == previous and rec.get("sequence") == index + 1
        checks.append(RecordCheck(str(rec.get("entry_id")), int(rec.get("sequence") or 0), hash_ok, link_ok))
        previous = rec.get("entry_hash") or ""
    head = records[-1].get("entry_hash") if records else GENESIS_HASH
    return ChainReport(tuple(checks), head, expected_head)


def assert_chain_valid(records: Sequence[Mapping[str, Any]], expected_head: str | None = None) -> ChainReport:
    report = verify_chain(records, expected_head)
    if not report.valid:
        raise TamperDetected(
            f"chain invalid: tampered={report.tampered} broken={report.broken_links} head_ok={report.head_ok}",
            report=report,
        )
    return report


def chain(records: Iterable[Mapping[str, Any]]) -> tuple[dict, ...]:
    """Pure helper: link a sequence of unhashed records into a valid chain."""
    out: list[dict] = []
    previous = GENESIS_HASH
    for index, rec in enumerate(records):
        linked = {**rec, "sequence": index + 1, "previous_hash": previous}
        linked["entry_hash"] = compute_hash(linked)
        previous = linked["entry_hash"]
        out.append(linked)
    return tuple(out)
