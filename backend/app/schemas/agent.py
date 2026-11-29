from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ParseRecipeRequest(BaseModel):
    raw_text: str = Field(default="", max_length=20000)
    source_url: str | None = Field(default=None, max_length=1000)
    user_notes: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def _require_input(self) -> ParseRecipeRequest:
        if not self.raw_text.strip() and not (self.source_url and self.source_url.strip()):
            raise ValueError("请至少提供菜谱文本或网页链接中的一项")
        return self


class SearchRecipesAgentRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    use_web_search: bool = True
    max_results: int = Field(default=5, ge=1, le=10)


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
