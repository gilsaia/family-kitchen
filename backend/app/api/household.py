from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import require_admin
from app.core.config import get_settings
from app.core.crypto import encrypt_secret, mask_api_key
from app.core.database import AsyncSessionLocal, get_db
from app.models.entities import HouseholdAIConfig, User
from app.services.recipe_import_service import seed_open_recipes_from_github

router = APIRouter(prefix="/api/household", tags=["household"])

_seed_state: dict[str, object] = {
    "status": "idle",  # idle | running | succeeded | failed
    "progress": "",
    "created": 0,
    "updated": 0,
    "total_catalog": 0,
    "error": "",
    "updated_at": None,
}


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


async def _run_github_seed_job() -> None:
    def _on_progress(msg: str) -> None:
        _seed_state["progress"] = msg
        _seed_state["updated_at"] = datetime.now(UTC).isoformat()

    _seed_state.update(
        {
            "status": "running",
            "progress": "开始拉取开源菜谱...",
            "error": "",
            "updated_at": datetime.now(UTC).isoformat(),
        }
    )
    try:
        async with AsyncSessionLocal() as db:
            res = await seed_open_recipes_from_github(db, on_progress=_on_progress)
        _seed_state.update(
            {
                "status": "succeeded",
                "progress": f"同步完成，共 {res.get('total_catalog', 0)} 道菜谱",
                "created": res.get("created", 0),
                "updated": res.get("updated", 0),
                "total_catalog": res.get("total_catalog", 0),
                "error": "",
                "updated_at": datetime.now(UTC).isoformat(),
            }
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[seed] FAILED: {exc}", flush=True)
        _seed_state.update(
            {
                "status": "failed",
                "progress": "同步失败",
                "error": str(exc),
                "updated_at": datetime.now(UTC).isoformat(),
            }
        )


@router.post("/seed-open-recipes")
async def seed_open_recipes(
    background_tasks: BackgroundTasks,
    _admin: User = Depends(require_admin),
) -> dict:
    """Admin-only in-VPC background seeder (immune to WeChat CloudRun 15s callContainer timeout)."""
    if _seed_state.get("status") != "running":
        _seed_state["status"] = "running"
        _seed_state["error"] = ""
        background_tasks.add_task(_run_github_seed_job)
    return dict(_seed_state)


@router.get("/seed-status")
async def get_seed_status(
    _admin: User = Depends(require_admin),
) -> dict:
    return dict(_seed_state)
