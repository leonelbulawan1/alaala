"""Reproducible FICTIONAL demonstration data.

Every person, entry and credential here is invented for the CS 413 demo.
Never put real diaries, real people or real passwords in this file.

    python -m app.seed            # create tables (if needed) and seed
"""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session

from app.database import models as m
from app.policy_language.compiler.compiler import SAMPLE_POLICY
from app.security.auth import hash_password
from app.services import policy_service, vault_service

DEMO_ACCOUNTS = {
    "owner": ("owner@alaala.test", "AlaalaOwner#2026"),
    "maria": ("maria@alaala.test", "MariaDemo#2026"),
    "adam_jr": ("adamjr@alaala.test", "AdamJrDemo#2026"),
    "jose": ("jose@alaala.test", "JoseDemo#2026"),
    "admin": ("admin@alaala.test", "AlaalaAdmin#2026"),
}

DEMO_ENTRIES = [
    dict(entry_type="text", title="Maria's graduation", entry_date=date(2015, 6, 14), tags=["family", "celebration"],
         writing_mode="light_fix",
         content="today Maria graduated from high school in Bulan. i was so proud i almost cried when they "
                 "called her name. we celebrated with pancit and lumpia at home with the whole family."),
    dict(entry_type="text", title="Christmas at Lola's house", entry_date=date(2016, 12, 25), tags=["family"],
         writing_mode="verbatim",
         content="Christmas at Lola's house. Maria and Adam Jr. sang carols for everyone. The house was loud "
                 "and warm. I want our family to always come home for Christmas."),
    dict(entry_type="text", title="The store's first loan", entry_date=date(2017, 3, 2), tags=["business"],
         writing_mode="light_fix",
         content="signed teh loan papers for the hardware store today. if the business fails we lose the "
                 "savings. I told no one at home how worried i am about the profit."),
    dict(entry_type="text", title="Long drive to Sorsogon City", entry_date=date(2018, 8, 19), tags=["travel"],
         writing_mode="verbatim",
         content="Drove Maria to Sorsogon City for her enrollment. On the way we talked about the store and "
                 "whether she would ever want to run it. She laughed and said maybe."),
    dict(entry_type="text", title="Partner trouble", entry_date=date(2019, 1, 10), tags=["business"],
         writing_mode="review",
         content="My business partner wants to sell the store. I really really do not want to sell. "
                 "The clients trust us and the employees depend on us!!"),
    dict(entry_type="letter", title="To my daughter", entry_date=date(2020, 5, 1), tags=["family"],
         writing_mode="verbatim", recipient="maria",
         content="My dearest Maria,\n\nIf you are reading this, it is the year you turn the age I was when "
                 "you were born. I am proud of the woman you became. Be kind to your brother, call your "
                 "Lola, and never be afraid to start again.\n\nWith all my love,\nPapa"),
    dict(entry_type="text", title="Adobo the way Lola made it", entry_date=date(2021, 9, 9), tags=["recipes"],
         writing_mode="light_fix",
         content="Adobo: chicken, vinegar, soy sauce, garlic, bay leaves and pepper. Do not stir after "
                 "adding the vinegar until it boils. That is the secret."),
]


def seed(db: Session) -> dict:
    if any(db.query(m.User).filter_by(email=e).first() for e, _ in DEMO_ACCOUNTS.values()):
        return {"seeded": False, "reason": "demo accounts already exist"}

    for code, label in (("text", "Diary entry"), ("letter", "Letter")):
        if not db.get(m.EntryType, code):
            db.add(m.EntryType(code=code, label=label))

    from app.core.config import get_settings
    settings = get_settings()
    if settings.env == "production" and not settings.demo_password:
        raise RuntimeError("Set ALAALA_DEMO_PASSWORD before loading demo data in production")

    def user(key: str, role: str) -> m.User:
        email, pw = DEMO_ACCOUNTS[key]
        pw = settings.demo_password or pw
        u = m.User(email=email, password_hash=hash_password(pw), role=role)
        db.add(u)
        db.flush()
        return u

    owner_user = user("owner", "owner")
    owner = m.Owner(user_id=owner_user.id, handle="adam_santos", display_name="Adam Santos", pronoun="he",
                    default_writing_mode="light_fix")
    db.add(owner)
    db.flush()
    user("admin", "admin")
    for key, name, rel in (("maria", "Maria Santos", "Daughter"), ("adam_jr", "Adam Santos Jr.", "Son"),
                           ("jose", "Jose Dela Cruz", "Family friend")):
        u = user(key, "beneficiary")
        db.add(m.Beneficiary(owner_id=owner.id, user_id=u.id, handle=key, display_name=name,
                             relationship_label=rel))
    db.add(m.Trustee(owner_id=owner.id, handle="atty_reyes", display_name="Atty. Liza Reyes",
                     contact="trustee@alaala.test"))
    db.commit()

    for e in DEMO_ENTRIES:
        vault_service.create_entry(db, owner, owner_user, **e)
    policy_service.activate(db, owner, owner_user, SAMPLE_POLICY)
    return {"seeded": True, "owner_id": owner.id}


def ensure_entry_types(db: Session) -> None:
    for code, label in (("text", "Diary entry"), ("letter", "Letter")):
        if not db.get(m.EntryType, code):
            db.add(m.EntryType(code=code, label=label))
    db.commit()


if __name__ == "__main__":  # pragma: no cover
    import sys

    from app.cli import main
    sys.exit(main(["cli", "migrate"]) or main(["cli", "seed-demo"]))
