"""Beneficiary email invitations.

The owner adds a beneficiary with an email address. MMK creates a single-use, random
256-bit token, stores only its SHA-256, and emails a link. The beneficiary opens the link,
chooses their own password, and their login is created. The owner never learns the password.
"""

from __future__ import annotations

import hashlib
import html
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database import models as m
from app.exceptions import NotFound, ValidationFailed
from app.security.auth import set_password
from app.services import email_service
from app.services.common import audit


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def link_for(token: str) -> str:
    return f"{get_settings().public_app_url.rstrip('/')}/invite/{token}"


def _message(owner: m.Owner, b: m.Beneficiary, link: str, days: int) -> tuple[str, str, str]:
    subject = f"{owner.display_name} invited you to MMK – Maalaala Mo Kaya"
    text = (f"Hello {b.display_name},\n\n{owner.display_name} has named you as a beneficiary of their diary on "
            f"MMK – Maalaala Mo Kaya.\n\nOpen this link to choose your password and sign in:\n{link}\n\n"
            f"The link works once and expires in {days} days. If you did not expect this, you can ignore it.\n\n"
            "MMK is an academic software project. A Letter of Wishes is not a legally valid will.")
    e = html.escape
    body = f"""<div style="font-family:Inter,Arial,sans-serif;max-width:520px;margin:auto;color:#2a2226">
  <p style="font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:#801B32">MMK · Maalaala Mo Kaya</p>
  <h1 style="font-family:Georgia,serif;font-weight:400;font-size:26px">Hello {e(b.display_name)},</h1>
  <p>{e(owner.display_name)} has named you as a beneficiary of their diary. What you can see is decided by
  their written instructions.</p>
  <p style="margin:28px 0"><a href="{e(link)}" style="background:#801B32;color:#fff;padding:12px 20px;border-radius:8px;
  text-decoration:none;font-weight:600">Accept invitation</a></p>
  <p style="font-size:13px;color:#6f666b">The link works once and expires in {days} days. If you did not expect
  this email, you can ignore it.</p>
  <p style="font-size:12px;color:#8f878b">MMK is an academic software project. A Letter of Wishes is not a legally
  valid will.</p></div>"""
    return subject, text, body


def create(db: Session, owner: m.Owner, b: m.Beneficiary, email: str,
           actor: m.User) -> tuple[m.BeneficiaryInvite, str]:
    """Create (or replace) the invitation for one beneficiary and try to email it."""
    email = email.strip().lower()
    if b.user_id:
        raise ValidationFailed("has login", public_message=f"{b.display_name} already has a login.")
    taken = db.query(m.User).filter_by(email=email).first()
    if taken:
        raise ValidationFailed("email", public_message="An account with that email already exists.")
    for old in db.query(m.BeneficiaryInvite).filter_by(beneficiary_id=b.id, used_at=None, revoked=False).all():
        old.revoked = True
    days = get_settings().invite_valid_days
    token = secrets.token_urlsafe(32)
    inv = m.BeneficiaryInvite(beneficiary_id=b.id, email=email, token_hash=_hash(token),
                              expires_at=_now() + timedelta(days=days))
    db.add(inv)
    link = link_for(token)
    inv.delivery = email_service.send(email, *_message(owner, b, link, days))
    audit(db, "beneficiary.invited", owner_id=owner.id, actor=actor, outcome="info", handle=b.handle,
          delivery=inv.delivery)
    db.commit()
    return inv, link


def pending(db: Session, b: m.Beneficiary) -> dict | None:
    inv = (db.query(m.BeneficiaryInvite).filter_by(beneficiary_id=b.id, used_at=None, revoked=False)
           .order_by(m.BeneficiaryInvite.created_at.desc()).first())
    if not inv:
        return None
    expired = _aware(inv.expires_at) < _now()
    return {"email": inv.email, "delivery": inv.delivery, "expires_at": inv.expires_at.isoformat(),
            "expired": expired}


def _usable(db: Session, token: str) -> m.BeneficiaryInvite:
    if not token or len(token) > 100:
        raise NotFound("invite")
    inv = db.query(m.BeneficiaryInvite).filter_by(token_hash=_hash(token)).one_or_none()
    if not inv or inv.revoked or inv.used_at or _aware(inv.expires_at) < _now():
        raise _invalid()
    b = db.get(m.Beneficiary, inv.beneficiary_id)
    if not b or b.status != "active" or b.user_id:
        raise _invalid()
    return inv


def _invalid() -> NotFound:
    return NotFound("invite", public_message="This invitation link is invalid, already used, or expired. "
                                             "Ask the diary owner to send a new one.")


def describe(db: Session, token: str) -> dict:
    inv = _usable(db, token)
    b = db.get(m.Beneficiary, inv.beneficiary_id)
    owner = db.get(m.Owner, b.owner_id)
    return {"display_name": b.display_name, "owner_name": owner.display_name, "email": inv.email,
            "expires_at": inv.expires_at.isoformat()}


def accept(db: Session, token: str, password: str) -> m.User:
    inv = _usable(db, token)
    if db.query(m.User).filter_by(email=inv.email).first():
        raise ValidationFailed("email", public_message="An account with that email already exists. Sign in instead.")
    b = db.get(m.Beneficiary, inv.beneficiary_id)
    user = m.User(email=inv.email, password_hash="!", role="beneficiary")
    set_password(user, password)  # validates strength
    db.add(user)
    db.flush()
    b.user_id = user.id
    inv.used_at = _now()
    audit(db, "beneficiary.invite_accepted", owner_id=b.owner_id, actor=user, outcome="allow", handle=b.handle)
    db.commit()
    return user
