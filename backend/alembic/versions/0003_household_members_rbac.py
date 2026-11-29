"""Add household_members RBAC & audit table and users.is_super_admin.

Revision ID: 0003_household_members_rbac
Revises: 0002_user_membership_approval
Create Date: 2026-11-29 21:35:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_household_members_rbac"
down_revision: Union[str, Sequence[str], None] = "0002_user_membership_approval"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("is_super_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "household_members",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("household_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False, server_default="member"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("request_note", sa.String(length=256), nullable=False, server_default=""),
        sa.Column("reviewed_by", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("household_id", "user_id", name="uq_household_member_pair"),
    )
    op.create_index("ix_household_members_household_id", "household_members", ["household_id"])
    op.create_index("ix_household_members_user_id", "household_members", ["user_id"])
    op.create_index("ix_household_members_status", "household_members", ["status"])

    # Backfill existing users into household_members
    op.execute(
        """
        INSERT INTO household_members (household_id, user_id, role, status, request_note, created_at, updated_at)
        SELECT household_id, id,
               CASE WHEN role = 'admin' THEN 'owner' ELSE 'member' END,
               membership_status, '', created_at, updated_at
        FROM users
        """
    )
    op.execute("UPDATE users SET is_super_admin = TRUE WHERE role = 'admin'")


def downgrade() -> None:
    op.drop_table("household_members")
    op.drop_column("users", "is_super_admin")
