"""Add household_ai_configs table for encrypted per-household BYOK API keys.

Revision ID: 0004_household_ai_config
Revises: 0003_household_members_rbac
Create Date: 2026-11-29 21:58:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_household_ai_config"
down_revision: Union[str, Sequence[str], None] = "0003_household_members_rbac"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "household_ai_configs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("household_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False, server_default="deepseek"),
        sa.Column("base_url", sa.String(length=256), nullable=False, server_default="https://api.deepseek.com"),
        sa.Column("chat_model", sa.String(length=64), nullable=False, server_default="deepseek-chat"),
        sa.Column("web_model", sa.String(length=64), nullable=False, server_default="deepseek-flash"),
        sa.Column("reasoner_model", sa.String(length=64), nullable=False, server_default="deepseek-reasoner"),
        sa.Column("encrypted_api_key", sa.Text(), nullable=True),
        sa.Column("key_hint", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["household_id"], ["households.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("household_id"),
    )
    op.create_index("ix_household_ai_configs_household_id", "household_ai_configs", ["household_id"], unique=True)


def downgrade() -> None:
    op.drop_table("household_ai_configs")
