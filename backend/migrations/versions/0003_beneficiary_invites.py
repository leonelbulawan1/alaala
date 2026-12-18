"""beneficiary email invitations; owner proof-of-life check-in

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "beneficiary_invites",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("beneficiary_id", sa.String(40), sa.ForeignKey("beneficiaries.id"), nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("delivery", sa.String(20), nullable=False, server_default="not_configured"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_beneficiary_invites_beneficiary_id", "beneficiary_invites", ["beneficiary_id"])
    op.create_index("ix_beneficiary_invites_token_hash", "beneficiary_invites", ["token_hash"], unique=True)
    op.add_column("owners", sa.Column("last_check_in", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("owners", "last_check_in")
    op.drop_index("ix_beneficiary_invites_token_hash", "beneficiary_invites")
    op.drop_index("ix_beneficiary_invites_beneficiary_id", "beneficiary_invites")
    op.drop_table("beneficiary_invites")
