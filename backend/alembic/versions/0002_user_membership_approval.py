"""Add user membership_status for household join approval workflow.

Revision ID: 0002_user_membership_approval
Revises: 0001_initial_schema
Create Date: 2026-11-29 21:28:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_user_membership_approval"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "membership_status",
            sa.String(length=16),
            nullable=False,
            server_default="pending",
        ),
    )
    op.create_index("ix_users_membership_status", "users", ["membership_status"])
    op.execute("UPDATE users SET membership_status = 'approved' WHERE role = 'admin'")


def downgrade() -> None:
    op.drop_index("ix_users_membership_status", table_name="users")
    op.drop_column("users", "membership_status")
