"""Shared service helpers: audit logging and the application clock."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database import models as m

SIMULATED_DATE_KEY = "simulated_today"
_FORBIDDEN_DETAIL_KEYS = {"content", "original_content", "processed_content", "summary", "text"}


def audit(db: Session, event_type: str, *, owner_id: str | None = None, actor: m.User | None = None,
          outcome: str = "info", **detail: Any) -> None:
    """Record a security event. Content-bearing keys are refused so audit logs
    can never leak diary text."""
    bad = _FORBIDDEN_DETAIL_KEYS & detail.keys()
    if bad:
        raise ValueError(f"audit detail may not contain {bad}")
    db.add(m.AuditEvent(owner_id=owner_id, actor_user_id=actor.id if actor else None,
                        event_type=event_type, outcome=outcome, detail=detail))


def today(db: Session) -> date:
    """The date used for release decisions. In simulation mode an administrator
    may set a simulated date to demonstrate future releases."""
    if get_settings().simulation_enabled:
        row = db.get(m.SystemSetting, SIMULATED_DATE_KEY)
        if row and row.value:
            return date.fromisoformat(row.value)
    return date.today()
