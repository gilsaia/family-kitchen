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


def test_markdown_recipe_image_url_resolution():
    from app.services.recipe_import_service import parse_markdown_text, resolve_recipe_image_url

    url1 = resolve_recipe_image_url("./成品.jpg", "dishes/aquatic/清蒸鲈鱼/清蒸鲈鱼.md", "howtocook")
    assert url1 is not None and url1.startswith("https://cdn.jsdelivr.net/gh/Anduin2017/HowToCook@master/dishes/aquatic/")

    url2 = resolve_recipe_image_url("../images/番茄鸡蛋面.jpg", "主食/番茄鸡蛋面.md", "cooklikehoc")
    assert url2 is not None and url2.startswith("https://cdn.jsdelivr.net/gh/Gar-b-age/CookLikeHOC@main/images/")

    md = """# 清蒸鲈鱼的做法

![清蒸鲈鱼-预览图](./成品.jpg)

## 必备原料和工具
- 鲈鱼 1条

## 操作
- 改刀抹盐腌制 10 分钟
![改刀](./改刀.jpg)
- 上锅大火蒸 8 分钟出锅
"""
    rec = parse_markdown_text(md, "dishes/aquatic/清蒸鲈鱼/清蒸鲈鱼.md", "howtocook")
    assert rec is not None
    assert rec["cover_url"] and "HowToCook@master" in rec["cover_url"]
    assert rec["steps"][0].get("image_url") and "HowToCook@master" in rec["steps"][0]["image_url"]


