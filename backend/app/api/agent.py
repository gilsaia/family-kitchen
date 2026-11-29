from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.deepseek_client import DeepSeekClient
from app.agent.harness import load_all_skills
from app.agent.workflows import execute_agent_task
from app.core.auth import require_ai_user, require_approved_user
from app.core.database import AsyncSessionLocal, get_db
from app.models.entities import AgentTask, CookingLog, Recipe, User
from app.schemas.agent import (
    AgentTaskApplyRequest,
    AgentTaskOut,
    FridgePlanRequest,
    MergeFeedbackRequest,
    ParseRecipeRequest,
    PlanWeekRequest,
    ResearchRecipeRequest,
    SearchRecipesAgentRequest,
    SkillInfoOut,
)
from app.services.recipe_service import fork_recipe_to_household

router = APIRouter(prefix="/api/agent", tags=["agent"])


def get_deepseek_client() -> DeepSeekClient | None:
    """Return None in production so execute_agent_task resolves each household's encrypted BYOK key."""
    return None


def get_background_session_factory():
    return AsyncSessionLocal


@router.get("/skills", response_model=list[SkillInfoOut])
async def list_loaded_skills(
    _user: User = Depends(require_approved_user),
) -> list[SkillInfoOut]:
    """List all standard SKILL.md kitchen skills currently loaded by KitchenHarness."""
    return [
        SkillInfoOut(
            name=s.name,
            description=s.description,
            task_type=s.task_type,
            use_web_search=s.use_web_search,
            use_read_url=s.use_read_url,
            use_thinking=s.use_thinking,
            path=s.path,
        )
        for s in load_all_skills().values()
    ]


async def _enqueue_task(
    *,
    db: AsyncSession,
    background_tasks: BackgroundTasks,
    user: User,
    task_type: str,
    input_payload: dict[str, Any],
    client: DeepSeekClient | None,
    session_factory,
) -> AgentTask:
    # Atomic quota reservation to prevent concurrent overspend
    quota_res = await db.execute(
        update(User)
        .where(
            User.id == user.id,
            User.ai_enabled.is_(True),
            User.monthly_ai_used < User.monthly_ai_quota,
        )
        .values(monthly_ai_used=User.monthly_ai_used + 1)
    )
    if quota_res.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="本月 AI 调用额度已用完或权限已关闭",
        )

    task = AgentTask(
        id=uuid.uuid4().hex,
        household_id=user.household_id,
        user_id=user.id,
        task_type=task_type,
        status="pending",
        input_payload=input_payload,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    background_tasks.add_task(execute_agent_task, task.id, session_factory, client)
    return task


@router.post("/parse-recipe", response_model=AgentTaskOut, status_code=status.HTTP_202_ACCEPTED)
async def create_parse_recipe_task(
    payload: ParseRecipeRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_ai_user),
    db: AsyncSession = Depends(get_db),
    client: DeepSeekClient | None = Depends(get_deepseek_client),
    session_factory=Depends(get_background_session_factory),
) -> AgentTask:
    return await _enqueue_task(
        db=db,
        background_tasks=background_tasks,
        user=user,
        task_type="parse_recipe",
        input_payload=payload.model_dump(mode="json"),
        client=client,
        session_factory=session_factory,
    )


@router.post("/research-recipe", response_model=AgentTaskOut, status_code=status.HTTP_202_ACCEPTED)
async def create_research_recipe_task(
    payload: ResearchRecipeRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_ai_user),
    db: AsyncSession = Depends(get_db),
    client: DeepSeekClient | None = Depends(get_deepseek_client),
    session_factory=Depends(get_background_session_factory),
) -> AgentTask:
    """Deep-search authoritative Chinese recipes (e.g., named chefs) and build a complete recipe draft."""
    return await _enqueue_task(
        db=db,
        background_tasks=background_tasks,
        user=user,
        task_type="research_recipe",
        input_payload=payload.model_dump(mode="json"),
        client=client,
        session_factory=session_factory,
    )


@router.post("/search-recipes", response_model=AgentTaskOut, status_code=status.HTTP_202_ACCEPTED)
async def create_search_recipes_task(
    payload: SearchRecipesAgentRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_ai_user),
    db: AsyncSession = Depends(get_db),
    client: DeepSeekClient | None = Depends(get_deepseek_client),
    session_factory=Depends(get_background_session_factory),
) -> AgentTask:
    return await _enqueue_task(
        db=db,
        background_tasks=background_tasks,
        user=user,
        task_type="search_recipes",
        input_payload=payload.model_dump(mode="json"),
        client=client,
        session_factory=session_factory,
    )


@router.post("/fridge-plan", response_model=AgentTaskOut, status_code=status.HTTP_202_ACCEPTED)
async def create_fridge_plan_task(
    payload: FridgePlanRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_ai_user),
    db: AsyncSession = Depends(get_db),
    client: DeepSeekClient | None = Depends(get_deepseek_client),
    session_factory=Depends(get_background_session_factory),
) -> AgentTask:
    """Reverse-plan zero-waste Chinese home meals from leftover fridge ingredients."""
    return await _enqueue_task(
        db=db,
        background_tasks=background_tasks,
        user=user,
        task_type="fridge_plan",
        input_payload=payload.model_dump(mode="json"),
        client=client,
        session_factory=session_factory,
    )


@router.post("/merge-feedback", response_model=AgentTaskOut, status_code=status.HTTP_202_ACCEPTED)
async def create_merge_feedback_task(
    payload: MergeFeedbackRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_ai_user),
    db: AsyncSession = Depends(get_db),
    client: DeepSeekClient | None = Depends(get_deepseek_client),
    session_factory=Depends(get_background_session_factory),
) -> AgentTask:
    res = await db.execute(
        select(Recipe).where(
            Recipe.id == payload.recipe_id,
            or_(Recipe.household_id == user.household_id, Recipe.household_id.is_(None)),
        )
    )
    if res.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标菜谱不存在")

    return await _enqueue_task(
        db=db,
        background_tasks=background_tasks,
        user=user,
        task_type="merge_feedback",
        input_payload=payload.model_dump(mode="json"),
        client=client,
        session_factory=session_factory,
    )


@router.post("/plan-week", response_model=AgentTaskOut, status_code=status.HTTP_202_ACCEPTED)
async def create_plan_week_task(
    payload: PlanWeekRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_ai_user),
    db: AsyncSession = Depends(get_db),
    client: DeepSeekClient | None = Depends(get_deepseek_client),
    session_factory=Depends(get_background_session_factory),
) -> AgentTask:
    return await _enqueue_task(
        db=db,
        background_tasks=background_tasks,
        user=user,
        task_type="plan_week",
        input_payload=payload.model_dump(mode="json"),
        client=client,
        session_factory=session_factory,
    )


@router.get("/tasks", response_model=list[AgentTaskOut])
async def list_agent_tasks(
    limit: int = Query(default=20, ge=1, le=50),
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> list[AgentTask]:
    res = await db.execute(
        select(AgentTask)
        .where(AgentTask.household_id == user.household_id)
        .order_by(AgentTask.created_at.desc())
        .limit(limit)
    )
    return list(res.scalars().all())


@router.get("/tasks/{task_id}", response_model=AgentTaskOut)
async def get_agent_task(
    task_id: str,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> AgentTask:
    res = await db.execute(
        select(AgentTask).where(
            AgentTask.id == task_id,
            AgentTask.household_id == user.household_id,
        )
    )
    task = res.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    return task


@router.post("/tasks/{task_id}/apply")
async def apply_agent_task(
    task_id: str,
    payload: AgentTaskApplyRequest,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """One-click confirm and save an Agent draft (parse_recipe / research_recipe / merge_feedback)."""
    res = await db.execute(
        select(AgentTask).where(
            AgentTask.id == task_id,
            AgentTask.household_id == user.household_id,
        )
    )
    task = res.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    if task.status != "succeeded" or not task.result_payload:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="任务尚未成功完成，无法应用")

    draft = dict(task.result_payload)
    draft.update(payload.overrides)

    if task.task_type in ("parse_recipe", "research_recipe"):
        extra_meta: dict[str, Any] = {"agent_task_id": task.id}
        if draft.get("sources"):
            extra_meta["sources"] = draft["sources"]
        if draft.get("_harness_meta"):
            extra_meta["harness"] = draft["_harness_meta"]

        recipe = Recipe(
            household_id=user.household_id,
            title=str(draft.get("title") or "未命名菜谱"),
            stage=payload.target_stage,
            source_type="agent",
            source_url=draft.get("source_url"),
            category=str(draft.get("category") or "家常炒菜"),
            cuisine=str(draft.get("cuisine") or "中式家常"),
            prep_minutes=int(draft.get("prep_minutes") or 20),
            difficulty=str(draft.get("difficulty") or "简单"),
            summary=str(draft.get("summary") or ""),
            tags=list(draft.get("tags") or []),
            ingredients=list(draft.get("ingredients") or []),
            steps=list(draft.get("steps") or []),
            key_points=list(draft.get("key_points") or []),
            extra_meta=extra_meta,
            family_notes=str(draft.get("family_notes") or ""),
            version=1,
            created_by=user.id,
        )
        db.add(recipe)
        await db.commit()
        await db.refresh(recipe)
        return {"applied": True, "recipe_id": recipe.id, "version": recipe.version}

    if task.task_type == "merge_feedback":
        recipe_id = int(draft["recipe_id"])
        rec_res = await db.execute(
            select(Recipe).where(
                Recipe.id == recipe_id,
                or_(Recipe.household_id == user.household_id, Recipe.household_id.is_(None)),
            )
        )
        recipe = rec_res.scalar_one_or_none()
        if recipe is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标菜谱不存在")

        if recipe.household_id is None:
            recipe = await fork_recipe_to_household(db, recipe, user.household_id, user.id, target_stage="house")

        recipe.stage = "house"
        if draft.get("ingredients"):
            recipe.ingredients = draft["ingredients"]
        if draft.get("steps"):
            recipe.steps = draft["steps"]
        if draft.get("key_points"):
            recipe.key_points = draft["key_points"]
        if "family_notes" in draft:
            recipe.family_notes = str(draft.get("family_notes") or "")
        recipe.version += 1

        if draft.get("log_id"):
            log_res = await db.execute(
                select(CookingLog).where(
                    CookingLog.id == int(draft["log_id"]),
                    CookingLog.household_id == user.household_id,
                )
            )
            log = log_res.scalar_one_or_none()
            if log:
                log.internalized = True

        await db.commit()
        await db.refresh(recipe)
        return {
            "applied": True,
            "recipe_id": recipe.id,
            "version": recipe.version,
            "changes_summary": draft.get("changes_summary", ""),
        }

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"任务类型 {task.task_type} 不支持一键 apply",
    )
