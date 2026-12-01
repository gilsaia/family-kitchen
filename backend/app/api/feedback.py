from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import require_admin, require_approved_user
from app.core.database import get_db
from app.models.entities import FeedbackMessage, User

router = APIRouter(prefix="/api/feedback", tags=["feedback"])


class FeedbackCreate(BaseModel):
    category: Literal["bug", "idea", "recipe"] = "bug"
    page_hint: str = Field(default="", max_length=32)
    content: str = Field(..., min_length=2, max_length=1000)


class FeedbackAdminUpdate(BaseModel):
    status: Literal["open", "done", "wontfix"] | None = None
    admin_reply: str | None = Field(default=None, max_length=500)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    household_id: int
    user_id: int | None = None
    author_nickname: str
    category: str
    page_hint: str
    content: str
    status: str
    admin_reply: str
    created_at: datetime
    updated_at: datetime


class FeedbackListOut(BaseModel):
    open_count: int
    items: list[FeedbackOut]


@router.get("", response_model=FeedbackListOut)
async def list_feedback(
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> FeedbackListOut:
    status_order = case((FeedbackMessage.status == "open", 0), else_=1)
    res = await db.execute(
        select(FeedbackMessage)
        .where(FeedbackMessage.household_id == user.household_id)
        .order_by(status_order.asc(), FeedbackMessage.created_at.desc(), FeedbackMessage.id.desc())
        .limit(100)
    )
    items = list(res.scalars().all())
    open_count = sum(1 for i in items if i.status == "open")
    return FeedbackListOut(
        open_count=open_count,
        items=[FeedbackOut.model_validate(i) for i in items],
    )


@router.post("", response_model=FeedbackOut, status_code=status.HTTP_201_CREATED)
async def create_feedback(
    payload: FeedbackCreate,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> FeedbackMessage:
    msg = FeedbackMessage(
        household_id=user.household_id,
        user_id=user.id,
        author_nickname=user.nickname or "家庭成员",
        category=payload.category,
        page_hint=payload.page_hint.strip(),
        content=payload.content.strip(),
        status="open",
        admin_reply="",
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)
    return msg


@router.patch("/{feedback_id}", response_model=FeedbackOut)
async def update_feedback(
    feedback_id: int,
    payload: FeedbackAdminUpdate,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> FeedbackMessage:
    res = await db.execute(
        select(FeedbackMessage).where(
            FeedbackMessage.id == feedback_id,
            FeedbackMessage.household_id == admin.household_id,
        )
    )
    msg = res.scalar_one_or_none()
    if msg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="留言不存在")
    if payload.status is not None:
        msg.status = payload.status
    if payload.admin_reply is not None:
        msg.admin_reply = payload.admin_reply.strip()
    await db.commit()
    await db.refresh(msg)
    return msg


@router.delete("/{feedback_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_feedback(
    feedback_id: int,
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    res = await db.execute(
        select(FeedbackMessage).where(
            FeedbackMessage.id == feedback_id,
            FeedbackMessage.household_id == user.household_id,
        )
    )
    msg = res.scalar_one_or_none()
    if msg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="留言不存在")
    is_admin = user.role in ("owner", "admin") or user.is_super_admin
    if msg.user_id != user.id and not is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="仅留言本人或管理员可删除")
    await db.delete(msg)
    await db.commit()
