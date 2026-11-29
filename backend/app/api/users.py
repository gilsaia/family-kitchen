from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import get_current_user, require_admin, require_approved_user
from app.core.database import get_db
from app.models.entities import HouseholdMember, User
from app.schemas.kitchen import UserAdminUpdate, UserApproveRequest, UserOut, UserSelfUpdate

router = APIRouter(prefix="/api/users", tags=["users"])


async def _to_user_out(db: AsyncSession, user: User) -> UserOut:
    res = await db.execute(
        select(HouseholdMember).where(
            HouseholdMember.household_id == user.household_id,
            HouseholdMember.user_id == user.id,
        )
    )
    member = res.scalar_one_or_none()
    dto = UserOut.model_validate(user)
    if member is not None:
        dto.role = member.role
        dto.membership_status = member.status
        dto.request_note = member.request_note
    return dto


@router.get("/me", response_model=UserOut)
async def get_me(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    """Allowed for pending users so the UI can show approval status."""
    return await _to_user_out(db, user)


@router.patch("/me", response_model=UserOut)
async def update_me(
    payload: UserSelfUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    """Allowed for pending users so they can set nickname & join request note for admin review."""
    if payload.nickname is not None:
        user.nickname = payload.nickname.strip()
    if payload.avatar_url is not None:
        user.avatar_url = payload.avatar_url
    if payload.request_note is not None:
        res = await db.execute(
            select(HouseholdMember).where(
                HouseholdMember.household_id == user.household_id,
                HouseholdMember.user_id == user.id,
            )
        )
        member = res.scalar_one_or_none()
        if member is not None:
            member.request_note = payload.request_note.strip()
    await db.commit()
    await db.refresh(user)
    return await _to_user_out(db, user)


@router.get("", response_model=list[UserOut])
async def list_household_users(
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> list[UserOut]:
    stmt = (
        select(User, HouseholdMember)
        .join(
            HouseholdMember,
            (HouseholdMember.user_id == User.id)
            & (HouseholdMember.household_id == user.household_id),
        )
        .order_by(User.id.asc())
    )
    if user.role not in ("owner", "admin"):
        stmt = stmt.where(HouseholdMember.status == "approved")

    rows = (await db.execute(stmt)).all()
    results: list[UserOut] = []
    for u, m in rows:
        dto = UserOut.model_validate(u)
        dto.role = m.role
        dto.membership_status = m.status
        dto.request_note = m.request_note
        results.append(dto)
    return results


@router.get("/pending", response_model=list[UserOut])
async def list_pending_users(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[UserOut]:
    rows = (
        await db.execute(
            select(User, HouseholdMember)
            .join(
                HouseholdMember,
                (HouseholdMember.user_id == User.id)
                & (HouseholdMember.household_id == admin.household_id),
            )
            .where(HouseholdMember.status == "pending")
            .order_by(HouseholdMember.created_at.asc())
        )
    ).all()
    results: list[UserOut] = []
    for u, m in rows:
        dto = UserOut.model_validate(u)
        dto.role = m.role
        dto.membership_status = m.status
        dto.request_note = m.request_note
        results.append(dto)
    return results


async def _load_target_member(
    db: AsyncSession, household_id: int, user_id: int
) -> tuple[User, HouseholdMember]:
    row = (
        await db.execute(
            select(User, HouseholdMember)
            .join(
                HouseholdMember,
                (HouseholdMember.user_id == User.id)
                & (HouseholdMember.household_id == household_id),
            )
            .where(User.id == user_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="家庭成员不存在")
    return row[0], row[1]


@router.post("/{user_id}/approve", response_model=UserOut)
async def approve_user(
    user_id: int,
    payload: UserApproveRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    target, member = await _load_target_member(db, admin.household_id, user_id)
    now = datetime.now(UTC)

    member.status = "approved"
    member.reviewed_by = admin.id
    member.reviewed_at = now
    target.membership_status = "approved"
    target.ai_enabled = payload.ai_enabled
    if payload.nickname is not None:
        target.nickname = payload.nickname.strip()
    if payload.monthly_ai_quota is not None:
        target.monthly_ai_quota = payload.monthly_ai_quota

    await db.commit()
    await db.refresh(target)
    return await _to_user_out(db, target)


@router.post("/{user_id}/reject", response_model=UserOut)
async def reject_user(
    user_id: int,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    target, member = await _load_target_member(db, admin.household_id, user_id)
    if target.id == admin.id or member.role == "owner":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不能拒绝管理员或家庭所有者")

    now = datetime.now(UTC)
    member.status = "rejected"
    member.reviewed_by = admin.id
    member.reviewed_at = now
    target.membership_status = "rejected"
    target.ai_enabled = False
    await db.commit()
    await db.refresh(target)
    return await _to_user_out(db, target)


@router.post("/{user_id}/revoke", response_model=UserOut)
async def revoke_user(
    user_id: int,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    """Immediately revoke an approved member's household and AI permissions."""
    target, member = await _load_target_member(db, admin.household_id, user_id)
    if target.id == admin.id or member.role == "owner":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不能移除管理员自己或家庭所有者")

    now = datetime.now(UTC)
    member.status = "revoked"
    member.reviewed_by = admin.id
    member.reviewed_at = now
    target.membership_status = "revoked"
    target.ai_enabled = False
    await db.commit()
    await db.refresh(target)
    return await _to_user_out(db, target)


@router.patch("/{user_id}", response_model=UserOut)
async def admin_update_user(
    user_id: int,
    payload: UserAdminUpdate,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    target, member = await _load_target_member(db, admin.household_id, user_id)
    updates = payload.model_dump(exclude_unset=True)

    if (target.id == admin.id or member.role == "owner") and updates.get("membership_status") in (
        "pending",
        "rejected",
        "revoked",
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不能撤销管理员或家庭所有者的成员资格")

    if "membership_status" in updates:
        member.status = updates["membership_status"]
        member.reviewed_by = admin.id
        member.reviewed_at = datetime.now(UTC)
        target.membership_status = member.status
    if "role" in updates:
        member.role = updates["role"]
        target.role = member.role
    if "nickname" in updates:
        target.nickname = updates["nickname"].strip()
    if "ai_enabled" in updates:
        target.ai_enabled = updates["ai_enabled"]
    if "monthly_ai_quota" in updates:
        target.monthly_ai_quota = updates["monthly_ai_quota"]

    if member.status != "approved":
        target.ai_enabled = False

    await db.commit()
    await db.refresh(target)
    return await _to_user_out(db, target)
