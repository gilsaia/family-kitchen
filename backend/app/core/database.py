from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable

from sqlalchemy import JSON, event, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings, normalize_database_url

logger = logging.getLogger(__name__)

# Native PostgreSQL JSONB with automatic MySQL 8.0 / SQLite JSON fallback
JSONBVariant = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


def build_engine(database_url: str | None = None) -> AsyncEngine:
    settings = get_settings()
    url = normalize_database_url(database_url) if database_url else settings.effective_database_url
    is_sqlite = url.startswith("sqlite")

    engine_kwargs: dict = {
        "echo": False,
        "pool_pre_ping": not is_sqlite,
    }
    if not is_sqlite:
        engine_kwargs["pool_recycle"] = 240
        engine_kwargs["pool_size"] = 5
        engine_kwargs["max_overflow"] = 10
        if "asyncpg" in url:
            engine_kwargs["connect_args"] = {"timeout": 5}
        elif "aiomysql" in url:
            engine_kwargs["connect_args"] = {"connect_timeout": 10}

    eng = create_async_engine(url, **engine_kwargs)

    if is_sqlite:
        @event.listens_for(eng.sync_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return eng


engine: AsyncEngine = build_engine()
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


def _is_transient_db_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    keywords = (
        "resuming",
        "waking up",
        "connection does not exist",
        "connection was closed",
        "connection refused",
        "timed out",
        "terminating connection",
        "lost connection",
        "gone away",
        "can't connect to mysql",
        "(2003,",
        "(2006,",
        "(2013,",
        "(1047,",
    )
    return any(k in msg for k in keywords)


async def run_with_db_retry[T](op: Callable[[], Awaitable[T]]) -> T:
    settings = get_settings()
    retries = max(1, settings.db_connect_retries)
    delay = max(0.1, settings.db_retry_delay_seconds)

    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            return await op()
        except (OperationalError, DBAPIError, OSError) as exc:
            last_exc = exc
            if attempt >= retries or not _is_transient_db_error(exc):
                raise
            logger.warning(
                "Transient DB error (attempt %d/%d), retrying in %.1fs: %s",
                attempt,
                retries,
                delay,
                exc,
            )
            await asyncio.sleep(delay * attempt)
    assert last_exc is not None
    raise last_exc


async def verify_database_connection() -> None:
    async def _ping() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    await run_with_db_retry(_ping)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
