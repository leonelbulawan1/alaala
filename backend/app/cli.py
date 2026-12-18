"""Operations commands.

    python -m app.cli migrate        # alembic upgrade head
    python -m app.cli create-admin   # uses ALAALA_ADMIN_EMAIL / ALAALA_ADMIN_PASSWORD
    python -m app.cli seed-demo      # fictional demo vault (refuses if owners exist)
    python -m app.cli bootstrap      # migrate + admin (if configured) + demo (if ALAALA_SEED_DEMO=true)
    python -m app.cli check          # environment / Prolog check
"""

from __future__ import annotations

import sys

from app.core.config import get_settings
from app.database import models as m
from app.database.migrate import upgrade
from app.database.session import configure, get_engine


def ensure_admin(db) -> str:
    s = get_settings()
    if not (s.admin_email and s.admin_password):
        return "admin: not configured (set ALAALA_ADMIN_EMAIL and ALAALA_ADMIN_PASSWORD)"
    from app.security.auth import set_password
    email = s.admin_email.strip().lower()
    existing = db.query(m.User).filter_by(email=email).first()
    if existing:
        if existing.role != "admin":
            return (f"admin: WARNING {email} is already used by a {existing.role} account, so no administrator "
                    "was created. Set ALAALA_ADMIN_EMAIL to a different email address.")
        return f"admin: {email} already exists"
    user = m.User(email=email, password_hash="!", role="admin")
    set_password(user, s.admin_password)
    db.add(user)
    db.commit()
    return f"admin: created {email}"


def seed_demo(db) -> str:
    """Load the fictional demo vault once. Never stops the server from starting:
    a configuration problem is reported in the log instead."""
    from app.seed import seed
    s = get_settings()
    from app.seed import DEMO_ACCOUNTS
    if db.query(m.User).filter_by(email=DEMO_ACCOUNTS["owner"][0]).first():
        return "demo: skipped (demo vault already loaded)"
    if s.env == "production" and not s.demo_password:
        return "demo: WARNING skipped — set ALAALA_DEMO_PASSWORD to load the demo vault"
    return f"demo: {seed(db)}"


def sync_demo_passwords(db) -> str:
    """Keep the FICTIONAL demo accounts on the current ALAALA_DEMO_PASSWORD, so editing
    the value on the host takes effect at the next deploy. Real accounts are never touched."""
    from app.security.auth import hash_password, verify_password
    from app.seed import DEMO_ACCOUNTS
    pw = get_settings().demo_password
    if not pw:
        return "demo passwords: not configured"
    changed = 0
    for email, _ in DEMO_ACCOUNTS.values():
        user = db.query(m.User).filter_by(email=email).first()
        if user and not verify_password(pw, user.password_hash):
            user.password_hash = hash_password(pw)
            changed += 1
    db.commit()
    return f"demo passwords: {changed} demo account(s) updated to ALAALA_DEMO_PASSWORD"


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "bootstrap"
    session_factory = configure()
    if cmd in ("migrate", "bootstrap"):
        upgrade(get_engine())
        print("migrate: database at head")
    with session_factory() as db:
        if cmd in ("create-admin", "bootstrap"):
            print(ensure_admin(db))
        if cmd == "seed-demo" or (cmd == "bootstrap" and get_settings().seed_demo):
            print(seed_demo(db))
            print(sync_demo_passwords(db))
    if cmd == "check":
        from app.services.authorization_service import engine
        st = engine().status()
        print(f"prolog: {'ok' if st.available else 'UNAVAILABLE'} — {st.version or st.message}")
        return 0 if st.available else 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv))
