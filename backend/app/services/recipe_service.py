from __future__ import annotations

import random

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import MealPlan, Recipe


async def fork_recipe_to_household(
    db: AsyncSession,
    source_recipe: Recipe,
    household_id: int,
    user_id: int,
    target_stage: str = "candidate",
) -> Recipe:
    """Fork a shared catalog recipe into a household's candidate or house collection."""
    # Check if this household already forked this catalog recipe
    if source_recipe.household_id is None:
        existing_res = await db.execute(
            select(Recipe).where(
                Recipe.household_id == household_id,
                Recipe.parent_recipe_id == source_recipe.id,
            )
        )
        existing = existing_res.scalar_one_or_none()
        if existing is not None:
            if target_stage == "house" and existing.stage != "house":
                existing.stage = "house"
                await db.commit()
                await db.refresh(existing)
            return existing

        forked = Recipe(
            household_id=household_id,
            title=source_recipe.title,
            stage=target_stage,
            source_type=source_recipe.source_type,
            source_url=source_recipe.source_url,
            category=source_recipe.category,
            cuisine=source_recipe.cuisine,
            prep_minutes=source_recipe.prep_minutes,
            difficulty=source_recipe.difficulty,
            summary=source_recipe.summary,
            cover_url=source_recipe.cover_url,
            tags=list(source_recipe.tags or []),
            ingredients=list(source_recipe.ingredients or []),
            steps=list(source_recipe.steps or []),
            key_points=list(source_recipe.key_points or []),
            extra_meta=dict(source_recipe.extra_meta or {}),
            family_notes=source_recipe.family_notes,
            version=1,
            parent_recipe_id=source_recipe.id,
            created_by=user_id,
        )
        db.add(forked)
        await db.commit()
        await db.refresh(forked)
        return forked

    # Already belongs to the household — update its stage
    source_recipe.stage = target_stage
    await db.commit()
    await db.refresh(source_recipe)
    return source_recipe


async def random_pick_recipes(
    db: AsyncSession,
    household_id: int,
    count: int = 2,
    prefer_stages: list[str] | None = None,
    categories: list[str] | None = None,
    exclude_recipe_ids: list[int] | None = None,
    plan_date=None,
) -> list[Recipe]:
    excluded = set(exclude_recipe_ids or [])
    if plan_date is not None:
        planned_res = await db.execute(
            select(MealPlan.recipe_id).where(
                MealPlan.household_id == household_id,
                MealPlan.plan_date == plan_date,
            )
        )
        excluded.update(planned_res.scalars().all())

    stmt = select(Recipe).where(
        or_(Recipe.household_id == household_id, Recipe.household_id.is_(None))
    )
    if prefer_stages:
        stmt = stmt.where(Recipe.stage.in_(prefer_stages))
    if categories:
        stmt = stmt.where(Recipe.category.in_(categories))
    else:
        stmt = stmt.where(Recipe.category.not_in(["饮品", "酱料", "甜品"]))
    if excluded:
        stmt = stmt.where(Recipe.id.not_in(excluded))

    res = await db.execute(stmt)
    candidates = list(res.scalars().all())

    # Deduplicate catalog recipes already forked into household
    forked_parents = {r.parent_recipe_id for r in candidates if r.household_id == household_id and r.parent_recipe_id}
    candidates = [r for r in candidates if not (r.household_id is None and r.id in forked_parents)]

    if len(candidates) <= count:
        return candidates

    # Slight preference to balance meat/veggie/soup when categories aren't explicitly fixed
    if not categories and count >= 2:
        by_cat: dict[str, list[Recipe]] = {}
        for r in candidates:
            by_cat.setdefault(r.category, []).append(r)
        picked: list[Recipe] = []
        cat_keys = list(by_cat.keys())
        random.shuffle(cat_keys)
        for ck in cat_keys:
            if len(picked) >= count:
                break
            picked.append(random.choice(by_cat[ck]))
        if len(picked) < count:
            remaining = [r for r in candidates if r not in picked]
            picked.extend(random.sample(remaining, min(count - len(picked), len(remaining))))
        return picked

    return random.sample(candidates, count)
