"""Vault service: persistence bridge between the domain Vault and the database.

Write path for a new entry
  1. polymorphic writing mode (Component 3) produces the processed text
  2. functional pipeline (Component 2) extracts names/topics and diffs
  3. domain objects (Component 1) build the Entry and the Vault appends it,
     computing the hash chain
  4. the sealed entry is inserted as a NEW row (never an UPDATE)
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.database import models as m
from app.domain.entries.entry import Entry, LetterEntry, build_entry
from app.domain.vault.vault import Vault
from app.exceptions import NotFound, TamperDetected, ValidationFailed
from app.functional import pipeline as fp
from app.functional.hashing import ChainReport, verify_chain
from app.services.common import audit
from app.writing_modes.modes import get_writing_mode


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def row_to_entry(row: m.DiaryEntry) -> Entry:
    kwargs = dict(
        owner_id=row.owner_id, title=row.title, content=row.original_content, entry_date=row.entry_date,
        tags=[t.tag for t in row.tags], processed_content=row.processed_content,
        writing_mode=row.writing_mode, names=[n.name for n in row.names],
        topics=[t.topic for t in row.topics], entry_id=row.id, created_at=_aware(row.created_at),
        supersedes_id=row.supersedes_id, sequence=row.sequence, previous_hash=row.previous_hash,
        entry_hash=row.entry_hash,
    )
    if row.entry_type == "letter":
        return LetterEntry(recipient=row.recipient or "", **kwargs)
    return build_entry(row.entry_type, **kwargs)


def entry_rows(db: Session, owner_id: str) -> list[m.DiaryEntry]:
    return db.query(m.DiaryEntry).filter_by(owner_id=owner_id).order_by(m.DiaryEntry.sequence).all()


def load_vault(db: Session, owner_id: str) -> Vault:
    return Vault(owner_id, tuple(row_to_entry(r) for r in entry_rows(db, owner_id)))


def known_names(db: Session, owner_id: str) -> tuple[str, ...]:
    names: set[str] = set()
    for b in db.query(m.Beneficiary).filter_by(owner_id=owner_id).all():
        names.add(b.handle)
        names.add(b.display_name.split()[0].lower())
    return tuple(sorted(names))


def preview(text: str, mode: str, names: tuple[str, ...] = ()) -> dict:
    """Run writing mode + pipeline without storing anything."""
    result = get_writing_mode(mode).apply(text)
    extraction = fp.extract(fp.normalize(text), names)
    return {**result.to_dict(), "names": list(extraction.names), "topics": list(extraction.topics),
            "diff_summary": dict(fp.diff_summary(result.diff))}


def _persist(db: Session, sealed: Entry, suggestions: list[dict], diff_ops: list[dict]) -> m.DiaryEntry:
    row = m.DiaryEntry(
        id=sealed.id, owner_id=sealed.owner_id, sequence=sealed.sequence, entry_type=sealed.entry_type,
        title=sealed.title, entry_date=sealed.entry_date,
        recipient=sealed.recipient if isinstance(sealed, LetterEntry) else None,
        original_content=sealed.original_content, processed_content=sealed.processed_content,
        writing_mode=sealed.writing_mode, diff_json=diff_ops, suggestions_json=suggestions,
        supersedes_id=sealed.supersedes_id, previous_hash=sealed.previous_hash,
        entry_hash=sealed.entry_hash, created_at=sealed.created_at,
    )
    db.add(row)
    db.flush()
    db.add_all([m.EntryTag(entry_id=sealed.id, tag=t) for t in sealed.tags])
    db.add_all([m.EntryName(entry_id=sealed.id, name=n) for n in sealed.names])
    db.add_all([m.EntryTopic(entry_id=sealed.id, topic=t) for t in sealed.topics])
    vr = db.get(m.VaultRecord, sealed.owner_id)
    if vr is None:
        vr = m.VaultRecord(owner_id=sealed.owner_id, head_hash=sealed.entry_hash, entry_count=0)
        db.add(vr)
    vr.head_hash = sealed.entry_hash
    vr.entry_count = sealed.sequence
    return row


def _assert_vault_trusted(db: Session, owner_id: str) -> None:
    report = verify(db, owner_id, record=False)
    if not report.valid:
        raise TamperDetected("refusing to append to a tampered chain", report=report)


def _with_retry(fn):
    """Two concurrent appends can race for the same sequence number; the unique
    constraint rejects one, which is then retried once on the new chain head."""
    from functools import wraps

    from sqlalchemy.exc import IntegrityError

    @wraps(fn)
    def wrapper(db: Session, *args, **kwargs):
        for attempt in range(2):
            try:
                return fn(db, *args, **kwargs)
            except IntegrityError:
                db.rollback()
                if attempt == 1:
                    from app.exceptions import AlaalaError
                    raise AlaalaError("concurrent append", public_message="Another change was saved at the same "
                                      "moment. Please try again.") from None
    return wrapper


@_with_retry
def create_entry(db: Session, owner: m.Owner, actor: m.User, *, entry_type: str, title: str, content: str,
                 entry_date: date, tags: list[str], writing_mode: str | None = None,
                 recipient: str | None = None) -> m.DiaryEntry:
    mode = get_writing_mode(writing_mode or owner.default_writing_mode)
    _assert_vault_trusted(db, owner.id)
    vault = load_vault(db, owner.id)
    result = mode.apply(content)
    extraction = fp.extract(fp.normalize(content), known_names(db, owner.id))
    kwargs = dict(owner_id=owner.id, title=title, content=content, entry_date=entry_date, tags=tags,
                  processed_content=result.processed, writing_mode=mode.code,
                  names=extraction.names, topics=extraction.topics)
    if entry_type == "letter":
        if not recipient:
            raise ValidationFailed("recipient", public_message="A letter needs a recipient.")
        kwargs["recipient"] = recipient
    entry = build_entry(entry_type, **kwargs)
    sealed = vault.append(entry)
    row = _persist(db, sealed, result.to_dict()["suggestions"], result.to_dict()["diff"])
    audit(db, "entry.appended", owner_id=owner.id, actor=actor, sequence=sealed.sequence,
          entry_type=entry_type, writing_mode=mode.code)
    db.commit()
    return row


@_with_retry
def revise_entry(db: Session, owner: m.Owner, actor: m.User, entry_id: str, *, content: str,
                 writing_mode: str | None = None, title: str | None = None) -> m.DiaryEntry:
    _assert_vault_trusted(db, owner.id)
    vault = load_vault(db, owner.id)
    try:
        previous = vault.get(entry_id)
    except KeyError:
        raise NotFound("entry") from None
    mode = get_writing_mode(writing_mode or previous.writing_mode)
    result = mode.apply(content)
    extraction = fp.extract(fp.normalize(content), known_names(db, owner.id))
    revised = previous.revise(content=content, processed_content=result.processed, writing_mode=mode.code,
                              title=title)
    # refresh extracted metadata for the new version
    revised = type(revised)(**{**revised._ctor_kwargs(), "names": extraction.names,
                               "topics": extraction.topics})
    sealed = vault.append(revised)
    row = _persist(db, sealed, result.to_dict()["suggestions"], result.to_dict()["diff"])
    audit(db, "entry.revised", owner_id=owner.id, actor=actor, sequence=sealed.sequence,
          supersedes_sequence=previous.sequence)
    db.commit()
    return row


def verify(db: Session, owner_id: str, actor: m.User | None = None, *, record: bool = True) -> ChainReport:
    rows = entry_rows(db, owner_id)
    vr = db.get(m.VaultRecord, owner_id)
    records = [row_to_entry_safe(r) for r in rows]
    report = verify_chain(records, vr.head_hash if vr else None)
    if record:
        if vr:
            vr.last_verified_at = datetime.now(timezone.utc)
            vr.last_verification_ok = report.valid
        audit(db, "vault.verified", owner_id=owner_id, actor=actor,
              outcome="info" if report.valid else "error", **report.to_dict())
        db.commit()
    return report


def row_to_entry_safe(row: m.DiaryEntry) -> dict:
    """Hash record straight from the row (works even if a tampered row would
    fail domain validation, e.g. emptied content)."""
    return {
        "entry_id": row.id, "owner_id": row.owner_id, "sequence": row.sequence,
        "entry_type": row.entry_type, "title": row.title, "entry_date": row.entry_date.isoformat(),
        "original_content": row.original_content, "processed_content": row.processed_content,
        "writing_mode": row.writing_mode, "tags": sorted(t.tag for t in row.tags),
        "supersedes_id": row.supersedes_id, "created_at": _aware(row.created_at).isoformat(),
        "previous_hash": row.previous_hash, "entry_hash": row.entry_hash,
    }


def current_rows(db: Session, owner_id: str) -> list[m.DiaryEntry]:
    rows = entry_rows(db, owner_id)
    superseded = {r.supersedes_id for r in rows if r.supersedes_id}
    return [r for r in rows if r.id not in superseded]


def history(db: Session, owner_id: str, entry_id: str) -> list[m.DiaryEntry]:
    rows = {r.id: r for r in entry_rows(db, owner_id)}
    if entry_id not in rows:
        raise NotFound("entry")
    children = {r.supersedes_id: r for r in rows.values() if r.supersedes_id}
    root = rows[entry_id]
    while root.supersedes_id and root.supersedes_id in rows:
        root = rows[root.supersedes_id]
    chain = [root]
    while chain[-1].id in children:
        chain.append(children[chain[-1].id])
    return chain
