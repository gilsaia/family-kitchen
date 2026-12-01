from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class IngredientItem(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    amount: str = Field(default="适量", max_length=32)
    unit: str = Field(default="", max_length=16)
    category: str = Field(default="其他", max_length=32)
    is_staple: bool = False
    group: str = Field(default="主料", max_length=32)
    note: str = Field(default="", max_length=128)


class StepItem(BaseModel):
    order: int = Field(..., ge=1)
    title: str = Field(..., min_length=1, max_length=128)
    detail: str = Field(..., min_length=1)
    timer_sec: int = Field(default=0, ge=0)
    image_url: str | None = Field(default=None, max_length=512)


# ---- Users & Household ----
class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    household_id: int
    openid: str
    nickname: str
    avatar_url: str | None = None
    is_super_admin: bool = False
    role: str
    membership_status: str
    ai_enabled: bool
    monthly_ai_quota: int
    monthly_ai_used: int
    quota_month: str
    request_note: str = ""


class UserSelfUpdate(BaseModel):
    nickname: str | None = Field(default=None, min_length=1, max_length=64)
    avatar_url: str | None = Field(default=None, max_length=512)
    request_note: str | None = Field(default=None, max_length=256)


class UserAdminUpdate(BaseModel):
    nickname: str | None = Field(default=None, min_length=1, max_length=64)
    role: Literal["owner", "admin", "member"] | None = None
    membership_status: Literal["pending", "approved", "rejected", "revoked"] | None = None
    ai_enabled: bool | None = None
    monthly_ai_quota: int | None = Field(default=None, ge=0, le=10000)


class UserApproveRequest(BaseModel):
    nickname: str | None = Field(default=None, min_length=1, max_length=64)
    ai_enabled: bool = False
    monthly_ai_quota: int | None = Field(default=None, ge=0, le=10000)


# ---- Recipes ----
class RecipeCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=128)
    stage: Literal["catalog", "candidate", "house"] = "candidate"
    source_type: Literal["howtocook", "cooklikehoc", "agent", "manual"] = "manual"
    source_url: str | None = None
    category: str = Field(default="家常炒菜", max_length=32)
    cuisine: str = Field(default="中式家常", max_length=32)
    prep_minutes: int = Field(default=20, ge=1, le=600)
    difficulty: str = Field(default="简单", max_length=16)
    summary: str = Field(default="", max_length=512)
    cover_url: str | None = None
    tags: list[str] = Field(default_factory=list)
    ingredients: list[IngredientItem] = Field(default_factory=list)
    steps: list[StepItem] = Field(default_factory=list)
    key_points: list[str] = Field(default_factory=list)
    extra_meta: dict[str, Any] = Field(default_factory=dict)
    family_notes: str = ""


class RecipeUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=128)
    stage: Literal["catalog", "candidate", "house"] | None = None
    category: str | None = Field(default=None, max_length=32)
    cuisine: str | None = Field(default=None, max_length=32)
    prep_minutes: int | None = Field(default=None, ge=1, le=600)
    difficulty: str | None = Field(default=None, max_length=16)
    summary: str | None = Field(default=None, max_length=512)
    cover_url: str | None = None
    tags: list[str] | None = None
    ingredients: list[IngredientItem] | None = None
    steps: list[StepItem] | None = None
    key_points: list[str] | None = None
    extra_meta: dict[str, Any] | None = None
    family_notes: str | None = None
    bump_version: bool = False


class CookingLogCreate(BaseModel):
    cooked_on: date = Field(default_factory=date.today)
    rating: int = Field(default=4, ge=1, le=5)
    feedback: str = ""


class CookingLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    household_id: int
    recipe_id: int
    user_id: int | None
    cooked_on: date
    rating: int
    feedback: str
    internalized: bool
    created_at: datetime


class RecipeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    household_id: int | None
    title: str
    stage: str
    source_type: str
    source_url: str | None
    category: str
    cuisine: str
    prep_minutes: int
    difficulty: str
    summary: str
    cover_url: str | None
    tags: list[str]
    ingredients: list[dict[str, Any]]
    steps: list[dict[str, Any]]
    key_points: list[str]
    extra_meta: dict[str, Any]
    family_notes: str
    version: int
    parent_recipe_id: int | None
    created_at: datetime
    updated_at: datetime


class RecipeDetailOut(RecipeOut):
    cooking_logs: list[CookingLogOut] = Field(default_factory=list)


class RecipeListOut(BaseModel):
    total: int
    items: list[RecipeOut]


# ---- Meal Plans ----
class MealPlanCreate(BaseModel):
    plan_date: date
    meal_type: Literal["breakfast", "lunch", "dinner"] = "dinner"
    recipe_id: int
    servings: int = Field(default=2, ge=1, le=20)
    note: str = Field(default="", max_length=256)


class MealPlanUpdate(BaseModel):
    plan_date: date | None = None
    meal_type: Literal["breakfast", "lunch", "dinner"] | None = None
    servings: int | None = Field(default=None, ge=1, le=20)
    status: Literal["planned", "cooked"] | None = None
    note: str | None = Field(default=None, max_length=256)


class MealPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    household_id: int
    plan_date: date
    meal_type: str
    recipe_id: int
    servings: int
    status: str
    note: str
    recipe: RecipeOut


class RandomPickRequest(BaseModel):
    plan_date: date | None = None
    count: int = Field(default=2, ge=1, le=6)
    prefer_stages: list[Literal["catalog", "candidate", "house"]] = Field(
        default_factory=lambda: ["candidate", "house", "catalog"]
    )
    categories: list[str] = Field(default_factory=list)
    exclude_recipe_ids: list[int] = Field(default_factory=list)


# ---- Shopping List ----
class ShoppingGenerateRequest(BaseModel):
    start_date: date
    end_date: date
    week_key: str | None = None


class ShoppingItemCreate(BaseModel):
    week_key: str = Field(..., min_length=1, max_length=32)
    ingredient_name: str = Field(..., min_length=1, max_length=128)
    amount_display: str = Field(default="1份", max_length=128)
    category: str = Field(default="其他", max_length=32)
    is_staple: bool = False


class ShoppingItemUpdate(BaseModel):
    amount_display: str | None = Field(default=None, max_length=128)
    category: str | None = Field(default=None, max_length=32)
    is_staple: bool | None = None
    checked: bool | None = None


class ShoppingItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    household_id: int
    week_key: str
    ingredient_name: str
    amount_display: str
    category: str
    is_staple: bool
    checked: bool
    source_recipes: list[str]


class ShoppingListGroupedOut(BaseModel):
    week_key: str
    fresh_remaining: int
    fresh_groups: dict[str, list[ShoppingItemOut]]
    staples: list[ShoppingItemOut]


# ---- Pantry (Phase 4 reserved, lightweight CRUD ready) ----
class PantryItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    category: str = Field(default="其他", max_length=32)
    stock_level: Literal["plenty", "low", "expiring", "empty"] = "plenty"
    note: str = Field(default="", max_length=256)
    expire_date: date | None = None


class PantryItemUpdate(BaseModel):
    category: str | None = Field(default=None, max_length=32)
    stock_level: Literal["plenty", "low", "expiring", "empty"] | None = None
    note: str | None = Field(default=None, max_length=256)
    expire_date: date | None = None


class PantryItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    household_id: int
    name: str
    category: str
    stock_level: str
    note: str
    expire_date: date | None
    updated_at: datetime
