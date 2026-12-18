"""SQLAlchemy ORM schema (normalized). See docs/SYSTEM_ARCHITECTURE.md for the ER diagram.

Authentication data (``users``) is kept apart from diary content
(``diary_entries``). Diary rows are append-only: an ORM guard rejects
UPDATE/DELETE, and SQLite triggers (installed by the migration) reject them
at the database level as well.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (JSON, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint, event, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.exceptions import AppendOnlyViolation


def _uuid(prefix: str):
    return lambda: f"{prefix}_{uuid.uuid4().hex}"


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


class Base(DeclarativeBase):
    pass


# ------------------------------------------------------------------ identity
class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("u"))
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))  # owner | beneficiary | admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Tokens issued before this moment are rejected (set on password change / reset).
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Owner(Base):
    __tablename__ = "owners"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("o"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), unique=True)
    handle: Mapped[str] = mapped_column(String(40), unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    pronoun: Mapped[str] = mapped_column(String(8), default="he")
    default_writing_mode: Mapped[str] = mapped_column(String(20), default="light_fix")
    status: Mapped[str] = mapped_column(String(20), default="alive")  # alive | deceased
    death_triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: last proof-of-life check-in (``require check in every N days``); None = never
    last_check_in: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Beneficiary(Base):
    __tablename__ = "beneficiaries"
    __table_args__ = (UniqueConstraint("owner_id", "handle"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("b"))
    owner_id: Mapped[str] = mapped_column(ForeignKey("owners.id"), index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), unique=True, nullable=True)
    handle: Mapped[str] = mapped_column(String(40))
    display_name: Mapped[str] = mapped_column(String(120))
    relationship_label: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class BeneficiaryInvite(Base):
    """Single-use email invitation. Only the SHA-256 of the token is stored."""
    __tablename__ = "beneficiary_invites"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("inv"))
    beneficiary_id: Mapped[str] = mapped_column(ForeignKey("beneficiaries.id"), index=True)
    email: Mapped[str] = mapped_column(String(254))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    delivery: Mapped[str] = mapped_column(String(20), default="not_configured")  # sent | not_configured | failed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Trustee(Base):
    __tablename__ = "trustees"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("t"))
    owner_id: Mapped[str] = mapped_column(ForeignKey("owners.id"), unique=True)
    handle: Mapped[str] = mapped_column(String(40))
    display_name: Mapped[str] = mapped_column(String(120))
    contact: Mapped[str] = mapped_column(String(200), default="")
    unavailable_since: Mapped[date | None] = mapped_column(Date, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


# ------------------------------------------------------------------ diary
class EntryType(Base):
    __tablename__ = "entry_types"
    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    label: Mapped[str] = mapped_column(String(60))


class DiaryEntry(Base):
    """One immutable version of an entry. A correction is a new row whose
    ``supersedes_id`` points at the version it replaces."""

    __tablename__ = "diary_entries"
    __table_args__ = (UniqueConstraint("owner_id", "sequence"), UniqueConstraint("entry_hash"),
                      Index("ix_entries_owner_date", "owner_id", "entry_date"))
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("owners.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    entry_type: Mapped[str] = mapped_column(ForeignKey("entry_types.code"))
    title: Mapped[str] = mapped_column(String(200))
    entry_date: Mapped[date] = mapped_column(Date)
    recipient: Mapped[str | None] = mapped_column(String(40), nullable=True)
    original_content: Mapped[str] = mapped_column(Text)
    processed_content: Mapped[str] = mapped_column(Text)
    writing_mode: Mapped[str] = mapped_column(String(20))
    diff_json: Mapped[list] = mapped_column(JSON, default=list)
    suggestions_json: Mapped[list] = mapped_column(JSON, default=list)
    supersedes_id: Mapped[str | None] = mapped_column(ForeignKey("diary_entries.id"), nullable=True)
    previous_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    tags: Mapped[list["EntryTag"]] = relationship(lazy="selectin", order_by="EntryTag.tag")
    names: Mapped[list["EntryName"]] = relationship(lazy="selectin", order_by="EntryName.name")
    topics: Mapped[list["EntryTopic"]] = relationship(lazy="selectin", order_by="EntryTopic.topic")


class EntryTag(Base):
    __tablename__ = "entry_tags"
    entry_id: Mapped[str] = mapped_column(ForeignKey("diary_entries.id"), primary_key=True)
    tag: Mapped[str] = mapped_column(String(40), primary_key=True, index=True)


class EntryName(Base):
    __tablename__ = "entry_names"
    entry_id: Mapped[str] = mapped_column(ForeignKey("diary_entries.id"), primary_key=True)
    name: Mapped[str] = mapped_column(String(60), primary_key=True, index=True)


class EntryTopic(Base):
    __tablename__ = "entry_topics"
    entry_id: Mapped[str] = mapped_column(ForeignKey("diary_entries.id"), primary_key=True)
    topic: Mapped[str] = mapped_column(String(40), primary_key=True, index=True)


class VaultRecord(Base):
    """Trusted head of each owner's hash chain plus the last verification result."""

    __tablename__ = "vault_records"
    owner_id: Mapped[str] = mapped_column(ForeignKey("owners.id"), primary_key=True)
    head_hash: Mapped[str] = mapped_column(String(64))
    entry_count: Mapped[int] = mapped_column(Integer, default=0)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verification_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


# ------------------------------------------------------------------ policy
class PolicyProgram(Base):
    __tablename__ = "policy_programs"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("pp"))
    owner_id: Mapped[str] = mapped_column(ForeignKey("owners.id"), unique=True)
    name: Mapped[str] = mapped_column(String(120), default="Legacy policy")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class PolicyVersion(Base):
    __tablename__ = "policy_versions"
    __table_args__ = (UniqueConstraint("program_id", "version"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("pv"))
    program_id: Mapped[str] = mapped_column(ForeignKey("policy_programs.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(Text)
    source_hash: Mapped[str] = mapped_column(String(64))
    ast_json: Mapped[dict] = mapped_column(JSON)
    compiled_facts: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | superseded
    frozen: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ProtocolRow(Base):
    __tablename__ = "protocols"
    __table_args__ = (UniqueConstraint("policy_version_id", "beneficiary_handle"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("pr"))
    policy_version_id: Mapped[str] = mapped_column(ForeignKey("policy_versions.id"), index=True)
    beneficiary_handle: Mapped[str] = mapped_column(String(40))


class PermissionGrant(Base):
    __tablename__ = "permission_grants"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("g"))
    protocol_id: Mapped[str] = mapped_column(ForeignKey("protocols.id"), index=True)
    level: Mapped[str] = mapped_column(String(20))
    selector: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(300))


class ExplicitDenial(Base):
    __tablename__ = "explicit_denials"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("d"))
    protocol_id: Mapped[str] = mapped_column(ForeignKey("protocols.id"), index=True)
    level: Mapped[str] = mapped_column(String(20))
    selector: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(300))


class LetterRelease(Base):
    __tablename__ = "letter_releases"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("lr"))
    policy_version_id: Mapped[str] = mapped_column(ForeignKey("policy_versions.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    beneficiary_handle: Mapped[str] = mapped_column(String(40))
    release_date: Mapped[date] = mapped_column(Date)


class CustodyRule(Base):
    __tablename__ = "custody_rules"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("cr"))
    policy_version_id: Mapped[str] = mapped_column(ForeignKey("policy_versions.id"), unique=True)
    successor_handle: Mapped[str] = mapped_column(String(40))
    days: Mapped[int] = mapped_column(Integer)


class CustodyTransfer(Base):
    __tablename__ = "custody_transfers"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("ct"))
    owner_id: Mapped[str] = mapped_column(ForeignKey("owners.id"), index=True)
    from_handle: Mapped[str] = mapped_column(String(40))
    to_handle: Mapped[str] = mapped_column(String(40))
    effective_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# ------------------------------------------------------------------ audit / AI / settings
class AuditEvent(Base):
    """Security log. Never stores entry content."""

    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("owners.id"), nullable=True, index=True)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(60), index=True)
    outcome: Mapped[str] = mapped_column(String(20), default="info")  # allow | deny | info | error
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AISession(Base):
    __tablename__ = "ai_sessions"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_uuid("s"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("owners.id"))
    provider: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                                 default=lambda: datetime.now(timezone.utc))


class AIMessage(Base):
    __tablename__ = "ai_messages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("ai_sessions.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    response_kind: Mapped[str | None] = mapped_column(String(30), nullable=True)
    citations: Mapped[list] = mapped_column(JSON, default=list)
    # Internal {ref: entry_id} map, used to re-check access before showing history. Never sent to clients.
    cited_entry_ids: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    grounded: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class SystemSetting(Base):
    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))


# ------------------------------------------------------------------ append-only guards
@event.listens_for(DiaryEntry, "before_update")
def _block_entry_update(mapper, connection, target):  # noqa: ANN001
    raise AppendOnlyViolation("diary_entries rows are immutable")


@event.listens_for(DiaryEntry, "before_delete")
def _block_entry_delete(mapper, connection, target):  # noqa: ANN001
    raise AppendOnlyViolation("diary_entries rows cannot be deleted")


APPEND_ONLY_TABLES = ("diary_entries", "entry_tags", "entry_names", "entry_topics")

SQLITE_TRIGGERS = tuple(
    ddl
    for table in APPEND_ONLY_TABLES
    for ddl in (
        f"""CREATE TRIGGER IF NOT EXISTS {table}_no_update BEFORE UPDATE ON {table}
            BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END;""",
        f"""CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table}
            BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END;""",
    )
) + (
    """CREATE TRIGGER IF NOT EXISTS policy_versions_no_delete BEFORE DELETE ON policy_versions
       BEGIN SELECT RAISE(ABORT, 'policy history is preserved'); END;""",
    """CREATE TRIGGER IF NOT EXISTS policy_versions_frozen_guard BEFORE UPDATE ON policy_versions
       WHEN OLD.frozen = 1 AND (NEW.source != OLD.source OR NEW.compiled_facts != OLD.compiled_facts
                               OR NEW.frozen = 0 OR NEW.status != OLD.status)
       BEGIN SELECT RAISE(ABORT, 'frozen policy cannot change'); END;""",
    """CREATE TRIGGER IF NOT EXISTS policy_versions_source_immutable BEFORE UPDATE ON policy_versions
       WHEN NEW.source != OLD.source OR NEW.compiled_facts != OLD.compiled_facts
       BEGIN SELECT RAISE(ABORT, 'policy versions are immutable'); END;""",
)

POSTGRES_TRIGGERS = (
    """CREATE OR REPLACE FUNCTION alaala_reject_change() RETURNS trigger AS $$
       BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END; $$ LANGUAGE plpgsql""",
    """CREATE OR REPLACE FUNCTION alaala_policy_guard() RETURNS trigger AS $$
       BEGIN
         IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'policy history is preserved'; END IF;
         IF NEW.source <> OLD.source OR NEW.compiled_facts <> OLD.compiled_facts THEN
           RAISE EXCEPTION 'policy versions are immutable'; END IF;
         IF OLD.frozen AND (NOT NEW.frozen OR NEW.status <> OLD.status) THEN
           RAISE EXCEPTION 'frozen policy cannot change'; END IF;
         RETURN NEW;
       END; $$ LANGUAGE plpgsql""",
    *(ddl for table in APPEND_ONLY_TABLES for ddl in (
        f"DROP TRIGGER IF EXISTS {table}_no_update ON {table}",
        f"""CREATE TRIGGER {table}_no_update BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION alaala_reject_change()""",
    )),
    "DROP TRIGGER IF EXISTS policy_versions_guard ON policy_versions",
    """CREATE TRIGGER policy_versions_guard BEFORE UPDATE OR DELETE ON policy_versions
       FOR EACH ROW EXECUTE FUNCTION alaala_policy_guard()""",
)


def install_append_only_triggers(connection) -> None:
    """Database-level append-only and frozen-policy guarantees (idempotent)."""
    dialect = connection.dialect.name
    ddl_list = SQLITE_TRIGGERS if dialect == "sqlite" else POSTGRES_TRIGGERS if dialect == "postgresql" else ()
    for ddl in ddl_list:
        connection.execute(text(ddl))


def drop_entry_update_guard(connection) -> None:
    """Used ONLY by the development tamper demonstration."""
    if connection.dialect.name == "postgresql":
        connection.execute(text("DROP TRIGGER IF EXISTS diary_entries_no_update ON diary_entries"))
    else:
        connection.execute(text("DROP TRIGGER IF EXISTS diary_entries_no_update"))
