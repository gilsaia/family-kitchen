from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import require_approved_user
from app.core.database import get_db
from app.models.entities import PantryItem, User
from app.schemas.kitchen import PantryItemCreate, PantryItemOut, PantryItemUpdate
from app.services.shopping_service import infer_ingredient_category

router = APIRouter(prefix="/api/pantry", tags=["pantry"])


@router.get("", response_model=list[PantryItemOut])
async def list_pantry_items(
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> list[PantryItem]:
    res = await db.execute(
        select(PantryItem)
        .where(PantryItem.household_id == user.household_id)
        .order_by(PantryItem.expire_date.asc().nullslast(), PantryItem.updated_at.desc())
    )
    return list(res.scalars().all())


@router.post("", response_model=PantryItemOut, status_code=status.HTTP_201_CREATED)
async def create_pantry_item(
    payload: PantryItemCreate,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> PantryItem:
    item = PantryItem(
        household_id=user.household_id,
        name=payload.name.strip(),
        category=infer_ingredient_category(payload.name, payload.category),
        stock_level=payload.stock_level,
        note=payload.note.strip(),
        expire_date=payload.expire_date,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return item


@router.patch("/{item_id}", response_model=PantryItemOut)
async def update_pantry_item(
    item_id: int,
    payload: PantryItemUpdate,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> PantryItem:
    res = await db.execute(
        select(PantryItem).where(
            PantryItem.id == item_id,
            PantryItem.household_id == user.household_id,
        )
    )
    item = res.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="冰箱库存项不存在")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    await db.commit()
    await db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pantry_item(
    item_id: int,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    res = await db.execute(
        select(PantryItem).where(
            PantryItem.id == item_id,
            PantryItem.household_id == user.household_id,
        )
    )
    item = res.scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="冰箱库存项不存在")
    await db.delete(item)
    await db.commit()
