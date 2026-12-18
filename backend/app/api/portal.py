"""Beneficiary portal and AI assistant API.

Every endpoint asks Prolog first. Responses never include metadata of
entries the beneficiary is not permitted to know about. A denied or
non-existent entry returns the same 404 so the endpoint is not an oracle.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.ai.orchestration import assistant
from app.ai.prompts.system_prompt import NEUTRAL_RESPONSE
from app.core.config import get_settings
from app.database import models as m
from app.database.session import get_db
from app.exceptions import AccessDenied, NotFound
from app.schemas import QuestionIn
from app.security.auth import Identity, client_key, limiter, require_beneficiary
from app.services import authorization_service as authz
from app.services.common import audit, today
from app.services.vault_service import row_to_entry

router = APIRouter(prefix="/api", tags=["Beneficiary portal"])


def _owner(db: Session, identity: Identity) -> m.Owner:
    return db.get(m.Owner, identity.beneficiary.owner_id)


@router.get("/portal/overview")
def overview(identity: Identity = Depends(require_beneficiary), db: Session = Depends(get_db)):
    owner = _owner(db, identity)
    access = authz.access_map(db, owner, identity.beneficiary.handle, today(db))
    levels = list(access.values())
    custodian = authz.custodian(db, owner, today(db))
    return {
        "beneficiary": {"display_name": identity.beneficiary.display_name, "handle": identity.beneficiary.handle},
        "owner": {"display_name": owner.display_name, "status": owner.status, "pronoun": owner.pronoun},
        "access": {"existence": levels.count("existence"), "summary": levels.count("summary"),
                   "verbatim": levels.count("verbatim")},
        "is_custodian": custodian == identity.beneficiary.handle,
        "today": today(db).isoformat(),
        "ai": {"provider": get_settings().ai_provider},
    }


@router.get("/portal/memories")
def memories(identity: Identity = Depends(require_beneficiary), db: Session = Depends(get_db)):
    """Entries readable at summary or verbatim level, rendered polymorphically."""
    owner = _owner(db, identity)
    access = authz.access_map(db, owner, identity.beneficiary.handle, today(db))
    readable = [eid for eid, lvl in access.items() if lvl in ("summary", "verbatim")]
    rows = db.query(m.DiaryEntry).filter(m.DiaryEntry.id.in_(readable)).all() if readable else []
    out = []
    for r in sorted(rows, key=lambda r: r.entry_date, reverse=True):
        e = row_to_entry(r)
        out.append({"id": r.id, "entry_type": r.entry_type, **e.render(access[r.id], pronoun=owner.pronoun)})
    audit(db, "portal.memories_viewed", owner_id=owner.id, actor=identity.user, outcome="allow", count=len(out))
    db.commit()
    return {"memories": out, "existence_only_count": sum(1 for v in access.values() if v == "existence")}


@router.get("/portal/letters")
def letters(identity: Identity = Depends(require_beneficiary), db: Session = Depends(get_db)):
    owner = _owner(db, identity)
    access = authz.access_map(db, owner, identity.beneficiary.handle, today(db))
    ids = [eid for eid, lvl in access.items() if lvl == "verbatim"]
    rows = db.query(m.DiaryEntry).filter(m.DiaryEntry.id.in_(ids), m.DiaryEntry.entry_type == "letter").all() if ids else []
    return [{"id": r.id, **row_to_entry(r).render("verbatim")} for r in sorted(rows, key=lambda r: r.entry_date)]


@router.get("/portal/entries/{entry_id}")
def portal_entry(entry_id: str, identity: Identity = Depends(require_beneficiary), db: Session = Depends(get_db)):
    owner = _owner(db, identity)
    access = authz.access_map(db, owner, identity.beneficiary.handle, today(db))
    level = access.get(entry_id)
    if level in (None, "existence"):
        audit(db, "portal.direct_access_denied", owner_id=owner.id, actor=identity.user, outcome="deny")
        db.commit()
        raise NotFound("entry", public_message=NEUTRAL_RESPONSE)
    authz.require(db, owner, identity.beneficiary.handle, entry_id, level, today(db), identity.user)
    row = db.get(m.DiaryEntry, entry_id)
    return {"id": entry_id, "entry_type": row.entry_type, **row_to_entry(row).render(level, pronoun=owner.pronoun)}


@router.post("/assistant/ask", tags=["AI assistant"])
def ask(body: QuestionIn, request: Request, identity: Identity = Depends(require_beneficiary),
        db: Session = Depends(get_db)):
    limiter.check(client_key(request, f"ask:{identity.user.id}"), get_settings().ask_rate_limit_per_minute)
    owner = _owner(db, identity)
    session = (db.query(m.AISession).filter_by(user_id=identity.user.id).order_by(m.AISession.created_at.desc())
               .first())
    if session is None:
        session = m.AISession(user_id=identity.user.id, owner_id=owner.id, provider=get_settings().ai_provider)
        db.add(session)
        db.flush()
    db.add(m.AIMessage(session_id=session.id, role="user", content=body.question))
    db.commit()
    answer = assistant.ask(db, owner, identity.beneficiary, identity.user, body.question, today(db))
    db.add(m.AIMessage(session_id=session.id, role="assistant", content=answer.answer, response_kind=answer.kind,
                       citations=answer.citations, grounded=answer.grounded))
    db.commit()
    return answer.to_dict()


@router.get("/assistant/history", tags=["AI assistant"])
def history(identity: Identity = Depends(require_beneficiary), db: Session = Depends(get_db)):
    session = (db.query(m.AISession).filter_by(user_id=identity.user.id).order_by(m.AISession.created_at.desc())
               .first())
    if not session:
        return []
    msgs = db.query(m.AIMessage).filter_by(session_id=session.id).order_by(m.AIMessage.id).all()
    return [{"role": x.role, "content": x.content, "kind": x.response_kind, "citations": x.citations,
             "grounded": x.grounded, "created_at": x.created_at.isoformat()} for x in msgs]


@router.get("/custody/status", tags=["Custody"])
def custody_status(identity: Identity = Depends(require_beneficiary), db: Session = Depends(get_db)):
    """Custody operations only (no diary content). Prolog decides who the custodian is."""
    owner = _owner(db, identity)
    if not authz.may_manage_custody(db, owner, identity.beneficiary.handle, "view_vault_status", today(db)):
        raise AccessDenied("not custodian", public_message="You are not the custodian of this vault.")
    from app.services import vault_service
    report = vault_service.verify(db, owner.id, identity.user)
    policy = authz.active_policy(db, owner.id)
    return {"custodian": identity.beneficiary.handle, "vault": report.to_dict(),
            "policy": {"version": policy.version if policy else None, "frozen": bool(policy and policy.frozen)}}
