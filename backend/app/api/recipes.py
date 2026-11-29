from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.auth import require_approved_user
from app.core.database import get_db
from app.models.entities import CookingLog, Recipe, User
from app.schemas.kitchen import (
    CookingLogCreate,
    CookingLogOut,
    RecipeCreate,
    RecipeDetailOut,
    RecipeListOut,
    RecipeOut,
    RecipeUpdate,
)
from app.services.recipe_service import fork_recipe_to_household
from app.services.shopping_service import infer_ingredient_category, is_staple_ingredient

router = APIRouter(prefix="/api/recipes", tags=["recipes"])


def _normalize_ingredients(raw_items: list[dict]) -> list[dict]:
    normalized: list[dict] = []
    for item in raw_items:
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        staple = is_staple_ingredient(name, item.get("is_staple"))
        category = infer_ingredient_category(name, item.get("category"), staple=staple)
        normalized.append(
            {
                "name": name,
                "amount": str(item.get("amount", "适量")).strip() or "适量",
                "unit": str(item.get("unit", "")).strip(),
                "category": category,
                "is_staple": staple,
                "group": str(item.get("group", "主料")).strip() or "主料",
                "note": str(item.get("note", "")).strip(),
            }
        )
    return normalized


@router.get("", response_model=RecipeListOut)
async def list_recipes(
    q: str | None = Query(default=None, description="按菜名、食材、标签搜索"),
    stage: str | None = Query(default=None, description="catalog / candidate / house"),
    category: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> RecipeListOut:
    # Exclude catalog items already forked into this household to prevent duplicate cards
    forked_subq = (
        select(Recipe.parent_recipe_id)
        .where(
            Recipe.household_id == user.household_id,
            Recipe.parent_recipe_id.is_not(None),
        )
        .scalar_subquery()
    )

    conditions = [
        or_(
            Recipe.household_id == user.household_id,
            (Recipe.household_id.is_(None)) & (Recipe.id.not_in(forked_subq)),
        )
    ]
    if stage:
        conditions.append(Recipe.stage == stage)
    if category:
        conditions.append(Recipe.category == category)
    if source_type:
        conditions.append(Recipe.source_type == source_type)
    if q and q.strip():
        kw = f"%{q.strip()}%"
        conditions.append(
            or_(
                Recipe.title.ilike(kw),
                Recipe.summary.ilike(kw),
                Recipe.category.ilike(kw),
                cast(Recipe.tags, String).ilike(kw),
                cast(Recipe.ingredients, String).ilike(kw),
            )
        )

    count_stmt = select(func.count(Recipe.id)).where(*conditions)
    total = int((await db.execute(count_stmt)).scalar() or 0)

    list_stmt = (
        select(Recipe)
        .where(*conditions)
        .order_by(
            # Prioritize household recipes (house > candidate > catalog) then recent updates
            Recipe.household_id.is_(None).asc(),
            Recipe.updated_at.desc(),
            Recipe.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )
    items = list((await db.execute(list_stmt)).scalars().all())
    return RecipeListOut(total=total, items=[RecipeOut.model_validate(i) for i in items])


@router.get("/categories")
async def list_categories(
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    res = await db.execute(
        select(Recipe.category, func.count(Recipe.id))
        .where(or_(Recipe.household_id == user.household_id, Recipe.household_id.is_(None)))
        .group_by(Recipe.category)
        .order_by(func.count(Recipe.id).desc())
    )
    return [{"category": row[0], "count": row[1]} for row in res.all()]


@router.post("", response_model=RecipeOut, status_code=status.HTTP_201_CREATED)
async def create_recipe(
    payload: RecipeCreate,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> Recipe:
    recipe = Recipe(
        household_id=None if payload.stage == "catalog" and user.role == "admin" else user.household_id,
        title=payload.title.strip(),
        stage=payload.stage,
        source_type=payload.source_type,
        source_url=payload.source_url,
        category=payload.category,
        cuisine=payload.cuisine,
        prep_minutes=payload.prep_minutes,
        difficulty=payload.difficulty,
        summary=payload.summary,
        cover_url=payload.cover_url,
        tags=payload.tags,
        ingredients=_normalize_ingredients([i.model_dump() for i in payload.ingredients]),
        steps=[s.model_dump() for s in payload.steps],
        key_points=payload.key_points,
        extra_meta=payload.extra_meta,
        family_notes=payload.family_notes,
        version=1,
        created_by=user.id,
    )
    db.add(recipe)
    await db.commit()
    await db.refresh(recipe)
    return recipe


@router.get("/{recipe_id}", response_model=RecipeDetailOut)
async def get_recipe(
    recipe_id: int,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> Recipe:
    res = await db.execute(
        select(Recipe)
        .options(selectinload(Recipe.cooking_logs))
        .where(
            Recipe.id == recipe_id,
            or_(Recipe.household_id == user.household_id, Recipe.household_id.is_(None)),
        )
    )
    recipe = res.scalar_one_or_none()
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="菜谱不存在")
    recipe.cooking_logs.sort(key=lambda x: (x.cooked_on, x.id), reverse=True)
    return recipe


@router.patch("/{recipe_id}", response_model=RecipeOut)
async def update_recipe(
    recipe_id: int,
    payload: RecipeUpdate,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> Recipe:
    res = await db.execute(
        select(Recipe).where(
            Recipe.id == recipe_id,
            or_(Recipe.household_id == user.household_id, Recipe.household_id.is_(None)),
        )
    )
    recipe = res.scalar_one_or_none()
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="菜谱不存在")

    # Automatically fork shared catalog recipe into household on first edit
    if recipe.household_id is None:
        recipe = await fork_recipe_to_household(
            db, recipe, user.household_id, user.id, target_stage=payload.stage or "house"
        )

    data = payload.model_dump(exclude_unset=True)
    bump = data.pop("bump_version", False)
    if "ingredients" in data and data["ingredients"] is not None:
        data["ingredients"] = _normalize_ingredients(data["ingredients"])

    for field, value in data.items():
        setattr(recipe, field, value)
    if bump:
        recipe.version += 1

    await db.commit()
    await db.refresh(recipe)
    return recipe


@router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_recipe(
    recipe_id: int,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    res = await db.execute(
        select(Recipe).where(Recipe.id == recipe_id, Recipe.household_id == user.household_id)
    )
    recipe = res.scalar_one_or_none()
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到可删除的家庭菜谱")
    await db.delete(recipe)
    await db.commit()


@router.post("/{recipe_id}/fork", response_model=RecipeOut)
async def fork_recipe(
    recipe_id: int,
    target_stage: str = Query(default="candidate", pattern="^(candidate|house)$"),
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> Recipe:
    res = await db.execute(
        select(Recipe).where(
            Recipe.id == recipe_id,
            or_(Recipe.household_id == user.household_id, Recipe.household_id.is_(None)),
        )
    )
    recipe = res.scalar_one_or_none()
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="菜谱不存在")
    return await fork_recipe_to_household(db, recipe, user.household_id, user.id, target_stage=target_stage)


@router.post("/{recipe_id}/logs", response_model=CookingLogOut, status_code=status.HTTP_201_CREATED)
async def create_cooking_log(
    recipe_id: int,
    payload: CookingLogCreate,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> CookingLog:
    res = await db.execute(
        select(Recipe).where(
            Recipe.id == recipe_id,
            or_(Recipe.household_id == user.household_id, Recipe.household_id.is_(None)),
        )
    )
    recipe = res.scalar_one_or_none()
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="菜谱不存在")

    # Practicing a dish promotes it into the household's house recipe collection
    if recipe.household_id is None or recipe.stage != "house":
        recipe = await fork_recipe_to_household(db, recipe, user.household_id, user.id, target_stage="house")

    log = CookingLog(
        household_id=user.household_id,
        recipe_id=recipe.id,
        user_id=user.id,
        cooked_on=payload.cooked_on,
        rating=payload.rating,
        feedback=payload.feedback.strip(),
        internalized=False,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)
    return log
