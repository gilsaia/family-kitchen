from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from typing import Any

from sqlalchemy import String, cast, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.deepseek_client import DeepSeekClient
from app.agent.harness import (
    FridgePlanContract,
    KitchenHarness,
    MergeFeedbackContract,
    SearchRecipesContract,
    StructuredRecipeContract,
    WeeklyMenuContract,
    detect_blocked_page,
)
from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.models.entities import (
    AgentTask,
    CookingLog,
    HouseholdAIConfig,
    PantryItem,
    Recipe,
)
from app.services.shopping_service import infer_ingredient_category, is_staple_ingredient

logger = logging.getLogger(__name__)


def _normalize_parsed_recipe(raw: dict[str, Any], source_url: str | None = None) -> dict[str, Any]:
    ingredients: list[dict[str, Any]] = []
    for ing in raw.get("ingredients") or []:
        if not isinstance(ing, dict):
            continue
        name = str(ing.get("name", "")).strip()
        if not name:
            continue
        staple = is_staple_ingredient(name, ing.get("is_staple"))
        cat = infer_ingredient_category(name, ing.get("category"), staple=staple)
        ingredients.append(
            {
                "name": name,
                "amount": str(ing.get("amount", "适量")).strip() or "适量",
                "unit": str(ing.get("unit", "")).strip(),
                "category": cat,
                "is_staple": staple,
                "group": str(ing.get("group", "基础调料" if staple else "主配料")).strip(),
                "note": str(ing.get("note", "")).strip(),
            }
        )

    steps: list[dict[str, Any]] = []
    for idx, st in enumerate(raw.get("steps") or [], start=1):
        if not isinstance(st, dict):
            continue
        detail = str(st.get("detail", "")).strip()
        if not detail:
            continue
        steps.append(
            {
                "order": int(st.get("order") or idx),
                "title": str(st.get("title") or f"步骤 {idx}").strip()[:120],
                "detail": detail,
                "timer_sec": max(0, int(st.get("timer_sec") or 0)),
            }
        )

    normalized: dict[str, Any] = {
        "title": str(raw.get("title") or "未命名菜谱").strip()[:128],
        "category": str(raw.get("category") or "家常炒菜").strip()[:32],
        "cuisine": str(raw.get("cuisine") or "中式家常").strip()[:32],
        "prep_minutes": max(1, min(600, int(raw.get("prep_minutes") or 20))),
        "difficulty": str(raw.get("difficulty") or "简单").strip()[:16],
        "summary": str(raw.get("summary") or "").strip()[:512],
        "source_url": source_url or raw.get("source_url"),
        "tags": [str(t).strip() for t in (raw.get("tags") or []) if str(t).strip()][:10],
        "ingredients": ingredients,
        "steps": steps,
        "key_points": [str(k).strip() for k in (raw.get("key_points") or []) if str(k).strip()][:8],
        "family_notes": str(raw.get("family_notes") or "").strip(),
    }
    if raw.get("sources"):
        normalized["sources"] = raw["sources"]
    if raw.get("_harness_meta"):
        normalized["_harness_meta"] = raw["_harness_meta"]
    return normalized


async def run_parse_recipe_workflow(
    client: DeepSeekClient,
    payload: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    harness = KitchenHarness(client)
    raw_text = (payload.get("raw_text") or "").strip()
    source_url = (payload.get("source_url") or "").strip() or None
    user_notes = (payload.get("user_notes") or "").strip()

    if source_url and not raw_text:
        try:
            fetched = await client.fetch_url_markdown(source_url)
            blocked_reason = detect_blocked_page(fetched, source_url)
            if blocked_reason:
                raise ValueError(blocked_reason)
            raw_text = fetched
        except ValueError:
            raise
        except Exception as exc:
            logger.info("Direct fetch_url_markdown fallback to read_url skill: %s", exc)
            prompt = f"请读取以下链接中的菜谱内容并整理成标准 JSON：\n链接：{source_url}\n用户补充：{user_notes or '无'}"
            parsed, tokens = await harness.run_skill(
                skill_name="recipe-parse",
                user_prompt=prompt,
                contract=StructuredRecipeContract,
                override_web_search=False,
                override_read_url=True,
            )
            return _normalize_parsed_recipe(parsed, source_url=source_url), tokens

    user_prompt = f"原始菜谱文本：\n{raw_text[:12000]}"
    if source_url:
        user_prompt += f"\n\n来源链接：{source_url}"
    if user_notes:
        user_prompt += f"\n\n家庭特殊要求/备注：{user_notes}"

    parsed, tokens = await harness.run_skill(
        skill_name="recipe-parse",
        user_prompt=user_prompt,
        contract=StructuredRecipeContract,
        override_web_search=False,
        override_read_url=False,
    )
    return _normalize_parsed_recipe(parsed, source_url=source_url), tokens


async def run_research_recipe_workflow(
    client: DeepSeekClient,
    payload: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    harness = KitchenHarness(client)
    topic = str(payload.get("topic") or "").strip()
    preferences = str(payload.get("preferences") or "").strip()

    user_prompt = (
        f"请深度搜索并整理菜谱：{topic}\n"
        f"家庭厨房偏好与限制：{preferences or '普通家用燃气灶，清晰克数配比，少翻车'}\n"
        "请给出完整可直接入库的结构化菜谱 JSON，并附上参考来源列表（sources）。"
    )
    parsed, tokens = await harness.run_skill(
        skill_name="recipe-research",
        user_prompt=user_prompt,
        contract=StructuredRecipeContract,
    )
    first_source_url = None
    if parsed.get("sources") and isinstance(parsed["sources"], list):
        first_source_url = parsed["sources"][0].get("url")
    return _normalize_parsed_recipe(parsed, source_url=first_source_url), tokens


async def run_search_recipes_workflow(
    client: DeepSeekClient,
    db: AsyncSession,
    household_id: int,
    payload: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    harness = KitchenHarness(client)
    query = str(payload.get("query") or "").strip()
    use_web = bool(payload.get("use_web_search", True))
    max_results = int(payload.get("max_results") or 5)

    tokens_kw = [w for w in query.replace("，", " ").replace(",", " ").split() if len(w) >= 2]
    stmt = select(Recipe).where(
        or_(Recipe.household_id == household_id, Recipe.household_id.is_(None))
    )
    if tokens_kw:
        or_clauses = []
        for kw in tokens_kw[:4]:
            like = f"%{kw}%"
            or_clauses.extend(
                [
                    Recipe.title.ilike(like),
                    Recipe.category.ilike(like),
                    cast(Recipe.tags, String).ilike(like),
                    cast(Recipe.ingredients, String).ilike(like),
                ]
            )
        stmt = stmt.where(or_(*or_clauses))
    stmt = stmt.order_by(Recipe.household_id.is_(None).asc(), Recipe.updated_at.desc()).limit(25)
    local_recipes = list((await db.execute(stmt)).scalars().all())

    local_context = [
        {
            "id": r.id,
            "title": r.title,
            "stage": r.stage,
            "category": r.category,
            "prep_minutes": r.prep_minutes,
            "tags": r.tags,
        }
        for r in local_recipes
    ]

    user_prompt = (
        f"用户找菜需求：{query}\n"
        f"最多返回 {max_results} 道推荐。\n\n"
        f"家中本地菜谱库匹配候选（优先参考）：\n{json.dumps(local_context, ensure_ascii=False)}"
    )

    return await harness.run_skill(
        skill_name="recipe-search",
        user_prompt=user_prompt,
        contract=SearchRecipesContract,
        override_web_search=use_web,
        override_read_url=False,
    )


async def run_fridge_plan_workflow(
    client: DeepSeekClient,
    db: AsyncSession,
    household_id: int,
    payload: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    harness = KitchenHarness(client)
    ingredients = [str(x).strip() for x in (payload.get("ingredients") or []) if str(x).strip()]
    include_pantry = bool(payload.get("include_pantry", True))
    dish_count = int(payload.get("dish_count") or 3)
    preferences = str(payload.get("preferences") or "").strip()

    if include_pantry:
        pantry_res = await db.execute(
            select(PantryItem).where(
                PantryItem.household_id == household_id,
                PantryItem.stock_level.in_(("plenty", "low", "expiring")),
            )
        )
        for item in pantry_res.scalars().all():
            label = f"{item.name}（{'快过期优先用' if item.stock_level == 'expiring' else item.stock_level}）"
            if label not in ingredients:
                ingredients.append(label)

    if not ingredients:
        raise ValueError("冰箱库存和手动输入的剩余食材均为空，请先输入至少一种剩余食材")

    # Surface local recipes that match any leftover ingredient
    stmt = (
        select(Recipe)
        .where(or_(Recipe.household_id == household_id, Recipe.household_id.is_(None)))
        .order_by(Recipe.household_id.is_(None).asc(), Recipe.updated_at.desc())
        .limit(40)
    )
    local_pool = [
        {"id": r.id, "title": r.title, "category": r.category, "prep_minutes": r.prep_minutes}
        for r in (await db.execute(stmt)).scalars().all()
    ]

    user_prompt = (
        f"家里现有剩余食材：{', '.join(ingredients)}\n"
        f"期望规划菜数：{dish_count} 道中式家常菜（建议包含汤或炖菜方便消化余料）\n"
        f"家庭口味偏好：{preferences or '家常下饭、少浪费、尽量少补买'}\n\n"
        f"家中部分菜谱参考：\n{json.dumps(local_pool, ensure_ascii=False)}"
    )
    return await harness.run_skill(
        skill_name="fridge-leftover",
        user_prompt=user_prompt,
        contract=FridgePlanContract,
    )


async def run_merge_feedback_workflow(
    client: DeepSeekClient,
    db: AsyncSession,
    household_id: int,
    payload: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    harness = KitchenHarness(client)
    recipe_id = int(payload["recipe_id"])
    res = await db.execute(
        select(Recipe).where(
            Recipe.id == recipe_id,
            or_(Recipe.household_id == household_id, Recipe.household_id.is_(None)),
        )
    )
    recipe = res.scalar_one_or_none()
    if recipe is None:
        raise ValueError(f"菜谱 ID={recipe_id} 不存在")

    feedback_text = str(payload.get("feedback_text") or "").strip()
    log_id = payload.get("log_id")
    if log_id is not None:
        log_res = await db.execute(
            select(CookingLog).where(
                CookingLog.id == int(log_id),
                CookingLog.household_id == household_id,
            )
        )
        log = log_res.scalar_one_or_none()
        if log and log.feedback:
            feedback_text = f"{log.feedback}\n{feedback_text}".strip()

    current_snapshot = {
        "title": recipe.title,
        "version": recipe.version,
        "ingredients": recipe.ingredients,
        "steps": recipe.steps,
        "key_points": recipe.key_points,
        "family_notes": recipe.family_notes,
    }
    user_prompt = (
        f"当前菜谱（V{recipe.version}）：\n{json.dumps(current_snapshot, ensure_ascii=False)}\n\n"
        f"本次实践复盘反馈：\n{feedback_text}"
    )

    result, tokens = await harness.run_skill(
        skill_name="feedback-merge",
        user_prompt=user_prompt,
        contract=MergeFeedbackContract,
    )
    result["recipe_id"] = recipe.id
    result["log_id"] = log_id
    return result, tokens


async def run_plan_week_workflow(
    client: DeepSeekClient,
    db: AsyncSession,
    household_id: int,
    payload: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    harness = KitchenHarness(client)
    start_date_str = str(payload.get("start_date") or date.today().isoformat())
    start_dt = date.fromisoformat(start_date_str)
    days = int(payload.get("days") or 5)
    dates = [(start_dt + timedelta(days=i)).isoformat() for i in range(days)]
    meals_per_day = payload.get("meals_per_day") or ["dinner"]
    diners = int(payload.get("diners") or 2)
    preferences = str(payload.get("preferences") or "").strip()
    use_reasoner = bool(payload.get("use_reasoner", False))

    stmt = (
        select(Recipe)
        .where(or_(Recipe.household_id == household_id, Recipe.household_id.is_(None)))
        .order_by(Recipe.household_id.is_(None).asc(), Recipe.updated_at.desc())
        .limit(80)
    )
    pool = list((await db.execute(stmt)).scalars().all())
    pool_summary = [
        {
            "id": r.id,
            "title": r.title,
            "stage": r.stage,
            "category": r.category,
            "prep_minutes": r.prep_minutes,
            "main_ingredients": [i.get("name") for i in (r.ingredients or []) if not i.get("is_staple")][:5],
        }
        for r in pool
    ]

    user_prompt = (
        f"排期日期：{dates}\n"
        f"每天需要安排的餐次：{meals_per_day}\n"
        f"用餐人数：{diners} 人\n"
        f"家庭口味与偏好：{preferences or '家常中式炒菜为主，荤素汤均衡，快手少油'}\n\n"
        f"可用菜谱池：\n{json.dumps(pool_summary, ensure_ascii=False)}"
    )
    return await harness.run_skill(
        skill_name="weekly-menu",
        user_prompt=user_prompt,
        contract=WeeklyMenuContract,
        use_reasoner=use_reasoner,
    )


async def resolve_household_deepseek_client(
    db: AsyncSession,
    household_id: int,
) -> DeepSeekClient:
    """Resolve per-household encrypted BYOK API key first; fallback to server env only for default household."""
    res = await db.execute(
        select(HouseholdAIConfig).where(HouseholdAIConfig.household_id == household_id)
    )
    cfg = res.scalar_one_or_none()
    if cfg and cfg.encrypted_api_key:
        plain_key = decrypt_secret(cfg.encrypted_api_key)
        return DeepSeekClient(
            api_key=plain_key,
            base_url=cfg.base_url,
            chat_model=cfg.chat_model,
            web_model=cfg.web_model,
            reasoner_model=cfg.reasoner_model,
        )

    settings = get_settings()
    if household_id == 1 and settings.deepseek_api_key.strip():
        return DeepSeekClient()

    return DeepSeekClient(api_key="")


async def execute_agent_task(
    task_id: str,
    session_factory,
    client: DeepSeekClient | None = None,
) -> None:
    """Background coroutine executing an AgentTask through KitchenHarness and persisting results."""
    async with session_factory() as db:
        res = await db.execute(select(AgentTask).where(AgentTask.id == task_id))
        task = res.scalar_one_or_none()
        if task is None:
            return

        task.status = "running"
        await db.commit()

        try:
            ds_client = (
                client
                if client is not None
                else await resolve_household_deepseek_client(db, task.household_id)
            )
            if task.task_type == "parse_recipe":
                result, tokens = await run_parse_recipe_workflow(ds_client, task.input_payload)
            elif task.task_type == "research_recipe":
                result, tokens = await run_research_recipe_workflow(ds_client, task.input_payload)
            elif task.task_type == "search_recipes":
                result, tokens = await run_search_recipes_workflow(
                    ds_client, db, task.household_id, task.input_payload
                )
            elif task.task_type == "fridge_plan":
                result, tokens = await run_fridge_plan_workflow(
                    ds_client, db, task.household_id, task.input_payload
                )
            elif task.task_type == "merge_feedback":
                result, tokens = await run_merge_feedback_workflow(
                    ds_client, db, task.household_id, task.input_payload
                )
            elif task.task_type == "plan_week":
                result, tokens = await run_plan_week_workflow(
                    ds_client, db, task.household_id, task.input_payload
                )
            else:
                raise ValueError(f"不支持的 Agent 任务类型：{task.task_type}")

            task.status = "succeeded"
            task.result_payload = result
            task.total_tokens = tokens
            task.error_message = None
        except Exception as exc:
            logger.exception("Agent task %s failed", task_id)
            task.status = "failed"
            task.error_message = str(exc)

        await db.commit()
