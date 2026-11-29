from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "dev"
    app_debug: bool = True
    # Master encryption key for encrypting per-household LLM API keys at rest (MUST set strong secret in prod)
    app_secret_key: str = ""

    # PostgreSQL 16 (asyncpg)
    database_url: str = "postgresql+asyncpg://kitchen:kitchen_dev_pass@127.0.0.1:5432/family_kitchen"
    db_connect_retries: int = 3
    db_retry_delay_seconds: float = 0.8

    # Household & Family Auth (v1: single default household, join requires admin approval)
    default_household_name: str = "我家厨房"
    allow_create_household: bool = False
    admin_openids: str = "dev-admin-openid"
    dev_default_openid: str = "dev-admin-openid"
    allow_dev_openid_fallback: bool = True

    # DeepSeek Single-Key Configuration (DS V4.1 Flash + V4 Pro + Native Web Search & URL Reader)
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_chat_model: str = "deepseek-flash"
    deepseek_web_model: str = "deepseek-flash"
    deepseek_reasoner_model: str = "deepseek-flash"
    default_monthly_ai_quota: int = 200

    # CORS
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    @property
    def admin_openid_set(self) -> set[str]:
        return {item.strip() for item in self.admin_openids.split(",") if item.strip()}

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
