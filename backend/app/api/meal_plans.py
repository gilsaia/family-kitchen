from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import require_approved_user
from app.core.database import get_db
from app.models.entities import MealPlan, Recipe, User
from app.schemas.kitchen import (
    MealPlanCreate,
    MealPlanOut,
    MealPlanUpdate,
    RandomPickRequest,
    RecipeOut,
)
from app.services.recipe_service import random_pick_recipes

router = APIRouter(prefix="/api/meal-plans", tags=["meal_plans"])


@router.get("", response_model=list[MealPlanOut])
async def list_meal_plans(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> list[MealPlan]:
    today = date.today()
    if start_date is None:
        start_date = today - timedelta(days=today.weekday())
    if end_date is None:
        end_date = start_date + timedelta(days=6)

    res = await db.execute(
        select(MealPlan)
        .options(selectinload(MealPlan.recipe))
        .where(
            MealPlan.household_id == user.household_id,
            MealPlan.plan_date >= start_date,
            MealPlan.plan_date <= end_date,
        )
        .order_by(MealPlan.plan_date.asc(), MealPlan.meal_type.asc(), MealPlan.id.asc())
    )
    return list(res.scalars().all())


@router.post("", response_model=MealPlanOut, status_code=status.HTTP_201_CREATED)
async def create_meal_plan(
    payload: MealPlanCreate,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> MealPlan:
    recipe_res = await db.execute(
        select(Recipe).where(
            Recipe.id == payload.recipe_id,
            or_(Recipe.household_id == user.household_id, Recipe.household_id.is_(None)),
        )
    )
    if recipe_res.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="所选菜谱不存在")

    plan = MealPlan(
        household_id=user.household_id,
        plan_date=payload.plan_date,
        meal_type=payload.meal_type,
        recipe_id=payload.recipe_id,
        servings=payload.servings,
        status="planned",
        note=payload.note,
        added_by=user.id,
    )
    db.add(plan)
    await db.commit()
    res = await db.execute(
        select(MealPlan).options(selectinload(MealPlan.recipe)).where(MealPlan.id == plan.id)
    )
    return res.scalar_one()


@router.patch("/{plan_id}", response_model=MealPlanOut)
async def update_meal_plan(
    plan_id: int,
    payload: MealPlanUpdate,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> MealPlan:
    res = await db.execute(
        select(MealPlan)
        .options(selectinload(MealPlan.recipe))
        .where(MealPlan.id == plan_id, MealPlan.household_id == user.household_id)
    )
    plan = res.scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="菜单计划项不存在")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(plan, field, value)
    await db.commit()
    await db.refresh(plan)
    return plan


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_meal_plan(
    plan_id: int,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    res = await db.execute(
        select(MealPlan).where(MealPlan.id == plan_id, MealPlan.household_id == user.household_id)
    )
    plan = res.scalar_one_or_none()
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="菜单计划项不存在")
    await db.delete(plan)
    await db.commit()


@router.post("/random-pick", response_model=list[RecipeOut])
async def random_pick(
    payload: RandomPickRequest,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> list[Recipe]:
    return await random_pick_recipes(
        db=db,
        household_id=user.household_id,
        count=payload.count,
        prefer_stages=payload.prefer_stages,
        categories=payload.categories,
        exclude_recipe_ids=payload.exclude_recipe_ids,
        plan_date=payload.plan_date,
    )
