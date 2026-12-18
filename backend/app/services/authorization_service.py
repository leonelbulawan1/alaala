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
        last_checkin=owner.last_check_in,
    )


def facts_for(db: Session, owner: m.Owner) -> str:
    """Snapshot of every Prolog fact for one owner (compiled policy + runtime metadata)."""
    return build_knowledge_base(db, owner).all_facts()


def access_map(db: Session, owner: m.Owner, beneficiary_handle: str, today: date,
               facts: str | None = None) -> dict[str, str]:
    """{entry_id: highest permitted level} for one beneficiary, decided by Prolog."""
    return engine().access_map(facts if facts is not None else facts_for(db, owner), beneficiary_handle, today)


def access_matrix(db: Session, owner: m.Owner, on: date, kb: KnowledgeBase | None = None) -> dict[str, dict[str, str]]:
    """Prolog's decision for every beneficiary x entry on a given date (owner preview only)."""
    kb = kb or build_knowledge_base(db, owner)
    return engine().access_matrix(kb.all_facts(), on)


def draft_knowledge_base(db: Session, owner: m.Owner, draft_facts: str) -> KnowledgeBase:
    """The current knowledge base with a DRAFT policy in place of the active one (nothing is stored)."""
    from dataclasses import replace
    return replace(build_knowledge_base(db, owner), policy_facts=draft_facts, policy_frozen=False)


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


def custodian(db: Session, owner: m.Owner, today: date, kb: KnowledgeBase | None = None) -> str:
    kb = kb or build_knowledge_base(db, owner)
    return engine().custodian(kb.all_facts(), today)


def checkin_status(db: Session, owner: m.Owner, today: date, kb: KnowledgeBase | None = None) -> dict:
    """Proof-of-life status, decided by Prolog's checkin_status/4."""
    kb = kb or build_knowledge_base(db, owner)
    return engine().checkin(kb.all_facts(), today)


def may_manage_custody(db: Session, owner: m.Owner, person: str, operation: str, today: date) -> bool:
    if operation not in CUSTODY_OPERATIONS:
        return False
    kb = build_knowledge_base(db, owner)
    return engine().may_manage_custody(kb.all_facts(), person, operation, today)


# ------------------------------------------------------------------ explanations
_STEP_TEXT = {
    ("registered", True): "is a registered beneficiary",
    ("registered", False): "is not a registered beneficiary",
    ("has_protocol", True): "has a protocol or a letter release in the policy",
    ("has_protocol", False): "has no protocol in the policy, so deny by default applies",
    ("integrity", True): "the entry passed the hash-chain integrity check",
    ("integrity", False): "the entry failed the integrity check, so it is never released",
    ("grant", True): "this rule grants the access",
    ("grant_too_low", False): "this rule applies, but only at a lower level",
    ("release", True): "the letter's release date has arrived",
    ("release_pending", False): "the letter is released to this person, but not yet",
    ("no_grant", False): "no rule grants this, so the answer is no (deny by default)",
    ("denied", False): "a \"may not\" rule matches, and a denial always beats a grant",
    ("sealed", False): "the letter is sealed until its release date",
}


def explain(db: Session, owner: m.Owner, beneficiary_handle: str, entry_id: str, level: str,
            today: date) -> dict:  # ``today`` may be a simulated preview date chosen by the owner
    """Why Prolog allows or denies one beneficiary one entry at one level.

    The steps and the decision come from Prolog's explain/6; Python only adds the
    text of the policy line each rule was compiled from."""
    kb = build_knowledge_base(db, owner)
    policy = active_policy(db, owner.id)
    facts = kb.all_facts()
    if policy and "policy_line(" not in (policy.compiled_facts or ""):
        from app.policy_language.compiler.compiler import provenance_facts
        facts += provenance_facts(policy.source, kb.beneficiaries)
    steps, allowed = engine().explain(facts, beneficiary_handle, entry_id, level, today)
    source_lines = (policy.source.splitlines() if policy else [])
    for st in steps:
        st["meaning"] = _STEP_TEXT.get((st["step"], st["ok"]), st["step"])
        ln = st["line"]
        st["source"] = source_lines[ln - 1].strip() if 0 < ln <= len(source_lines) else None
    return {"beneficiary": beneficiary_handle, "entry_id": entry_id, "level": level,
            "today": today.isoformat(), "decision": "allow" if allowed else "deny", "steps": steps,
            "policy_version": policy.version if policy else None}
