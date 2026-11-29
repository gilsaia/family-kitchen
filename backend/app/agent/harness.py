from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, Field, ValidationError

from app.agent.deepseek_client import DeepSeekClient

logger = logging.getLogger(__name__)

SKILLS_ROOT = Path(__file__).resolve().parents[2] / "skills"

BLOCKED_PAGE_SIGNATURES = (
    "当前环境异常",
    "完成验证后即可继续访问",
    "verify you are human",
    "access denied",
    "请先登录",
    "安全验证",
    "访问过于频繁",
)

TModel = TypeVar("TModel", bound=BaseModel)


# ---- Strict Output Contracts for Completeness Verification ----
class RecipeIngredientContract(BaseModel):
    name: str = Field(..., min_length=1)
    amount: str = "适量"
    unit: str = ""
    category: str = "其他"
    is_staple: bool = False
    group: str = "主料"
    note: str = ""


class RecipeStepContract(BaseModel):
    order: int = Field(default=1, ge=1)
    title: str = Field(..., min_length=1)
    detail: str = Field(..., min_length=2)
    timer_sec: int = Field(default=0, ge=0)


class StructuredRecipeContract(BaseModel):
    title: str = Field(..., min_length=1)
    category: str = "家常炒菜"
    cuisine: str = "中式家常"
    prep_minutes: int = Field(default=20, ge=1, le=600)
    difficulty: str = "简单"
    summary: str = ""
    tags: list[str] = Field(default_factory=list)
    ingredients: list[RecipeIngredientContract] = Field(..., min_length=1)
    steps: list[RecipeStepContract] = Field(..., min_length=1)
    key_points: list[str] = Field(..., min_length=1)
    family_notes: str = ""
    sources: list[dict[str, Any]] = Field(default_factory=list)


class SearchRecommendationContract(BaseModel):
    title: str = Field(..., min_length=1)
    matched_local_recipe_id: int | None = None
    category: str = "家常炒菜"
    prep_minutes: int = Field(default=15, ge=1, le=300)
    reason: str = Field(..., min_length=2)
    source_url: str | None = None
    key_points: list[str] = Field(default_factory=list)


class SearchRecipesContract(BaseModel):
    summary: str = Field(..., min_length=2)
    recommendations: list[SearchRecommendationContract] = Field(..., min_length=1)


class FridgeDishContract(BaseModel):
    title: str = Field(..., min_length=1)
    matched_local_recipe_id: int | None = None
    category: str = "家常炒菜"
    prep_minutes: int = Field(default=20, ge=1, le=300)
    uses_fridge: list[str] = Field(..., min_length=1)
    need_to_buy: list[str] = Field(default_factory=list)
    key_point: str = Field(..., min_length=2)


class FridgePlanContract(BaseModel):
    leftover_summary: str = Field(..., min_length=2)
    dishes: list[FridgeDishContract] = Field(..., min_length=1)
    extra_shopping_list: list[dict[str, Any]] = Field(default_factory=list)


class WeeklyMenuContract(BaseModel):
    planning_notes: str = ""
    reuse_highlights: list[str] = Field(default_factory=list)
    days: list[dict[str, Any]] = Field(..., min_length=1)
    shopping_preview: dict[str, list[str]] = Field(default_factory=dict)


class MergeFeedbackContract(BaseModel):
    changes_summary: str = Field(..., min_length=2)
    ingredients: list[dict[str, Any]] = Field(..., min_length=1)
    steps: list[dict[str, Any]] = Field(..., min_length=1)
    key_points: list[str] = Field(..., min_length=1)
    family_notes: str = ""


@dataclass(frozen=True)
class SkillSpec:
    name: str
    description: str
    task_type: str
    use_web_search: bool
    use_read_url: bool
    use_thinking: bool
    instructions: str
    path: str


def _parse_frontmatter(raw: str) -> tuple[dict[str, str], str]:
    text = raw.lstrip("\ufeff")
    if not text.startswith("---"):
        return {}, text.strip()
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text.strip()
    meta: dict[str, str] = {}
    for line in parts[1].splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        meta[k.strip()] = v.strip()
    return meta, parts[2].strip()


def _to_bool(val: str | None, default: bool = False) -> bool:
    if val is None:
        return default
    return val.strip().lower() in ("true", "1", "yes", "on")


def load_all_skills(skills_root: Path | None = None) -> dict[str, SkillSpec]:
    root = skills_root or SKILLS_ROOT
    specs: dict[str, SkillSpec] = {}
    if not root.is_dir():
        return specs

    for skill_file in sorted(root.glob("*/SKILL.md")):
        meta, body = _parse_frontmatter(skill_file.read_text(encoding="utf-8"))
        name = meta.get("name") or skill_file.parent.name
        specs[name] = SkillSpec(
            name=name,
            description=meta.get("description", ""),
            task_type=meta.get("task_type", name),
            use_web_search=_to_bool(meta.get("use_web_search"), False),
            use_read_url=_to_bool(meta.get("use_read_url"), False),
            use_thinking=_to_bool(meta.get("use_thinking"), False),
            instructions=body,
            path=skill_file.relative_to(root.parent).as_posix(),
        )
    return specs


def get_skill(name: str, skills_root: Path | None = None) -> SkillSpec:
    skills = load_all_skills(skills_root)
    if name not in skills:
        raise ValueError(f"未找到厨房技能定义：{name}")
    return skills[name]


def detect_blocked_page(content: str, url: str = "") -> str | None:
    """Detect anti-bot / login / CAPTCHA pages so we fail cleanly with actionable guidance."""
    trimmed = (content or "").strip()
    lower = trimmed.lower()
    if len(trimmed) < 120 and any(sig.lower() in lower for sig in BLOCKED_PAGE_SIGNATURES):
        return (
            "该网页链接开启了反爬或访问验证（常见于微信公众号、小红书等），无法直接抓取正文。"
            "建议：1) 直接复制菜谱文字粘贴整理；或 2) 使用「名厨/菜名联网研究」直接输入菜名搜索整理。"
        )
    if "mp.weixin.qq.com" in url and ("环境异常" in trimmed or "去验证" in trimmed):
        return (
            "微信公众号原文开启了访问验证，无法直接抓链。"
            "请复制文章中的做法文字粘贴整理，或直接使用「名厨/菜名联网研究」输入菜名搜索。"
        )
    return None


class KitchenHarness:
    """Lightweight Skill-driven execution harness with completeness validation & 1-pass auto-repair."""

    def __init__(self, client: DeepSeekClient, skills_root: Path | None = None) -> None:
        self.client = client
        self.skills_root = skills_root

    async def run_skill(
        self,
        *,
        skill_name: str,
        user_prompt: str,
        contract: type[TModel],
        override_web_search: bool | None = None,
        override_read_url: bool | None = None,
        override_thinking: bool | None = None,
        use_reasoner: bool = False,
        max_repairs: int = 1,
    ) -> tuple[dict[str, Any], int]:
        skill = get_skill(skill_name, self.skills_root)
        enable_search = skill.use_web_search if override_web_search is None else override_web_search
        enable_read_url = skill.use_read_url if override_read_url is None else override_read_url
        enable_thinking = skill.use_thinking if override_thinking is None else override_thinking

        t0 = time.monotonic()
        total_tokens = 0
        attempts = 0
        repaired = False

        # Attempt 1: Execute with skill SOP + configured DeepSeek tools
        attempts += 1
        if enable_search or enable_read_url:
            raw_obj, tokens = await self.client.web_tools_json(
                system_prompt=skill.instructions,
                user_prompt=user_prompt,
                enable_search=enable_search,
                enable_read_url=enable_read_url,
                enable_thinking=enable_thinking,
            )
        else:
            raw_obj, tokens = await self.client.chat_json(
                system_prompt=skill.instructions,
                user_prompt=user_prompt,
                use_reasoner=use_reasoner,
            )
        total_tokens += tokens

        last_err: Exception | None = None
        for repair_round in range(max_repairs + 1):
            try:
                validated = contract.model_validate(raw_obj)
                result = validated.model_dump()
                result["_harness_meta"] = {
                    "skill": skill.name,
                    "attempts": attempts,
                    "repaired": repaired,
                    "elapsed_s": round(time.monotonic() - t0, 2),
                }
                return result, total_tokens
            except ValidationError as exc:
                last_err = exc
                if repair_round >= max_repairs:
                    break
                logger.warning(
                    "Skill '%s' output failed completeness check, triggering repair pass: %s",
                    skill.name,
                    exc.errors()[:3],
                )
                repaired = True
                attempts += 1
                repair_prompt = (
                    f"你上一次返回的 JSON 缺少必填字段或格式不完整，校验报错如下：\n"
                    f"{json.dumps(exc.errors(), ensure_ascii=False)}\n\n"
                    f"上一次草稿：\n{json.dumps(raw_obj, ensure_ascii=False)}\n\n"
                    f"请严格按系统规范补齐缺失字段，重新输出完整、合法的 JSON 对象。"
                )
                raw_obj, fix_tokens = await self.client.chat_json(
                    system_prompt=skill.instructions,
                    user_prompt=repair_prompt,
                )
                total_tokens += fix_tokens

        raise ValueError(f"技能 {skill.name} 输出在自动修复后仍未通过完整性校验：{last_err}")
