"""Authorization service: assembles the Prolog knowledge base from the
database and asks SWI-Prolog for decisions. Python never decides access;
it only orchestrates and fails closed on any error.
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app.authorization.facts import EntryMeta, KnowledgeBase
from app.authorization.prolog_engine import PrologEngine
from app.core.config import get_settings
from app.database import models as m
from app.exceptions import AccessDenied, AuthorizationUnavailable
from app.services import vault_service
from app.services.common import audit

CUSTODY_OPERATIONS = ("verify_integrity", "view_vault_status", "view_policy_status")

_engine: PrologEngine | None = None


def engine() -> PrologEngine:
    global _engine
    s = get_settings()
    if _engine is None:
        _engine = PrologEngine(s.swipl, s.prolog_timeout_seconds)
    return _engine


def set_engine(e: PrologEngine | None) -> None:
    """Test hook (e.g. simulate a missing Prolog runtime)."""
    global _engine
    _engine = e


def active_policy(db: Session, owner_id: str) -> m.PolicyVersion | None:
    prog = db.query(m.PolicyProgram).filter_by(owner_id=owner_id).one_or_none()
    if not prog:
        return None
    return (db.query(m.PolicyVersion).filter_by(program_id=prog.id, status="active")
            .order_by(m.PolicyVersion.version.desc()).first())


def _mention_handles(names: list[str], beneficiaries: list[m.Beneficiary]) -> tuple[str, ...]:
    """Map extracted names to beneficiary handles. A first name shared by
    several beneficiaries is ambiguous and is NOT mapped (no guessing)."""
    out = set(names)
    by_first: dict[str, list[str]] = {}
    for b in beneficiaries:
        by_first.setdefault(b.display_name.split()[0].lower(), []).append(b.handle)
    for n in names:
        handles = by_first.get(n, [])
        if len(handles) == 1:
            out.add(handles[0])
    return tuple(sorted(out))


def build_knowledge_base(db: Session, owner: m.Owner) -> KnowledgeBase:
    beneficiaries = db.query(m.Beneficiary).filter_by(owner_id=owner.id).all()
    report = vault_service.verify(db, owner.id, record=False)
    # If the trusted head does not match, nothing is released (fail closed).
    trusted = report.trusted_ids if report.head_ok else frozenset()
    entries = tuple(
        EntryMeta(
            id=r.id, entry_type=r.entry_type, entry_date=r.entry_date, title=r.title,
            tags=tuple(t.tag for t in r.tags),
            mentions=_mention_handles([n.name for n in r.names], beneficiaries),
            topics=tuple(t.topic for t in r.topics),
        )
        for r in vault_service.current_rows(db, owner.id)
    )
    policy = active_policy(db, owner.id)
    trustee = db.query(m.Trustee).filter_by(owner_id=owner.id).one_or_none()
    return KnowledgeBase(
        owner_handle=owner.handle,
        deceased=owner.status == "deceased",
        policy_frozen=bool(policy and policy.frozen),
        beneficiaries=tuple(b.handle for b in beneficiaries if b.status == "active"),
        entries=entries,
        trusted_entry_ids=trusted,
        trustee=trustee.handle if trustee else None,
        trustee_unavailable_since=trustee.unavailable_since if trustee else None,
        policy_facts=policy.compiled_facts if policy else "",
    )


def facts_for(db: Session, owner: m.Owner) -> str:
    """Snapshot of every Prolog fact for one owner (compiled policy + runtime metadata)."""
    return build_knowledge_base(db, owner).all_facts()


def access_map(db: Session, owner: m.Owner, beneficiary_handle: str, today: date,
               facts: str | None = None) -> dict[str, str]:
    """{entry_id: highest permitted level} for one beneficiary, decided by Prolog."""
    return engine().access_map(facts if facts is not None else facts_for(db, owner), beneficiary_handle, today)


def require(db: Session, owner: m.Owner, beneficiary_handle: str, entry_id: str, level: str,
            today: date, actor: m.User | None = None, facts: str | None = None) -> None:
    """Raise AccessDenied unless Prolog proves the permission. ``facts`` lets one
    request reuse a single consistent snapshot instead of rebuilding it."""
    try:
        ok = engine().permitted(facts if facts is not None else facts_for(db, owner),
                                beneficiary_handle, entry_id, level, today)
    except AuthorizationUnavailable:
        audit(db, "authorization.unavailable", owner_id=owner.id, actor=actor, outcome="error")
        db.commit()
        raise
    if not ok:
        raise AccessDenied(f"{beneficiary_handle} lacks {level} on {entry_id}")


def may_modify_policy(db: Session, owner: m.Owner) -> bool:
    kb = build_knowledge_base(db, owner)
    return engine().may_modify_policy(kb.all_facts(), owner.handle)


def custodian(db: Session, owner: m.Owner, today: date) -> str:
    kb = build_knowledge_base(db, owner)
    return engine().custodian(kb.all_facts(), today)


def may_manage_custody(db: Session, owner: m.Owner, person: str, operation: str, today: date) -> bool:
    if operation not in CUSTODY_OPERATIONS:
        return False
    kb = build_knowledge_base(db, owner)
    return engine().may_manage_custody(kb.all_facts(), person, operation, today)
