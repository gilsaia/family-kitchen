from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import require_admin
from app.core.config import get_settings
from app.core.crypto import encrypt_secret, mask_api_key
from app.core.database import get_db
from app.models.entities import HouseholdAIConfig, User
from app.services.recipe_import_service import seed_open_recipes_from_github

router = APIRouter(prefix="/api/household", tags=["household"])


class HouseholdAIConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    household_id: int
    provider: str
    base_url: str
    chat_model: str
    web_model: str
    reasoner_model: str
    has_api_key: bool
    key_hint: str
    updated_at: datetime | None = None


class HouseholdAIConfigUpsert(BaseModel):
    provider: str = Field(default="deepseek", max_length=32)
    base_url: str = Field(default="https://api.deepseek.com", max_length=256)
    chat_model: str = Field(default="deepseek-flash", max_length=64)
    web_model: str = Field(default="deepseek-flash", max_length=64)
    reasoner_model: str = Field(default="deepseek-flash", max_length=64)
    # Write-only field: encrypted at rest with Fernet, never returned in plaintext
    api_key: str | None = Field(default=None, max_length=512)
    clear_api_key: bool = False


@router.get("/ai-config", response_model=HouseholdAIConfigOut)
async def get_household_ai_config(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> HouseholdAIConfigOut:
    """Admin-only masked view of the household's BYOK AI configuration."""
    settings = get_settings()
    res = await db.execute(
        select(HouseholdAIConfig).where(HouseholdAIConfig.household_id == admin.household_id)
    )
    cfg = res.scalar_one_or_none()
    if cfg is None:
        return HouseholdAIConfigOut(
            household_id=admin.household_id,
            provider="deepseek",
            base_url=settings.deepseek_base_url,
            chat_model=settings.deepseek_chat_model,
            web_model=settings.deepseek_web_model,
            reasoner_model=settings.deepseek_reasoner_model,
            has_api_key=False,
            key_hint="",
            updated_at=None,
        )
    return HouseholdAIConfigOut(
        household_id=cfg.household_id,
        provider=cfg.provider,
        base_url=cfg.base_url,
        chat_model=cfg.chat_model,
        web_model=cfg.web_model,
        reasoner_model=cfg.reasoner_model,
        has_api_key=bool(cfg.encrypted_api_key),
        key_hint=cfg.key_hint,
        updated_at=cfg.updated_at,
    )


@router.put("/ai-config", response_model=HouseholdAIConfigOut)
async def upsert_household_ai_config(
    payload: HouseholdAIConfigUpsert,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> HouseholdAIConfigOut:
    """Admin-only write/rotate encrypted BYOK API key for the current household."""
    res = await db.execute(
        select(HouseholdAIConfig).where(HouseholdAIConfig.household_id == admin.household_id)
    )
    cfg = res.scalar_one_or_none()
    if cfg is None:
        cfg = HouseholdAIConfig(household_id=admin.household_id)
        db.add(cfg)

    cfg.provider = payload.provider.strip() or "deepseek"
    cfg.base_url = payload.base_url.strip().rstrip("/") or "https://api.deepseek.com"
    cfg.chat_model = payload.chat_model.strip() or "deepseek-flash"
    cfg.web_model = payload.web_model.strip() or "deepseek-flash"
    cfg.reasoner_model = payload.reasoner_model.strip() or "deepseek-flash"
    cfg.updated_by = admin.id

    if payload.clear_api_key:
        cfg.encrypted_api_key = None
        cfg.key_hint = ""
    elif payload.api_key and payload.api_key.strip():
        clean_key = payload.api_key.strip()
        cfg.encrypted_api_key = encrypt_secret(clean_key)
        cfg.key_hint = mask_api_key(clean_key)

    await db.commit()
    await db.refresh(cfg)
    return HouseholdAIConfigOut(
        household_id=cfg.household_id,
        provider=cfg.provider,
        base_url=cfg.base_url,
        chat_model=cfg.chat_model,
        web_model=cfg.web_model,
        reasoner_model=cfg.reasoner_model,
        has_api_key=bool(cfg.encrypted_api_key),
        key_hint=cfg.key_hint,
        updated_at=cfg.updated_at,
    )


@router.post("/seed-open-recipes")
async def seed_open_recipes(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Admin-only in-VPC seeder: downloads HowToCook + CookLikeHOC from GitHub and upserts catalog recipes."""
    try:
        return await seed_open_recipes_from_github(db)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"从 GitHub 同步开源菜谱失败：{exc}",
        ) from exc
