from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, JSONBVariant


def utcnow() -> datetime:
    return datetime.now(UTC)


class Household(Base):
    """Multi-household ready table; v1 auto-provisions default household id=1."""

    __tablename__ = "households"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), default="我家厨房", nullable=False)
    invite_code: Mapped[str | None] = mapped_column(String(32), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Active household pointer; every request still validates membership in household_members
    household_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("households.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    openid: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    nickname: Mapped[str] = mapped_column(String(64), default="待审批新成员", nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_super_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="member", nullable=False)  # owner / admin / member
    # pending | approved | rejected | revoked (mirrored from active HouseholdMember for fast display)
    membership_status: Mapped[str] = mapped_column(
        String(16), default="pending", index=True, nullable=False
    )
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    monthly_ai_quota: Mapped[int] = mapped_column(Integer, default=200, nullable=False)
    monthly_ai_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quota_month: Mapped[str] = mapped_column(String(7), default="", nullable=False)  # YYYY-MM
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    household: Mapped[Household] = relationship("Household")


class HouseholdMember(Base):
    """Authoritative per-household RBAC & approval audit table (multi-household ready)."""

    __tablename__ = "household_members"
    __table_args__ = (
        UniqueConstraint("household_id", "user_id", name="uq_household_member_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    household_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("households.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # owner | admin | member
    role: Mapped[str] = mapped_column(String(16), default="member", nullable=False)
    # pending | approved | rejected | revoked
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True, nullable=False)
    request_note: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    reviewed_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class HouseholdAIConfig(Base):
    """Per-household encrypted BYOK LLM key & model settings (never returned in plaintext)."""

    __tablename__ = "household_ai_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    household_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("households.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), default="deepseek", nullable=False)
    base_url: Mapped[str] = mapped_column(String(256), default="https://api.deepseek.com", nullable=False)
    chat_model: Mapped[str] = mapped_column(String(64), default="deepseek-flash", nullable=False)
    web_model: Mapped[str] = mapped_column(String(64), default="deepseek-flash", nullable=False)
    reasoner_model: Mapped[str] = mapped_column(String(64), default="deepseek-flash", nullable=False)
    encrypted_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_hint: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    updated_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class Recipe(Base):
    __tablename__ = "recipes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # NULL = shared open-source catalog; non-null = household-specific candidate/house recipe
    household_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("households.id", ondelete="CASCADE"), index=True, nullable=True
    )
    title: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    # catalog(开源底库) | candidate(家庭候选池) | house(我家私房库)
    stage: Mapped[str] = mapped_column(String(16), default="catalog", index=True, nullable=False)
    # howtocook | cooklikehoc | agent | manual
    source_type: Mapped[str] = mapped_column(String(32), default="manual", index=True, nullable=False)
    source_key: Mapped[str | None] = mapped_column(String(256), unique=True, nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    category: Mapped[str] = mapped_column(String(32), default="家常炒菜", index=True, nullable=False)
    cuisine: Mapped[str] = mapped_column(String(32), default="中式家常", nullable=False)
    prep_minutes: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(16), default="简单", nullable=False)
    summary: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    cover_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSONBVariant, default=list, nullable=False)
    # [{name, amount, unit, category, is_staple, group, note}]
    ingredients: Mapped[list[dict]] = mapped_column(JSONBVariant, default=list, nullable=False)
    # [{order, title, detail, timer_sec}]
    steps: Mapped[list[dict]] = mapped_column(JSONBVariant, default=list, nullable=False)
    # ["热锅冷油滑肉丝...", ...]
    key_points: Mapped[list[str]] = mapped_column(JSONBVariant, default=list, nullable=False)
    # Non-standard flexible attributes from heterogeneous sources (video timestamps, oil temp, citations, etc.)
    extra_meta: Mapped[dict] = mapped_column(JSONBVariant, default=dict, nullable=False)
    family_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    parent_recipe_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("recipes.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    cooking_logs: Mapped[list[CookingLog]] = relationship(
        "CookingLog", back_populates="recipe", cascade="all, delete-orphan"
    )


class CookingLog(Base):
    __tablename__ = "cooking_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    household_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("households.id", ondelete="CASCADE"), index=True, nullable=False
    )
    recipe_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("recipes.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cooked_on: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    rating: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    feedback: Mapped[str] = mapped_column(Text, default="", nullable=False)
    internalized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    recipe: Mapped[Recipe] = relationship("Recipe", back_populates="cooking_logs")


class MealPlan(Base):
    __tablename__ = "meal_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    household_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("households.id", ondelete="CASCADE"), index=True, nullable=False
    )
    plan_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    # breakfast | lunch | dinner
    meal_type: Mapped[str] = mapped_column(String(16), default="dinner", nullable=False)
    recipe_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("recipes.id", ondelete="CASCADE"), index=True, nullable=False
    )
    servings: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    # planned | cooked
    status: Mapped[str] = mapped_column(String(16), default="planned", nullable=False)
    note: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    added_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    recipe: Mapped[Recipe] = relationship("Recipe")


class ShoppingItem(Base):
    __tablename__ = "shopping_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    household_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("households.id", ondelete="CASCADE"), index=True, nullable=False
    )
    week_key: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    ingredient_name: Mapped[str] = mapped_column(String(128), nullable=False)
    amount_display: Mapped[str] = mapped_column(String(128), default="适量", nullable=False)
    # 肉禽蛋 | 蔬菜 | 水产 | 豆制品 | 主食干货 | 基础调料 | 其他
    category: Mapped[str] = mapped_column(String(32), default="其他", nullable=False)
    is_staple: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    checked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source_recipes: Mapped[list[str]] = mapped_column(JSONBVariant, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AgentTask(Base):
    __tablename__ = "agent_tasks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    household_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("households.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # parse_recipe | search_recipes | merge_feedback | plan_week
    task_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # pending | running | succeeded | failed
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True, nullable=False)
    input_payload: Mapped[dict] = mapped_column(JSONBVariant, default=dict, nullable=False)
    result_payload: Mapped[dict | None] = mapped_column(JSONBVariant, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class PantryItem(Base):
    """Reserved for Phase 4 fridge/pantry inventory tracking."""

    __tablename__ = "pantry_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    household_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("households.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(32), default="其他", nullable=False)
    # plenty | low | expiring | empty
    stock_level: Mapped[str] = mapped_column(String(16), default="plenty", nullable=False)
    note: Mapped[str] = mapped_column(String(256), default="", nullable=False)
    expire_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class FeedbackMessage(Base):
    """Household tester feedback & bug report board (private to approved household members)."""

    __tablename__ = "feedback_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    household_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("households.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    author_nickname: Mapped[str] = mapped_column(String(64), default="家庭成员", nullable=False)
    # bug | idea | recipe
    category: Mapped[str] = mapped_column(String(16), default="bug", index=True, nullable=False)
    page_hint: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # open | done | wontfix
    status: Mapped[str] = mapped_column(String(16), default="open", index=True, nullable=False)
    admin_reply: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
