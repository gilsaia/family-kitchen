from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SkillInfoOut(BaseModel):
    name: str
    description: str
    task_type: str
    use_web_search: bool
    use_read_url: bool
    use_thinking: bool
    path: str


class ParseRecipeRequest(BaseModel):
    raw_text: str = Field(default="", max_length=20000)
    source_url: str | None = Field(default=None, max_length=1000)
    user_notes: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def _require_input(self) -> ParseRecipeRequest:
        if not self.raw_text.strip() and not (self.source_url and self.source_url.strip()):
            raise ValueError("请至少提供菜谱文本或网页链接中的一项")
        return self


class ResearchRecipeRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=300, description="如：王刚 回锅肉 / 粤式清蒸鲈鱼 家用版")
    preferences: str = Field(default="", max_length=500, description="如：普通燃气灶、少油少辣")


class SearchRecipesAgentRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    use_web_search: bool = True
    max_results: int = Field(default=5, ge=1, le=10)


class FridgePlanRequest(BaseModel):
    ingredients: list[str] = Field(default_factory=list, max_length=30, description="临时输入的剩余食材列表")
    include_pantry: bool = True
    dish_count: int = Field(default=3, ge=1, le=6)
    preferences: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def _validate_ingredients(self) -> FridgePlanRequest:
        if not self.include_pantry and not [x for x in self.ingredients if x.strip()]:
            raise ValueError("请至少输入一项现有食材，或开启读取冰箱库存")
        return self


class MergeFeedbackRequest(BaseModel):
    recipe_id: int
    log_id: int | None = None
    feedback_text: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def _require_feedback(self) -> MergeFeedbackRequest:
        if self.log_id is None and not self.feedback_text.strip():
            raise ValueError("请提供复盘记录 ID 或具体的实践反馈内容")
        return self


class PlanWeekRequest(BaseModel):
    start_date: date = Field(default_factory=date.today)
    days: int = Field(default=5, ge=1, le=7)
    meals_per_day: list[Literal["breakfast", "lunch", "dinner"]] = Field(
        default_factory=lambda: ["dinner"]
    )
    diners: int = Field(default=2, ge=1, le=12)
    preferences: str = Field(default="", max_length=1000)
    use_reasoner: bool = False


class AgentTaskApplyRequest(BaseModel):
    target_stage: Literal["candidate", "house"] = "candidate"
    overrides: dict[str, Any] = Field(default_factory=dict)


class AgentTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    household_id: int
    user_id: int
    task_type: str
    status: str
    input_payload: dict[str, Any]
    result_payload: dict[str, Any] | None
    error_message: str | None
    total_tokens: int
    created_at: datetime
    updated_at: datetime
