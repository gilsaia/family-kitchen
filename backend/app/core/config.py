from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_DEV_DB_URL = "postgresql+asyncpg://kitchen:kitchen_dev_pass@127.0.0.1:5432/family_kitchen"


def normalize_database_url(raw_url: str) -> str:
    url = raw_url.strip()
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]
    elif url.startswith("mysql://"):
        url = "mysql+aiomysql://" + url[len("mysql://") :]
    elif url.startswith("mysql+pymysql://"):
        url = "mysql+aiomysql://" + url[len("mysql+pymysql://") :]

    if url.startswith("mysql+aiomysql://") and "charset=" not in url.lower():
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}charset=utf8mb4"
    return url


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

    # Dual-dialect DB support: PostgreSQL 16 (asyncpg) or WeChat CloudRun Serverless MySQL 8.0 (aiomysql)
    database_url: str = _DEFAULT_DEV_DB_URL
    # Optional WeChat CloudRun native MySQL env vars (auto-assembled when DATABASE_URL is not overridden)
    mysql_address: str = ""
    mysql_username: str = ""
    mysql_password: str = ""
    mysql_database: str = "family_kitchen"
    db_connect_retries: int = 5
    db_retry_delay_seconds: float = 1.2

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
    def effective_database_url(self) -> str:
        if (
            self.database_url == _DEFAULT_DEV_DB_URL
            and self.mysql_address.strip()
            and self.mysql_username.strip()
        ):
            user = quote_plus(self.mysql_username.strip())
            pw = quote_plus(self.mysql_password)
            addr = self.mysql_address.strip()
            db_name = self.mysql_database.strip() or "family_kitchen"
            return f"mysql+aiomysql://{user}:{pw}@{addr}/{db_name}?charset=utf8mb4"
        return normalize_database_url(self.database_url)

    @property
    def admin_openid_set(self) -> set[str]:
        return {item.strip() for item in self.admin_openids.split(",") if item.strip()}

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
