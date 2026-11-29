from __future__ import annotations

from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import require_approved_user
from app.core.database import get_db
from app.models.entities import ShoppingItem, User
from app.schemas.kitchen import (
    ShoppingGenerateRequest,
    ShoppingItemCreate,
    ShoppingItemOut,
    ShoppingItemUpdate,
    ShoppingListGroupedOut,
)
from app.services.shopping_service import (
    generate_shopping_list_from_plans,
    infer_ingredient_category,
    is_staple_ingredient,
    normalize_week_key,
)

router = APIRouter(prefix="/api/shopping", tags=["shopping"])

CATEGORY_ORDER = ["肉禽蛋", "水产", "蔬菜", "豆制品", "主食干货", "其他"]


async def _load_grouped_list(db: AsyncSession, household_id: int, week_key: str) -> ShoppingListGroupedOut:
    res = await db.execute(
        select(ShoppingItem)
        .where(
            ShoppingItem.household_id == household_id,
            ShoppingItem.week_key == week_key,
        )
        .order_by(ShoppingItem.checked.asc(), ShoppingItem.id.asc())
    )
    items = list(res.scalars().all())

    raw_groups: dict[str, list[ShoppingItemOut]] = defaultdict(list)
    staples: list[ShoppingItemOut] = []
    fresh_remaining = 0

    for item in items:
        dto = ShoppingItemOut.model_validate(item)
        if item.is_staple:
            staples.append(dto)
        else:
            raw_groups[item.category].append(dto)
            if not item.checked:
                fresh_remaining += 1

    ordered_groups: dict[str, list[ShoppingItemOut]] = {}
    for cat in CATEGORY_ORDER:
        if raw_groups.get(cat):
            ordered_groups[cat] = raw_groups[cat]
    for cat, lst in raw_groups.items():
        if cat not in ordered_groups and lst:
            ordered_groups[cat] = lst

    return ShoppingListGroupedOut(
        week_key=week_key,
        fresh_remaining=fresh_remaining,
        fresh_groups=ordered_groups,
        staples=staples,
    )


@router.get("", response_model=ShoppingListGroupedOut)
async def get_shopping_list(
    week_key: str | None = Query(default=None),
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> ShoppingListGroupedOut:
    today = date.today()
    resolved_key = normalize_week_key(today, today, week_key)
    return await _load_grouped_list(db, user.household_id, resolved_key)


@router.post("/generate", response_model=ShoppingListGroupedOut)
async def generate_shopping_list(
    payload: ShoppingGenerateRequest,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> ShoppingListGroupedOut:
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="结束日期不能早于开始日期")
    week_key = await generate_shopping_list_from_plans(
        db=db,
        household_id=user.household_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        custom_week_key=payload.week_key,
    )
    return await _load_grouped_list(db, user.household_id, week_key)


@router.post("/items", response_model=ShoppingItemOut, status_code=status.HTTP_201_CREATED)
async def add_shopping_item(
    payload: ShoppingItemCreate,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> ShoppingItem:
    staple = is_staple_ingredient(payload.ingredient_name, payload.is_staple)
    category = infer_ingredient_category(payload.ingredient_name, payload.category, staple=staple)
    item = ShoppingItem(
        household_id=user.household_id,
        week_key=payload.week_key.strip(),
        ingredient_name=payload.ingredient_name.strip(),
        amount_display=payload.amount_display.strip() or "1份",
        category=category,
        is_staple=staple,
        checked=False,
        source_recipes=["手动加购"],
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


@router.patch("/items/{item_id}", response_model=ShoppingItemOut)
async def update_shopping_item(
    item_id: int,
    payload: ShoppingItemUpdate,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> ShoppingItem:
    res = await db.execute(
        select(ShoppingItem).where(
            ShoppingItem.id == item_id,
            ShoppingItem.household_id == user.household_id,
        )
    )
    item = res.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="买菜清单项不存在")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    await db.commit()
    await db.refresh(item)
    return item


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_shopping_item(
    item_id: int,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    res = await db.execute(
        select(ShoppingItem).where(
            ShoppingItem.id == item_id,
            ShoppingItem.household_id == user.household_id,
        )
    )
    item = res.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="买菜清单项不存在")
    await db.delete(item)
    await db.commit()
