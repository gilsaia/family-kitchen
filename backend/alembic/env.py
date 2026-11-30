from __future__ import annotations

import asyncio
import re
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_engine_from_config, create_async_engine

from app.core.config import get_settings
from app.core.database import Base, run_with_db_retry
import app.models  # noqa: F401 - register all ORM models

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    return get_settings().effective_database_url


def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def _ensure_mysql_database(raw_url: str) -> None:
    parsed = make_url(raw_url)
    if not parsed.drivername.startswith("mysql") or not parsed.database:
        return
    db_name = parsed.database
    if not re.fullmatch(r"[A-Za-z0-9_-]+", db_name):
        return
    # Note: in SQLAlchemy 2.0, URL.set(database=None) leaves database unchanged;
    # connect to built-in `information_schema` to run CREATE DATABASE IF NOT EXISTS.
    server_url = parsed.set(database="information_schema")
    admin_engine = create_async_engine(
        server_url,
        poolclass=pool.NullPool,
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": 10},
    )
    try:
        async def _create() -> None:
            async with admin_engine.connect() as conn:
                await conn.execute(
                    text(
                        f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                    )
                )

        await run_with_db_retry(_create)
    finally:
        await admin_engine.dispose()


async def run_async_migrations() -> None:
    url = get_url()
    await _ensure_mysql_database(url)

    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = url
    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    try:
        async def _run() -> None:
            async with connectable.connect() as connection:
                await connection.run_sync(do_run_migrations)

        await run_with_db_retry(_run)
    finally:
        await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
