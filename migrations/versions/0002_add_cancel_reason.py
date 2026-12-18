"""Add cancel_reason to incidents (new status: cancelled)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-18
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Nullable, so existing rows stay valid: no default value or backfill needed.
    op.add_column("incidents", sa.Column("cancel_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("incidents", "cancel_reason")
