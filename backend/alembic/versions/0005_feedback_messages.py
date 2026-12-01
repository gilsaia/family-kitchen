"""Add feedback_messages table for household tester bug reports and suggestions.

Revision ID: 0005_feedback_messages
Revises: 0004_household_ai_config
Create Date: 2026-12-01 23:06:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_feedback_messages"
down_revision: Union[str, Sequence[str], None] = "0004_household_ai_config"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "feedback_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("household_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("author_nickname", sa.String(length=64), nullable=False, server_default="家庭成员"),
        sa.Column("category", sa.String(length=16), nullable=False, server_default="bug"),
        sa.Column("page_hint", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="open"),
        sa.Column("admin_reply", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_feedback_messages_household_id", "feedback_messages", ["household_id"])
    op.create_index("ix_feedback_messages_user_id", "feedback_messages", ["user_id"])
    op.create_index("ix_feedback_messages_category", "feedback_messages", ["category"])
    op.create_index("ix_feedback_messages_status", "feedback_messages", ["status"])


def downgrade() -> None:
    op.drop_table("feedback_messages")
