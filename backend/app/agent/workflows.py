from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from typing import Any

from sqlalchemy import String, cast, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.deepseek_client import DeepSeekClient
from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.models.entities import AgentTask, CookingLog, HouseholdAIConfig, Recipe
from app.services.shopping_service import infer_ingredient_category, is_staple_ingredient

logger = logging.getLogger(__name__)

PARSE_RECIPE_SYSTEM = """你是专业的中式家庭厨房菜谱结构化助手。
请把用户提供的零散做法、字幕、网页内容整理为标准、可执行、适合家庭做饭的 JSON 对象，严禁输出 JSON 以外的解释文字。
JSON 格式严格如下：
{
  "title": "菜名（简洁明确）",
  "category": "家常炒菜 | 荤菜 | 素菜 | 汤羹 | 水产 | 主食 | 凉拌菜 | 早餐",
  "cuisine": "中式家常 / 川菜 / 湘菜 / 粤菜 等",
  "prep_minutes": 20,
  "difficulty": "简单 | 中等 | 进阶",
  "summary": "一句话风味与口感简介",
  "tags": ["下饭", "快手"],
  "ingredients": [
    {"name": "猪里脊肉", "amount": "250", "unit": "g", "category": "肉禽蛋", "is_staple": false, "group": "主料", "note": "横纹切丝"}
  ],
  "steps": [
    {"order": 1, "title": "切丝上浆", "detail": "具体操作说明", "timer_sec": 600}
  ],
  "key_points": ["火候、油温、下料顺序或防翻车关键点"],
  "family_notes": "若有用户特殊忌口或备注写在这里，否则空字符串"
}
要求：
1. 油、盐、生抽、老抽、料酒、蚝油、淀粉、白糖、花椒、胡椒粉等常备基础调料将 is_staple 设为 true。
2. 步骤里出现明确腌制/炖煮/焖/炒制时间时换算为秒填入 timer_sec，否则为 0。
3. key_points 提炼 2~5 条最影响成败的实用要点。"""

SEARCH_RECIPES_SYSTEM = """你是家庭中式厨房选菜顾问。请结合提供的「家中已有菜谱候选」以及联网搜索结果（如已启用），按用户需求推荐最合适的 3~5 道菜。
严禁输出 JSON 以外的文字，严格按以下 JSON 格式返回：
{
  "summary": "一句话推荐思路",
  "recommendations": [
    {
      "title": "菜名",
      "matched_local_recipe_id": null,
      "category": "家常炒菜",
      "prep_minutes": 15,
      "reason": "推荐理由（贴合用户口味/耗时/少油等要求）",
      "source_url": null,
      "key_points": ["核心做法亮点1", "核心做法亮点2"]
    }
  ]
}
如果推荐的菜已在本地菜谱列表中，请把对应的 id 填入 matched_local_recipe_id。"""

MERGE_FEEDBACK_SYSTEM = """你是家庭私房菜谱版本迭代助手。
用户刚刚按已有菜谱实际做了一次菜，并写下了复盘反馈。请把反馈自然、精准地融合进菜谱的食材配比、步骤细节、火候关键点和 family_notes 中，保留原有正确步骤。
严禁输出 JSON 以外的文字，严格返回如下 JSON：
{
  "changes_summary": "一句话总结本次为家庭版调整了哪些关键点",
  "ingredients": [...],
  "steps": [...],
  "key_points": [...],
  "family_notes": "更新后的家庭专属备注"
}"""

PLAN_WEEK_SYSTEM = """你是家庭一周菜单营养与买菜统筹顾问。
请结合家庭候选/私房菜谱与偏好，合理安排多日菜单：
1. 尽量做到每餐荤素搭配、口味不单调；
2. 尽量提高食材复用率（减少买菜浪费）；
3. 优先选用已提供的菜谱（填入 recipe_id），若确实不够可补充少量常见家常菜（recipe_id 为 null）。
严禁输出 JSON 以外的文字，严格返回如下 JSON：
{
  "planning_notes": "本周搭配思路与食材复用亮点",
  "days": [
    {
      "plan_date": "YYYY-MM-DD",
      "meals": [
        {
          "meal_type": "dinner",
          "dishes": [
            {"recipe_id": 1, "title": "青椒肉丝", "category": "家常炒菜", "reason": "快手下饭"}
          ]
        }
      ]
    }
  ]
}"""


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

    return {
        "title": str(raw.get("title") or "未命名菜谱").strip()[:128],
        "category": str(raw.get("category") or "家常炒菜").strip()[:32],
        "cuisine": str(raw.get("cuisine") or "中式家常").strip()[:32],
        "prep_minutes": max(1, min(600, int(raw.get("prep_minutes") or 20))),
        "difficulty": str(raw.get("difficulty") or "简单").strip()[:16],
        "summary": str(raw.get("summary") or "").strip()[:512],
        "source_url": source_url,
        "tags": [str(t).strip() for t in (raw.get("tags") or []) if str(t).strip()][:10],
        "ingredients": ingredients,
        "steps": steps,
        "key_points": [str(k).strip() for k in (raw.get("key_points") or []) if str(k).strip()][:8],
        "family_notes": str(raw.get("family_notes") or "").strip(),
    }


async def run_parse_recipe_workflow(
    client: DeepSeekClient,
    payload: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    raw_text = (payload.get("raw_text") or "").strip()
    source_url = (payload.get("source_url") or "").strip() or None
    user_notes = (payload.get("user_notes") or "").strip()

    if source_url and not raw_text:
        # Try DeepSeek native Fetch API first; if unavailable, ask native web_tools_json to read_url directly
        try:
            raw_text = await client.fetch_url_markdown(source_url)
        except Exception as exc:
            logger.info("Direct fetch_url_markdown fallback to web_tools_json: %s", exc)
            prompt = f"请读取以下链接中的菜谱内容并整理成标准 JSON：\n链接：{source_url}\n用户补充：{user_notes or '无'}"
            parsed, tokens = await client.web_tools_json(
                system_prompt=PARSE_RECIPE_SYSTEM,
                user_prompt=prompt,
                enable_search=False,
                enable_read_url=True,
            )
            return _normalize_parsed_recipe(parsed, source_url=source_url), tokens

    user_prompt = f"原始菜谱文本：\n{raw_text[:12000]}"
    if source_url:
        user_prompt += f"\n\n来源链接：{source_url}"
    if user_notes:
        user_prompt += f"\n\n家庭特殊要求/备注：{user_notes}"

    parsed, tokens = await client.chat_json(
        system_prompt=PARSE_RECIPE_SYSTEM,
        user_prompt=user_prompt,
    )
    return _normalize_parsed_recipe(parsed, source_url=source_url), tokens


async def run_search_recipes_workflow(
    client: DeepSeekClient,
    db: AsyncSession,
    household_id: int,
    payload: dict[str, Any],
) -> tuple[dict[str, Any], int]:
    query = str(payload.get("query") or "").strip()
    use_web = bool(payload.get("use_web_search", True))
    max_results = int(payload.get("max_results") or 5)

    # Search local PostgreSQL recipes first as high-signal candidates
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

    if use_web:
        result, tokens = await client.web_tools_json(
            system_prompt=SEARCH_RECIPES_SYSTEM,
            user_prompt=user_prompt,
            enable_search=True,
            enable_read_url=False,
        )
    else:
        result, tokens = await client.chat_json(
            system_prompt=SEARCH_RECIPES_SYSTEM,
            user_prompt=user_prompt,
        )
    return result, tokens


async def run_merge_feedback_workflow(
    client: DeepSeekClient,
    db: AsyncSession,
    household_id: int,
    payload: dict[str, Any],
) -> tuple[dict[str, Any], int]:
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

    result, tokens = await client.chat_json(
        system_prompt=MERGE_FEEDBACK_SYSTEM,
        user_prompt=user_prompt,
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
    result, tokens = await client.chat_json(
        system_prompt=PLAN_WEEK_SYSTEM,
        user_prompt=user_prompt,
        use_reasoner=use_reasoner,
    )
    return result, tokens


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
    """Background coroutine executing an AgentTask and persisting status/results."""
    async with session_factory() as db:
        res = await db.execute(select(AgentTask).where(AgentTask.id == task_id))
        task = res.scalar_one_or_none()
        if task is None:
            return

        task.status = "running"
        await db.commit()

        try:
            ds_client = client if client is not None else await resolve_household_deepseek_client(db, task.household_id)
            if task.task_type == "parse_recipe":
                result, tokens = await run_parse_recipe_workflow(ds_client, task.input_payload)
            elif task.task_type == "search_recipes":
                result, tokens = await run_search_recipes_workflow(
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
