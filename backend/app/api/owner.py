"""Owner-facing API: dashboard, entries, writing modes, beneficiaries, trustee,
policies, vault integrity and security events."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import models as m
from app.database.session import get_db
from app.exceptions import NotFound, PolicyFrozen, ValidationFailed
from app.schemas import (BeneficiaryIn, InviteIn, BeneficiaryLoginIn, EntryIn, OwnerSettingsIn, PolicyIn, PreviewIn, RevisionIn,
                         TrusteeIn)
from app.security.auth import Identity, require_owner, set_password
from app.services import authorization_service as authz
from app.services import email_service, invite_service, policy_service, vault_service
from app.services.common import audit, today
from app.writing_modes.modes import describe_modes

router = APIRouter(prefix="/api", tags=["Owner"])


def _alive(identity: Identity) -> m.Owner:
    owner = identity.owner
    if owner.status == "deceased":
        raise PolicyFrozen("owner deceased", public_message="This vault is frozen. No further changes can be made.")
    return owner


def entry_out(row: m.DiaryEntry, *, full: bool = True) -> dict:
    out = {
        "id": row.id, "sequence": row.sequence, "entry_type": row.entry_type, "title": row.title,
        "entry_date": row.entry_date.isoformat(), "recipient": row.recipient,
        "tags": [t.tag for t in row.tags], "names": [n.name for n in row.names],
        "topics": [t.topic for t in row.topics], "writing_mode": row.writing_mode,
        "supersedes_id": row.supersedes_id, "created_at": row.created_at.isoformat(),
        "entry_hash": row.entry_hash, "previous_hash": row.previous_hash,
    }
    if full:
        out |= {"original_content": row.original_content, "processed_content": row.processed_content,
                "diff": row.diff_json, "suggestions": row.suggestions_json}
    else:
        out["excerpt"] = (row.processed_content[:140] + "…") if len(row.processed_content) > 140 \
            else row.processed_content
    return out


# ------------------------------------------------------------------ dashboard / settings
@router.get("/owner/dashboard")
def dashboard(identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    owner = identity.owner
    current = vault_service.current_rows(db, owner.id)
    all_rows = vault_service.entry_rows(db, owner.id)
    bens = db.query(m.Beneficiary).filter_by(owner_id=owner.id).all()
    policy = authz.active_policy(db, owner.id)
    vr = db.get(m.VaultRecord, owner.id)
    report = vault_service.verify(db, owner.id, record=False)
    return {
        "owner": {"display_name": owner.display_name, "handle": owner.handle, "status": owner.status,
                  "pronoun": owner.pronoun, "default_writing_mode": owner.default_writing_mode},
        "stats": {"entries": len(current), "versions": len(all_rows),
                  "letters": sum(1 for r in current if r.entry_type == "letter"),
                  "beneficiaries": sum(1 for b in bens if b.status == "active"),
                  "by_mode": dict(Counter(r.writing_mode for r in current))},
        "recent_entries": [entry_out(r, full=False) for r in sorted(current, key=lambda r: r.sequence)[-5:][::-1]],
        "beneficiaries": [{"handle": b.handle, "display_name": b.display_name, "status": b.status,
                           "relationship": b.relationship_label} for b in bens],
        "policy": {"active_version": policy.version if policy else None, "frozen": bool(policy and policy.frozen),
                   "updated_at": policy.created_at.isoformat() if policy else None},
        "integrity": {"valid": report.valid, "record_count": len(report.checks),
                      "last_verified_at": vr.last_verified_at.isoformat() if vr and vr.last_verified_at else None},
        "checkin": _checkin_out(db, owner),
        "today": today(db).isoformat(),
    }


def _checkin_out(db: Session, owner: m.Owner) -> dict | None:
    from app.exceptions import AuthorizationUnavailable
    try:
        st = authz.checkin_status(db, owner, today(db))
    except AuthorizationUnavailable:
        return None
    due = owner.last_check_in + timedelta(days=st["interval"]) if owner.last_check_in and st["interval"] else None
    return st | {"last_check_in": owner.last_check_in.isoformat() if owner.last_check_in else None,
                 "due_on": due.isoformat() if due else None}


@router.post("/owner/check-in", tags=["Proof of life"])
def check_in(identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    """The owner confirms they are well. Prolog's checkin_status/4 then reports ok."""
    owner = _alive(identity)
    owner.last_check_in = today(db)
    audit(db, "owner.check_in", owner_id=owner.id, actor=identity.user, outcome="info")
    db.commit()
    return {"checkin": _checkin_out(db, owner)}


@router.patch("/owner/settings")
def update_settings(body: OwnerSettingsIn, identity: Identity = Depends(require_owner),
                    db: Session = Depends(get_db)):
    owner = _alive(identity)
    if body.display_name:
        owner.display_name = body.display_name
    if body.pronoun:
        owner.pronoun = body.pronoun
    if body.default_writing_mode:
        owner.default_writing_mode = body.default_writing_mode
    audit(db, "owner.settings_updated", owner_id=owner.id, actor=identity.user, outcome="allow",
          fields=[k for k, v in body.model_dump().items() if v is not None])
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ writing modes
@router.get("/writing-modes", tags=["Writing modes"])
def writing_modes():
    return describe_modes()


@router.post("/writing-modes/preview", tags=["Writing modes"])
def writing_mode_preview(body: PreviewIn, identity: Identity = Depends(require_owner),
                         db: Session = Depends(get_db)):
    return vault_service.preview(body.content, body.mode, vault_service.known_names(db, identity.owner.id))


# ------------------------------------------------------------------ entries
@router.get("/entries", tags=["Diary entries"])
def list_entries(q: str | None = Query(default=None, max_length=100), entry_type: str | None = None,
                 tag: str | None = None, identity: Identity = Depends(require_owner),
                 db: Session = Depends(get_db)):
    rows = vault_service.current_rows(db, identity.owner.id)
    if entry_type:
        rows = [r for r in rows if r.entry_type == entry_type]
    if tag:
        rows = [r for r in rows if tag.lower() in {t.tag for t in r.tags}]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r.title.lower() or ql in r.processed_content.lower()
                or ql in r.original_content.lower()]
    rows.sort(key=lambda r: (r.entry_date, r.sequence), reverse=True)
    return [entry_out(r, full=False) for r in rows]


@router.post("/entries", status_code=201, tags=["Diary entries"])
def create_entry(body: EntryIn, identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    owner = _alive(identity)
    if body.entry_type == "letter" and not body.recipient:
        raise ValidationFailed("recipient", public_message="Choose who the letter is addressed to.")
    if body.entry_date > date.today() + timedelta(days=1):
        raise ValidationFailed("future date", public_message="An entry cannot be dated in the future.")
    if body.entry_type == "letter" and not db.query(m.Beneficiary).filter_by(owner_id=owner.id,
                                                                            handle=body.recipient).first():
        raise ValidationFailed("recipient", public_message="The recipient must be a registered beneficiary.")
    row = vault_service.create_entry(db, owner, identity.user, entry_type=body.entry_type, title=body.title,
                                     content=body.content, entry_date=body.entry_date, tags=body.tags,
                                     writing_mode=body.writing_mode, recipient=body.recipient)
    return entry_out(row)


@router.get("/entries/{entry_id}", tags=["Diary entries"])
def get_entry(entry_id: str, identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    row = db.get(m.DiaryEntry, entry_id)
    if not row or row.owner_id != identity.owner.id:
        raise NotFound("entry")
    chain = vault_service.history(db, identity.owner.id, entry_id)
    report = vault_service.verify(db, identity.owner.id, record=False)
    return {**entry_out(row),
            "history": [entry_out(r, full=False) | {"original_content": r.original_content} for r in chain],
            "is_current": chain[-1].id == row.id,
            "integrity_ok": row.id in report.trusted_ids}


@router.post("/entries/{entry_id}/revisions", status_code=201, tags=["Diary entries"])
def revise_entry(entry_id: str, body: RevisionIn, identity: Identity = Depends(require_owner),
                 db: Session = Depends(get_db)):
    owner = _alive(identity)
    row = db.get(m.DiaryEntry, entry_id)
    if not row or row.owner_id != owner.id:
        raise NotFound("entry")
    new = vault_service.revise_entry(db, owner, identity.user, entry_id, content=body.content,
                                     writing_mode=body.writing_mode, title=body.title)
    return entry_out(new)


# ------------------------------------------------------------------ beneficiaries & trustee
@router.get("/beneficiaries", tags=["Beneficiaries"])
def list_beneficiaries(identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    owner = identity.owner
    policy = authz.active_policy(db, owner.id)
    protos: dict[str, dict] = {}
    if policy:
        for p in db.query(m.ProtocolRow).filter_by(policy_version_id=policy.id).all():
            protos[p.beneficiary_handle] = {
                "grants": [g.description for g in db.query(m.PermissionGrant).filter_by(protocol_id=p.id)],
                "denials": [d.description for d in db.query(m.ExplicitDenial).filter_by(protocol_id=p.id)]}
        releases = db.query(m.LetterRelease).filter_by(policy_version_id=policy.id).all()
        custody = db.query(m.CustodyRule).filter_by(policy_version_id=policy.id).one_or_none()
    else:
        releases, custody = [], None
    out = []
    for b in db.query(m.Beneficiary).filter_by(owner_id=owner.id).order_by(m.Beneficiary.created_at).all():
        out.append({
            "id": b.id, "handle": b.handle, "display_name": b.display_name, "relationship": b.relationship_label,
            "status": b.status, "has_login": b.user_id is not None,
            "login_email": db.get(m.User, b.user_id).email if b.user_id else None,
            "protocol": protos.get(b.handle),
            "releases": [{"title": r.title, "release_date": r.release_date.isoformat()}
                         for r in releases if r.beneficiary_handle == b.handle],
            "custody_successor": bool(custody and custody.successor_handle == b.handle),
            "invite": None if b.user_id else invite_service.pending(db, b),
        })
    trustee = db.query(m.Trustee).filter_by(owner_id=owner.id).one_or_none()
    return {"beneficiaries": out, "email_configured": email_service.is_configured(),
            "trustee": {"handle": trustee.handle, "display_name": trustee.display_name, "contact": trustee.contact,
                        "unavailable_since": trustee.unavailable_since.isoformat()
                        if trustee.unavailable_since else None} if trustee else None,
            "custody_rule": {"successor": custody.successor_handle, "days": custody.days} if custody else None}


@router.post("/beneficiaries", status_code=201, tags=["Beneficiaries"])
def add_beneficiary(body: BeneficiaryIn, identity: Identity = Depends(require_owner),
                    db: Session = Depends(get_db)):
    owner = _alive(identity)
    if db.query(m.Beneficiary).filter_by(owner_id=owner.id, handle=body.handle).first():
        raise ValidationFailed("dup", public_message="A beneficiary with that handle already exists.")
    user_id = None
    if body.email and db.query(m.User).filter_by(email=body.email.lower()).first():
        raise ValidationFailed("email", public_message="An account with that email already exists.")
    if body.email and body.password:  # owner sets an initial password directly (older flow)
        if db.query(m.User).filter_by(email=body.email.lower()).first():
            raise ValidationFailed("email", public_message="An account with that email already exists.")
        user = m.User(email=body.email.lower(), password_hash="!", role="beneficiary")
        set_password(user, body.password)
        db.add(user)
        db.flush()
        user_id = user.id
    b = m.Beneficiary(owner_id=owner.id, handle=body.handle, display_name=body.display_name,
                      relationship_label=body.relationship, user_id=user_id)
    db.add(b)
    audit(db, "beneficiary.registered", owner_id=owner.id, actor=identity.user, outcome="allow", handle=body.handle)
    db.commit()
    out: dict = {"id": b.id, "handle": b.handle}
    if body.email and not body.password:  # invite by email: they choose their own password
        inv, link = invite_service.create(db, owner, b, body.email, identity.user)
        out["invite"] = {"link": link, "delivery": inv.delivery, "email": inv.email,
                         "expires_at": inv.expires_at.isoformat()}
    return out


@router.post("/beneficiaries/{beneficiary_id}/invite", tags=["Beneficiaries"])
def invite_beneficiary(beneficiary_id: str, body: InviteIn, identity: Identity = Depends(require_owner),
                       db: Session = Depends(get_db)):
    """Send (or re-send) an email invitation. Earlier unused links stop working."""
    owner = _alive(identity)
    b = db.get(m.Beneficiary, beneficiary_id)
    if not b or b.owner_id != owner.id:
        raise NotFound("beneficiary")
    email = body.email or (invite_service.pending(db, b) or {}).get("email")
    if not email:
        raise ValidationFailed("email", public_message="Enter the beneficiary's email address.")
    inv, link = invite_service.create(db, owner, b, email, identity.user)
    return {"link": link, "delivery": inv.delivery, "email": inv.email, "expires_at": inv.expires_at.isoformat()}


@router.post("/beneficiaries/{beneficiary_id}/revoke", tags=["Beneficiaries"])
def revoke_beneficiary(beneficiary_id: str, identity: Identity = Depends(require_owner),
                       db: Session = Depends(get_db)):
    owner = _alive(identity)
    b = db.get(m.Beneficiary, beneficiary_id)
    if not b or b.owner_id != owner.id:
        raise NotFound("beneficiary")
    b.status = "revoked"
    audit(db, "beneficiary.revoked", owner_id=owner.id, actor=identity.user, outcome="info", handle=b.handle)
    db.commit()
    return {"ok": True}


@router.post("/beneficiaries/{beneficiary_id}/reinstate", tags=["Beneficiaries"])
def reinstate_beneficiary(beneficiary_id: str, identity: Identity = Depends(require_owner),
                          db: Session = Depends(get_db)):
    owner = _alive(identity)
    b = db.get(m.Beneficiary, beneficiary_id)
    if not b or b.owner_id != owner.id:
        raise NotFound("beneficiary")
    b.status = "active"
    audit(db, "beneficiary.reinstated", owner_id=owner.id, actor=identity.user, outcome="info", handle=b.handle)
    db.commit()
    return {"ok": True}


@router.post("/beneficiaries/{beneficiary_id}/login", tags=["Beneficiaries"])
def set_beneficiary_login(beneficiary_id: str, body: BeneficiaryLoginIn, identity: Identity = Depends(require_owner),
                          db: Session = Depends(get_db)):
    """Give a beneficiary a login, or reset their password (all their sessions are signed out)."""
    owner = _alive(identity)
    b = db.get(m.Beneficiary, beneficiary_id)
    if not b or b.owner_id != owner.id:
        raise NotFound("beneficiary")
    if b.user_id:
        user = db.get(m.User, b.user_id)
    else:
        if not body.email:
            raise ValidationFailed("email", public_message="Enter an email for the new login.")
        if db.query(m.User).filter_by(email=body.email.lower()).first():
            raise ValidationFailed("email", public_message="An account with that email already exists.")
        user = m.User(email=body.email.lower(), password_hash="!", role="beneficiary")
        db.add(user)
        db.flush()
        b.user_id = user.id
    set_password(user, body.password)
    audit(db, "beneficiary.login_set", owner_id=owner.id, actor=identity.user, outcome="info", handle=b.handle)
    db.commit()
    return {"ok": True, "email": user.email}


@router.put("/trustee", tags=["Beneficiaries"])
def set_trustee(body: TrusteeIn, identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    owner = _alive(identity)
    t = db.query(m.Trustee).filter_by(owner_id=owner.id).one_or_none()
    if t is None:
        t = m.Trustee(owner_id=owner.id, handle=body.handle, display_name=body.display_name)
        db.add(t)
    t.handle, t.display_name, t.contact = body.handle, body.display_name, body.contact
    audit(db, "trustee.set", owner_id=owner.id, actor=identity.user, outcome="info", handle=body.handle)
    db.commit()
    return {"ok": True}


@router.get("/authorization/preview", tags=["Authorization"])
def access_preview(beneficiary: str, identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    """Let the OWNER see what Prolog would grant a beneficiary today (owner's own data)."""
    owner = identity.owner
    access = authz.access_map(db, owner, beneficiary.lower(), today(db))
    rows = {r.id: r for r in vault_service.current_rows(db, owner.id)}
    return {"beneficiary": beneficiary.lower(), "today": today(db).isoformat(),
            "entries": [{"id": eid, "title": rows[eid].title, "entry_date": rows[eid].entry_date.isoformat(),
                         "level": lvl} for eid, lvl in sorted(access.items(), key=lambda kv: rows[kv[0]].entry_date)
                        if eid in rows]}


def _preview_date(db: Session, on: str | None) -> date:
    """A date the OWNER chooses to preview ("time travel"). It changes only this preview,
    never what anyone can actually access."""
    if not on:
        return today(db)
    try:
        d = date.fromisoformat(on)
    except ValueError:
        raise ValidationFailed("on", public_message="Use a date like 2040-05-01.") from None
    if not date(1900, 1, 1) <= d <= date(2200, 12, 31):
        raise ValidationFailed("on", public_message="Choose a date between 1900 and 2200.")
    return d


@router.get("/authorization/matrix", tags=["Authorization"])
def access_matrix(on: str | None = None, identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    """Every beneficiary x every entry, as Prolog decides it on a chosen date (one Prolog query)."""
    owner = identity.owner
    when = _preview_date(db, on)
    cells = authz.access_matrix(db, owner, when)
    rows = sorted(vault_service.current_rows(db, owner.id), key=lambda r: r.entry_date)
    people = db.query(m.Beneficiary).filter_by(owner_id=owner.id, status="active").order_by(m.Beneficiary.created_at).all()
    milestones: list[dict] = []
    policy = authz.active_policy(db, owner.id)
    if policy:
        for r in db.query(m.LetterRelease).filter_by(policy_version_id=policy.id).all():
            milestones.append({"date": r.release_date.isoformat(), "label": f"“{r.title}” opens for {r.beneficiary_handle}"})
            milestones.append({"date": (r.release_date - timedelta(days=1)).isoformat(),
                               "label": f"Day before “{r.title}” opens"})
        rule = db.query(m.CustodyRule).filter_by(policy_version_id=policy.id).one_or_none()
        trustee = db.query(m.Trustee).filter_by(owner_id=owner.id).one_or_none()
        if rule and trustee and trustee.unavailable_since:
            milestones.append({"date": (trustee.unavailable_since + timedelta(days=rule.days)).isoformat(),
                               "label": f"Custody passes to {rule.successor_handle}"})
    return {
        "on": when.isoformat(), "today": today(db).isoformat(),
        "beneficiaries": [{"handle": b.handle, "name": b.display_name, "relationship": b.relationship_label}
                          for b in people],
        "entries": [{"id": r.id, "title": r.title, "entry_date": r.entry_date.isoformat(), "entry_type": r.entry_type}
                    for r in rows],
        "cells": {b.handle: cells.get(b.handle, {}) for b in people},
        "milestones": sorted(milestones, key=lambda x: x["date"]),
        "policy_version": policy.version if policy else None,
    }


@router.post("/policies/impact", tags=["Policy validation"])
def policy_impact(body: PolicyIn, identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    """What-if analysis: compile a DRAFT policy and compare Prolog's decisions with the active
    policy, for every beneficiary and entry, without activating or storing anything."""
    owner = identity.owner
    cp = policy_service.validate(db, owner, body.source)
    when = today(db)
    before = authz.access_matrix(db, owner, when)
    after = authz.access_matrix(db, owner, when, kb=authz.draft_knowledge_base(db, owner, cp.facts))
    rows = {r.id: r for r in vault_service.current_rows(db, owner.id)}
    names = {b.handle: b.display_name for b in db.query(m.Beneficiary).filter_by(owner_id=owner.id).all()}
    rank = {"none": 0, "existence": 1, "summary": 2, "verbatim": 3}
    changes = []
    for b in sorted(set(before) | set(after) | set(policy_service.registered_handles(db, owner.id))):
        for eid in set(before.get(b, {})) | set(after.get(b, {})):
            old, new = before.get(b, {}).get(eid, "none"), after.get(b, {}).get(eid, "none")
            if old != new and eid in rows:
                changes.append({"beneficiary": b, "name": names.get(b, b), "entry_id": eid,
                                "title": rows[eid].title, "entry_date": rows[eid].entry_date.isoformat(),
                                "before": old, "after": new,
                                "direction": "gained" if rank[new] > rank[old] else "lost"})
    changes.sort(key=lambda c: (c["beneficiary"], c["entry_date"]))
    return {"on": when.isoformat(), "changes": changes,
            "gained": sum(c["direction"] == "gained" for c in changes),
            "lost": sum(c["direction"] == "lost" for c in changes),
            "diagnostics": [d.to_dict() for d in policy_service.analyze(db, owner, cp, when)]}


@router.get("/authorization/explain", tags=["Authorization"])
def access_explain(beneficiary: str, entry_id: str, level: str = "summary", on: str | None = None,
                   identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    """Proof trace: WHY Prolog allows or denies a beneficiary one entry at one level."""
    from app.exceptions import NotFound
    if level not in ("existence", "summary", "verbatim"):
        raise ValidationFailed("level", public_message="Level must be existence, summary or verbatim.")
    rows = {r.id: r for r in vault_service.current_rows(db, identity.owner.id)}
    if entry_id not in rows:
        raise NotFound("entry not found")
    out = authz.explain(db, identity.owner, beneficiary.lower(), entry_id, level, _preview_date(db, on))
    return out | {"title": rows[entry_id].title, "entry_date": rows[entry_id].entry_date.isoformat()}


# ------------------------------------------------------------------ policies
def _version_out(v: m.PolicyVersion, *, full: bool = False) -> dict:
    out = {"version": v.version, "status": v.status, "frozen": v.frozen, "source_hash": v.source_hash,
           "created_at": v.created_at.isoformat()}
    if full:
        out |= {"source": v.source, "compiled_facts": v.compiled_facts, "ast": v.ast_json}
    return out


@router.get("/policies", tags=["Policies"])
def get_policies(identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    vs = policy_service.versions(db, identity.owner.id)
    active = next((v for v in vs if v.status == "active"), None)
    statements = []
    if active:
        try:
            statements = policy_service.preview_dict(policy_service.validate(db, identity.owner, active.source))["statements"]
        except Exception:  # pragma: no cover - a beneficiary could have been revoked since
            statements = []
    return {"active": _version_out(active, full=True) | {"statements": statements} if active else None,
            "versions": [_version_out(v) for v in vs],
            "frozen": identity.owner.status == "deceased"}


@router.get("/policies/{version}", tags=["Policies"])
def get_policy_version(version: int, identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    for v in policy_service.versions(db, identity.owner.id):
        if v.version == version:
            return _version_out(v, full=True)
    raise NotFound("policy version")


@router.post("/policies/validate", tags=["Policy validation"])
def validate_policy(body: PolicyIn, identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    cp = policy_service.validate(db, identity.owner, body.source)
    return policy_service.preview_dict(cp, policy_service.analyze(db, identity.owner, cp, today(db)))


@router.post("/policies/activate", status_code=201, tags=["Policies"])
def activate_policy(body: PolicyIn, identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    v = policy_service.activate(db, identity.owner, identity.user, body.source)
    return _version_out(v, full=True)


# ------------------------------------------------------------------ vault & security
@router.get("/vault/status", tags=["Vault integrity"])
def vault_status(identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    owner = identity.owner
    report = vault_service.verify(db, owner.id, record=False)
    vr = db.get(m.VaultRecord, owner.id)
    policy = authz.active_policy(db, owner.id)
    return {"report": report.to_dict(),
            "vault": {"head_hash": vr.head_hash if vr else None, "entry_count": vr.entry_count if vr else 0,
                      "last_verified_at": vr.last_verified_at.isoformat() if vr and vr.last_verified_at else None,
                      "last_verification_ok": vr.last_verification_ok if vr else None},
            "chain": [{"sequence": c.sequence, "hash_ok": c.hash_ok, "link_ok": c.link_ok} for c in report.checks],
            "policy": {"version": policy.version if policy else None, "frozen": bool(policy and policy.frozen)},
            "owner_status": owner.status,
            "prolog": authz.engine().status().__dict__}


@router.post("/vault/verify", tags=["Vault integrity"])
def vault_verify(identity: Identity = Depends(require_owner), db: Session = Depends(get_db)):
    return vault_service.verify(db, identity.owner.id, identity.user).to_dict()


@router.get("/security/events", tags=["Security events"])
def security_events(limit: int = Query(default=50, le=200), identity: Identity = Depends(require_owner),
                    db: Session = Depends(get_db)):
    rows = (db.query(m.AuditEvent).filter_by(owner_id=identity.owner.id)
            .order_by(m.AuditEvent.id.desc()).limit(limit).all())
    return [{"id": r.id, "event_type": r.event_type, "outcome": r.outcome, "detail": r.detail,
             "created_at": r.created_at.isoformat()} for r in rows]
