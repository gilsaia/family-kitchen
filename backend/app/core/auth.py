from __future__ import annotations

from datetime import UTC, datetime

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db, run_with_db_retry
from app.models.entities import Household, HouseholdMember, User


def _current_month_str() -> str:
    return datetime.now(UTC).strftime("%Y-%m")


async def ensure_default_household(db: AsyncSession) -> Household:
    """v1 only supports the single default household (id=1); no create-household API."""
    settings = get_settings()
    res = await db.execute(select(Household).order_by(Household.id.asc()).limit(1))
    household = res.scalar_one_or_none()
    if household is None:
        household = Household(name=settings.default_household_name, invite_code="HOME01")
        db.add(household)
        await db.flush()
    return household


async def ensure_membership_record(
    db: AsyncSession,
    user: User,
    *,
    is_admin: bool,
) -> HouseholdMember:
    res = await db.execute(
        select(HouseholdMember).where(
            HouseholdMember.household_id == user.household_id,
            HouseholdMember.user_id == user.id,
        )
    )
    member = res.scalar_one_or_none()
    if member is None:
        member = HouseholdMember(
            household_id=user.household_id,
            user_id=user.id,
            role="owner" if is_admin else "member",
            status="approved" if is_admin else "pending",
        )
        db.add(member)
        await db.flush()
    elif is_admin and (member.status != "approved" or member.role not in ("owner", "admin")):
        member.role = "owner"
        member.status = "approved"
    return member


async def get_current_user(
    x_wx_openid: str | None = Header(default=None, alias="x-wx-openid"),
    x_dev_openid: str | None = Header(default=None, alias="x-dev-openid"),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Fail-closed identity resolver: prod strictly requires gateway-injected x-wx-openid."""
    settings = get_settings()

    openid = (x_wx_openid or "").strip()
    # Hard fail-closed guard: NEVER honor dev fallback outside app_env == "dev"
    if not openid and settings.app_env == "dev" and settings.allow_dev_openid_fallback:
        openid = (x_dev_openid or settings.dev_default_openid or "").strip()

    if not openid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少微信用户身份标识（x-wx-openid）",
        )

    async def _fetch_or_create() -> User:
        res = await db.execute(select(User).where(User.openid == openid))
        user = res.scalar_one_or_none()
        month_str = _current_month_str()
        is_admin = openid in settings.admin_openid_set

        if user is None:
            household = await ensure_default_household(db)
            user = User(
                household_id=household.id,
                openid=openid,
                nickname="厨房管理员" if is_admin else "待审批新成员",
                is_super_admin=is_admin,
                role="owner" if is_admin else "member",
                membership_status="approved" if is_admin else "pending",
                ai_enabled=is_admin,
                monthly_ai_quota=settings.default_monthly_ai_quota,
                monthly_ai_used=0,
                quota_month=month_str,
            )
            db.add(user)
            await db.flush()
            await ensure_membership_record(db, user, is_admin=is_admin)
            await db.commit()
            await db.refresh(user)
            return user

        member = await ensure_membership_record(db, user, is_admin=is_admin)
        changed = False
        if is_admin and not user.is_super_admin:
            user.is_super_admin = True
            user.ai_enabled = True
            changed = True
        if user.membership_status != member.status:
            user.membership_status = member.status
            changed = True
        if user.role != member.role:
            user.role = member.role
            changed = True
        if user.quota_month != month_str:
            user.quota_month = month_str
            user.monthly_ai_used = 0
            changed = True
        if changed:
            await db.commit()
            await db.refresh(user)
        return user

    return await run_with_db_retry(_fetch_or_create)


async def require_approved_user(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Authoritative check against household_members table on every request."""
    res = await db.execute(
        select(HouseholdMember).where(
            HouseholdMember.household_id == user.household_id,
            HouseholdMember.user_id == user.id,
        )
    )
    member = res.scalar_one_or_none()
    if member is None or member.status == "pending":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="您的入家申请正在等待管理员审批，审批通过后即可使用",
        )
    if member.status == "revoked":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="您的家庭成员权限已被管理员收回",
        )
    if member.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="您的入家申请未通过，如有疑问请联系家庭管理员",
        )
    return user


async def require_admin(
    user: User = Depends(require_approved_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    res = await db.execute(
        select(HouseholdMember).where(
            HouseholdMember.household_id == user.household_id,
            HouseholdMember.user_id == user.id,
            HouseholdMember.status == "approved",
        )
    )
    member = res.scalar_one_or_none()
    if member is None or member.role not in ("owner", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅家庭管理员可执行此操作",
        )
    return user


async def require_ai_user(user: User = Depends(require_approved_user)) -> User:
    if not user.ai_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前账号尚未开通 AI Agent 权限，请联系家庭管理员开启白名单",
        )
    if user.monthly_ai_used >= user.monthly_ai_quota:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"本月 AI 调用额度已用完（{user.monthly_ai_used}/{user.monthly_ai_quota}）",
        )
    return user
