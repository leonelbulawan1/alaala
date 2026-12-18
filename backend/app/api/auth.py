from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database import models as m
from app.database.session import get_db
from app.domain.models.people import validate_handle
from app.exceptions import ValidationFailed
from app.schemas import AcceptInviteIn, ChangePasswordIn, LoginIn, RegisterOwnerIn, TokenOut
from app.security.auth import (Identity, authenticate, client_key, create_token, current_identity,
                               limiter, set_password, verify_password)
from app.services.common import audit

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _display_name(db: Session, user: m.User) -> str:
    if user.role == "owner":
        o = db.query(m.Owner).filter_by(user_id=user.id).one_or_none()
        return o.display_name if o else user.email
    if user.role == "beneficiary":
        b = db.query(m.Beneficiary).filter_by(user_id=user.id).one_or_none()
        return b.display_name if b else user.email
    return "Administrator"


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    limiter.check(client_key(request, "login"), get_settings().login_rate_limit_per_minute)
    # Per-account limit too: IP-based limits alone can be dodged by rotating addresses.
    limiter.check(f"login-account:{body.email.strip().lower()}", get_settings().login_rate_limit_per_minute)
    try:
        user = authenticate(db, body.email, body.password)
    except Exception:
        audit(db, "auth.login_failed", outcome="deny")
        db.commit()
        raise
    if user.role == "beneficiary":
        b = db.query(m.Beneficiary).filter_by(user_id=user.id).one_or_none()
        if not b or b.status != "active":
            from app.exceptions import AuthenticationFailed
            raise AuthenticationFailed("inactive beneficiary")
    audit(db, "auth.login", actor=user, outcome="allow", role=user.role)
    db.commit()
    return TokenOut(access_token=create_token(user), role=user.role, display_name=_display_name(db, user))


@router.post("/register", response_model=TokenOut, status_code=201)
def register_owner(body: RegisterOwnerIn, request: Request, db: Session = Depends(get_db)):
    """Self-service registration is for diary OWNERS. Beneficiaries are registered by an owner."""
    limiter.check(client_key(request, "register"), get_settings().login_rate_limit_per_minute)
    email = body.email.lower()
    handle = validate_handle(body.handle)
    if db.query(m.User).filter_by(email=email).first():
        raise ValidationFailed("email taken", public_message="An account with that email already exists.")
    if db.query(m.Owner).filter_by(handle=handle).first():
        raise ValidationFailed("handle taken", public_message="That handle is already in use.")
    user = m.User(email=email, password_hash="!", role="owner")
    set_password(user, body.password)
    db.add(user)
    db.flush()
    owner = m.Owner(user_id=user.id, handle=handle, display_name=body.display_name, pronoun=body.pronoun)
    db.add(owner)
    db.flush()
    audit(db, "auth.owner_registered", owner_id=owner.id, actor=user, outcome="allow")
    db.commit()
    return TokenOut(access_token=create_token(user), role="owner", display_name=owner.display_name)


@router.get("/me")
def me(identity: Identity = Depends(current_identity)):
    out = {"id": identity.user.id, "email": identity.user.email, "role": identity.role}
    if identity.owner:
        out |= {"display_name": identity.owner.display_name, "handle": identity.owner.handle,
                "owner_status": identity.owner.status}
    if identity.beneficiary:
        out |= {"display_name": identity.beneficiary.display_name, "handle": identity.beneficiary.handle}
    if identity.role == "admin":
        out |= {"display_name": "Administrator"}
    return out


@router.post("/change-password")
def change_password(body: ChangePasswordIn, request: Request, identity: Identity = Depends(current_identity),
                    db: Session = Depends(get_db)):
    """Change your own password. Every previously issued token stops working."""
    limiter.check(client_key(request, "password"), get_settings().login_rate_limit_per_minute)
    user = db.get(m.User, identity.user.id)
    if not verify_password(body.current_password, user.password_hash):
        from app.exceptions import AuthenticationFailed
        raise AuthenticationFailed("bad current password", public_message="Your current password is incorrect.")
    set_password(user, body.new_password)
    audit(db, "auth.password_changed", actor=user, outcome="allow")
    db.commit()
    return TokenOut(access_token=create_token(user), role=user.role, display_name=_display_name(db, user))


@router.get("/invites/{token}")
def invite_details(token: str, request: Request, db: Session = Depends(get_db)):
    """Who invited whom (shown on the 'create your password' page)."""
    from app.services import invite_service
    limiter.check(client_key(request, "invite"), get_settings().login_rate_limit_per_minute * 3)
    return invite_service.describe(db, token)


@router.post("/invites/{token}/accept", response_model=TokenOut, status_code=201)
def accept_invite(token: str, body: AcceptInviteIn, request: Request, db: Session = Depends(get_db)):
    """The beneficiary chooses their own password; the account is created and signed in."""
    from app.services import invite_service
    limiter.check(client_key(request, "invite"), get_settings().login_rate_limit_per_minute * 3)
    user = invite_service.accept(db, token, body.password)
    return TokenOut(access_token=create_token(user), role="beneficiary", display_name=_display_name(db, user))
