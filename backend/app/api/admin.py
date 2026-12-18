"""Administrator endpoints.

Operations (always available to admins): record a verified death (freezes the
policy), record trustee unavailability (custody is then decided by Prolog).

Testing tools (only when simulation is enabled — off by default in
production): simulated date, tamper demonstration.

Recording a death here is an administrative act in this application; it is
not legal proof of death.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database import models as m
from app.database.session import get_db
from app.exceptions import NotFound, ValidationFailed
from app.schemas import DeathTriggerIn, SimulatedDateIn, TamperIn, TrusteeUnavailableIn
from app.security.auth import Forbidden, Identity, require_admin
from app.services import authorization_service as authz
from app.services import policy_service
from app.services.common import SIMULATED_DATE_KEY, audit, today

router = APIRouter(prefix="/api/admin", tags=["Simulation (admin)"])
DEATH_CONFIRMATION = "CONFIRM DEATH TRIGGER"


def _sim_enabled() -> None:
    if not get_settings().simulation_enabled:
        raise Forbidden("simulation disabled", public_message="Simulation tools are disabled.")


def _owner(db: Session, handle: str) -> m.Owner:
    owner = db.query(m.Owner).filter_by(handle=handle).one_or_none()
    if not owner:
        raise NotFound("owner")
    return owner


@router.get("/overview")
def overview(identity: Identity = Depends(require_admin), db: Session = Depends(get_db)):
    owners = []
    for o in db.query(m.Owner).all():
        t = db.query(m.Trustee).filter_by(owner_id=o.id).one_or_none()
        policy = authz.active_policy(db, o.id)
        try:  # one knowledge base, two Prolog questions
            kb = authz.build_knowledge_base(db, o)
            custodian = authz.custodian(db, o, today(db), kb=kb)
            checkin = authz.checkin_status(db, o, today(db), kb=kb)
        except Exception:
            custodian, checkin = "unavailable", None
        owners.append({"handle": o.handle, "display_name": o.display_name, "status": o.status,
                       "policy_version": policy.version if policy else None,
                       "policy_frozen": bool(policy and policy.frozen),
                       "trustee": t.handle if t else None,
                       "trustee_unavailable_since": t.unavailable_since.isoformat() if t and t.unavailable_since else None,
                       "custodian": custodian, "checkin": checkin,
                       "last_check_in": o.last_check_in.isoformat() if o.last_check_in else None})
    return {"today": today(db).isoformat(), "simulation_enabled": get_settings().simulation_enabled,
            "owners": owners, "death_confirmation_phrase": DEATH_CONFIRMATION}


@router.post("/death-trigger")
def death_trigger(body: DeathTriggerIn, identity: Identity = Depends(require_admin), db: Session = Depends(get_db)):
    if body.confirmation != DEATH_CONFIRMATION:
        raise ValidationFailed("confirmation", public_message=f"Type exactly: {DEATH_CONFIRMATION}")
    owner = _owner(db, body.owner_handle)
    policy = policy_service.trigger_death(db, owner, identity.user)
    return {"owner_status": owner.status, "frozen_policy_version": policy.version if policy else None}


@router.put("/simulated-date")
def simulated_date(body: SimulatedDateIn, identity: Identity = Depends(require_admin), db: Session = Depends(get_db)):
    _sim_enabled()
    row = db.get(m.SystemSetting, SIMULATED_DATE_KEY)
    if body.date is None:
        if row:
            db.delete(row)
    else:
        if row is None:
            row = m.SystemSetting(key=SIMULATED_DATE_KEY, value=body.date.isoformat())
            db.add(row)
        row.value = body.date.isoformat()
    audit(db, "simulation.date_set", actor=identity.user, outcome="info",
          date=body.date.isoformat() if body.date else None)
    db.commit()
    return {"today": today(db).isoformat()}


@router.put("/trustee-unavailable")
def trustee_unavailable(body: TrusteeUnavailableIn, identity: Identity = Depends(require_admin),
                        db: Session = Depends(get_db)):
    owner = _owner(db, body.owner_handle)
    t = db.query(m.Trustee).filter_by(owner_id=owner.id).one_or_none()
    if not t:
        raise NotFound("trustee")
    before = authz.custodian(db, owner, today(db))
    t.unavailable_since = body.since
    db.flush()
    after = authz.custodian(db, owner, today(db))
    if after != before:
        db.add(m.CustodyTransfer(owner_id=owner.id, from_handle=before, to_handle=after,
                                 effective_date=today(db), reason="Prolog custodian/2 changed after trustee update"))
    audit(db, "custody.trustee_unavailability_recorded", owner_id=owner.id, actor=identity.user, outcome="info",
          since=body.since.isoformat() if body.since else None, custodian=after)
    db.commit()
    return {"custodian": after}


@router.post("/simulate-tamper")
def simulate_tamper(body: TamperIn, identity: Identity = Depends(require_admin), db: Session = Depends(get_db)):
    """Demonstrates tamper detection by bypassing the append-only triggers the
    way a database administrator could. Development only."""
    _sim_enabled()
    if get_settings().env == "production":
        raise Forbidden("never in production")
    owner = _owner(db, body.owner_handle)
    conn = db.connection()
    m.drop_entry_update_guard(conn)
    conn.execute(text("UPDATE diary_entries SET processed_content = processed_content || ' [altered]' "
                      "WHERE owner_id = :o AND sequence = :s"), {"o": owner.id, "s": body.sequence})
    m.install_append_only_triggers(conn)
    audit(db, "simulation.tamper", owner_id=owner.id, actor=identity.user, outcome="info", sequence=body.sequence)
    db.commit()
    return {"tampered_sequence": body.sequence}
