"""Password hashing, JWT tokens, rate limiting and request identity."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database import models as m
from app.database.session import get_db
from app.exceptions import AlaalaError, AuthenticationFailed, RateLimited

ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("ascii"))
    except ValueError:
        return False


def create_token(user: m.User) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": user.id, "role": user.role, "iat": now.timestamp(),
               "exp": now + timedelta(minutes=s.access_token_minutes)}
    return jwt.encode(payload, s.effective_secret(), algorithm=ALGORITHM)


class Unauthenticated(AlaalaError):
    public_message = "Please sign in."
    status_code = 401
    code = "unauthenticated"


class Forbidden(AlaalaError):
    public_message = "You do not have permission to do that."
    status_code = 403
    code = "forbidden"


@dataclass(frozen=True)
class Identity:
    user: m.User
    owner: m.Owner | None = None          # set for owners
    beneficiary: m.Beneficiary | None = None  # set for beneficiaries

    @property
    def role(self) -> str:
        return self.user.role


def current_identity(authorization: str | None = Header(default=None),
                     db: Session = Depends(get_db)) -> Identity:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Unauthenticated("missing bearer token")
    token = authorization.split(" ", 1)[1]
    try:
        payload = jwt.decode(token, get_settings().effective_secret(), algorithms=[ALGORITHM])
    except jwt.PyJWTError as exc:
        raise Unauthenticated(f"bad token: {exc}") from exc
    user = db.get(m.User, payload.get("sub"))
    if not user or not user.is_active or user.role != payload.get("role"):
        raise Unauthenticated("unknown user")
    if user.password_changed_at is not None:
        changed = user.password_changed_at
        changed = changed if changed.tzinfo else changed.replace(tzinfo=timezone.utc)
        if float(payload.get("iat", 0)) < changed.timestamp():
            raise Unauthenticated("token issued before password change")
    owner = db.query(m.Owner).filter_by(user_id=user.id).one_or_none() if user.role == "owner" else None
    ben = (db.query(m.Beneficiary).filter_by(user_id=user.id).one_or_none()
           if user.role == "beneficiary" else None)
    if user.role == "beneficiary" and (ben is None or ben.status != "active"):
        raise Unauthenticated("beneficiary inactive")
    return Identity(user, owner, ben)


def require_owner(identity: Identity = Depends(current_identity)) -> Identity:
    if identity.role != "owner" or identity.owner is None:
        raise Forbidden("owner role required")
    return identity


def require_beneficiary(identity: Identity = Depends(current_identity)) -> Identity:
    if identity.role != "beneficiary" or identity.beneficiary is None:
        raise Forbidden("beneficiary role required")
    return identity


def require_admin(identity: Identity = Depends(current_identity)) -> Identity:
    if identity.role != "admin":
        raise Forbidden("admin role required")
    return identity


class RateLimiter:
    """Small in-memory sliding-window limiter (per process)."""

    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: float = 60.0) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                raise RateLimited(f"rate limit for {key}")
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def client_key(request: Request, suffix: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{suffix}:{host}"


def set_password(user: m.User, password: str) -> None:
    validate_password(password)
    user.password_hash = hash_password(password)
    user.password_changed_at = datetime.now(timezone.utc)


def validate_password(password: str) -> None:
    from app.exceptions import ValidationFailed
    if len(password) < 10 or password.lower() == password and password.isalpha():
        raise ValidationFailed("weak password",
                               public_message="Use at least 10 characters, mixing letters with numbers or symbols.")


def authenticate(db: Session, email: str, password: str) -> m.User:
    user = db.query(m.User).filter_by(email=email.strip().lower()).one_or_none()
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        # constant-ish work even for unknown users
        if not user:
            verify_password(password, "$2b$12$C6UzMDM.H6dfI/f/IKcEeO5H1N6lHq1yQ5bM5eG7Nb1E3wP9t6bbe")
        raise AuthenticationFailed("bad credentials")
    return user
