from __future__ import annotations

from sqlalchemy import Text, cast, select
from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateTable

from app.core.config import Settings, normalize_database_url
from app.core.database import Base
import app.models  # noqa: F401
from app.models.entities import Recipe


def test_database_url_normalization_and_cloudrun_mysql_assembly():
    assert (
        normalize_database_url("mysql://root:pass@10.0.0.1:3306/kitchen")
        == "mysql+aiomysql://root:pass@10.0.0.1:3306/kitchen?charset=utf8mb4"
    )
    assert (
        normalize_database_url("mysql+pymysql://root:pass@10.0.0.1:3306/kitchen?charset=utf8mb4")
        == "mysql+aiomysql://root:pass@10.0.0.1:3306/kitchen?charset=utf8mb4"
    )
    assert (
        normalize_database_url("postgresql://u:p@127.0.0.1:5432/db")
        == "postgresql+asyncpg://u:p@127.0.0.1:5432/db"
    )

    cfg = Settings(
        _env_file=None,
        mysql_address="10.0.1.9:3306",
        mysql_username="root",
        mysql_password="p@ss/word#1",
        mysql_database="family_kitchen",
    )
    assert (
        cfg.effective_database_url
        == "mysql+aiomysql://root:p%40ss%2Fword%231@10.0.1.9:3306/family_kitchen?charset=utf8mb4"
    )


def test_all_tables_and_json_search_compile_for_mysql8():
    dialect = mysql.dialect()
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=dialect))
        assert "JSONB" not in ddl

    stmt = select(Recipe).where(
        cast(Recipe.tags, Text).ilike("%快手%") | cast(Recipe.ingredients, Text).ilike("%鸡蛋%")
    )
    sql = str(stmt.compile(dialect=dialect))
    assert "CAST(" in sql
    assert "VARCHAR" not in sql


def test_mysql_bootstrap_url_switches_away_from_target_db():
    from sqlalchemy.engine import make_url

    parsed = make_url("mysql+aiomysql://root:pw@10.0.0.1:3306/family_kitchen?charset=utf8mb4")
    server_url = parsed.set(database="information_schema")
    assert server_url.database == "information_schema"

