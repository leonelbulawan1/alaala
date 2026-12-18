"""production hardening: token revocation, chat re-authorization, PostgreSQL triggers

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table("ai_messages") as batch:
        batch.add_column(sa.Column("cited_entry_ids", sa.JSON(), nullable=True))
    # (Re)install append-only triggers for every dialect, now also covering entry names/topics.
    from app.database.models import install_append_only_triggers
    install_append_only_triggers(op.get_bind())


def downgrade() -> None:
    with op.batch_alter_table("ai_messages") as batch:
        batch.drop_column("cited_entry_ids")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("password_changed_at")
