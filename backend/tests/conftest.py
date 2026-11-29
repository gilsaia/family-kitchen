from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from typing import Any

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.agent import get_background_session_factory, get_deepseek_client
from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import create_app


class FakeDeepSeekClient:
    """Deterministic mock for DeepSeek chat, native web_search, and fetch tools."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def fetch_url_markdown(self, url: str) -> str:
        self.calls.append({"method": "fetch_url_markdown", "url": url})
        if "mp.weixin.qq.com" in url:
            return "环境异常\n当前环境异常，完成验证后即可继续访问。\n去验证"
        return "# 小炒黄牛肉\n食材：牛吊龙 300g、小米辣 4个、生抽 1勺\n步骤：大火爆炒 20 秒出锅。"

    async def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        use_reasoner: bool = False,
        temperature: float = 0.2,
    ) -> tuple[dict[str, Any], int]:
        self.calls.append({"method": "chat_json", "use_reasoner": use_reasoner, "prompt": user_prompt})
        if "零浪费" in system_prompt:
            return (
                {
                    "leftover_summary": "把半颗白菜拆成叶炖粉丝、帮炒五花肉，零浪费",
                    "dishes": [
                        {
                            "title": "五花肉白菜炖粉丝",
                            "matched_local_recipe_id": None,
                            "category": "炖煮菜",
                            "prep_minutes": 25,
                            "uses_fridge": ["五花肉 150g", "白菜叶", "粉丝 1把"],
                            "need_to_buy": ["生姜 3片"],
                            "key_point": "五花肉先煸出油再下白菜叶",
                        }
                    ],
                    "extra_shopping_list": [
                        {"name": "生姜", "amount": "1小块", "category": "蔬菜", "is_staple": False}
                    ],
                },
                310,
            )
        if "菜谱结构化助手" in system_prompt or "研究专家" in system_prompt:
            return (
                {
                    "title": "小炒黄牛肉",
                    "category": "家常炒菜",
                    "cuisine": "湘菜",
                    "prep_minutes": 15,
                    "difficulty": "中等",
                    "summary": "猛火爆炒、鲜辣嫩滑的下饭炒菜",
                    "tags": ["爆炒", "下饭", "快手"],
                    "ingredients": [
                        {"name": "牛吊龙", "amount": "300", "unit": "g", "category": "肉禽蛋", "is_staple": False},
                        {"name": "小米辣", "amount": "4", "unit": "个", "category": "蔬菜", "is_staple": False},
                        {"name": "生抽", "amount": "1", "unit": "勺", "category": "基础调料", "is_staple": True},
                    ],
                    "steps": [
                        {"order": 1, "title": "牛肉逆纹切片腌制", "detail": "逆纹切薄片加蛋清淀粉抓匀腌 10 分钟", "timer_sec": 600},
                        {"order": 2, "title": "猛火快炒出锅", "detail": "热锅宽油滑炒 20 秒立刻盛出", "timer_sec": 20},
                    ],
                    "key_points": ["牛肉逆纹切才不塞牙", "全程猛火 20 秒防炒老"],
                    "family_notes": "少放小米辣",
                    "sources": [{"title": "王刚回锅肉参考", "site": "下厨房", "url": "https://xiachufang.com/recipe/1"}],
                },
                320,
            )
        if "版本迭代助手" in system_prompt:
            return (
                {
                    "changes_summary": "将生抽减量至 1 勺并补充青椒先干煸提示",
                    "ingredients": [
                        {"name": "猪里脊肉", "amount": "250", "unit": "g", "category": "肉禽蛋", "is_staple": False},
                        {"name": "青椒", "amount": "3", "unit": "根", "category": "蔬菜", "is_staple": False},
                        {"name": "生抽", "amount": "1", "unit": "勺", "category": "基础调料", "is_staple": True},
                    ],
                    "steps": [
                        {"order": 1, "title": "肉丝上浆", "detail": "减盐腌制 10 分钟", "timer_sec": 600},
                        {"order": 2, "title": "干煸青椒合炒", "detail": "青椒先煸 30 秒再下肉丝合炒", "timer_sec": 30},
                    ],
                    "key_points": ["生抽只放 1 勺避免偏咸", "青椒干煸 30 秒更香"],
                    "family_notes": "我家少盐版",
                },
                280,
            )
        if "一周膳食" in system_prompt:
            return (
                {
                    "planning_notes": "荤素搭配，青椒复用两顿减少浪费",
                    "reuse_highlights": ["葱姜蒜一次备齐"],
                    "days": [
                        {
                            "plan_date": "2026-12-01",
                            "meals": [
                                {
                                    "meal_type": "dinner",
                                    "dishes": [
                                        {"recipe_id": 1, "title": "青椒肉丝", "category": "家常炒菜", "reason": "快手下饭"}
                                    ],
                                }
                            ],
                        }
                    ],
                    "shopping_preview": {"肉禽蛋": ["猪里脊 250g"], "蔬菜": ["青椒 3根"]},
                },
                410,
            )
        return (
            {
                "summary": "本地推荐",
                "recommendations": [
                    {"title": "番茄炒蛋", "reason": "10分钟快手", "category": "家常炒菜", "prep_minutes": 10}
                ],
            },
            150,
        )

    async def web_tools_json(
        self,
        system_prompt: str,
        user_prompt: str,
        enable_search: bool = True,
        enable_read_url: bool = True,
        enable_thinking: bool = False,
    ) -> tuple[dict[str, Any], int]:
        self.calls.append(
            {
                "method": "web_tools_json",
                "enable_search": enable_search,
                "enable_read_url": enable_read_url,
                "enable_thinking": enable_thinking,
            }
        )
        if "研究专家" in system_prompt:
            # Simulate an intentionally incomplete first output when testing auto-repair
            if "TRIGGER_REPAIR" in user_prompt:
                return ({"title": "回锅肉", "ingredients": [], "steps": [], "key_points": []}, 100)
            return (
                {
                    "title": "回锅肉（王刚家用版）",
                    "category": "荤菜",
                    "cuisine": "川菜",
                    "prep_minutes": 30,
                    "difficulty": "中等",
                    "summary": "肥而不腻、灯盏窝明显",
                    "tags": ["川菜", "下饭"],
                    "ingredients": [
                        {"name": "二刀肉", "amount": "400", "unit": "g", "category": "肉禽蛋", "is_staple": False},
                        {"name": "蒜苗", "amount": "3", "unit": "根", "category": "蔬菜", "is_staple": False},
                        {"name": "郫县豆瓣酱", "amount": "15", "unit": "g", "category": "基础调料", "is_staple": True},
                    ],
                    "steps": [
                        {"order": 1, "title": "烙皮煮肉", "detail": "干锅烙皮后煮18分钟至八九成熟", "timer_sec": 1080},
                        {"order": 2, "title": "煸炒出灯盏窝", "detail": "切薄片小火煸出猪油卷曲后下豆瓣酱与蒜苗", "timer_sec": 120},
                    ],
                    "key_points": ["煮到八九成熟最容易出灯盏窝", "豆瓣酱提前剁细小火炒香"],
                    "family_notes": "普通燃气灶适用",
                    "sources": [{"title": "回锅肉（王刚版）", "site": "下厨房", "url": "https://xiachufang.com/recipe/103889725/"}],
                },
                520,
            )
        return (
            {
                "summary": "结合本地库与 DeepSeek 原生联网搜索，推荐 2 道少油快手炒菜",
                "recommendations": [
                    {
                        "title": "口蘑炒鸡胸肉",
                        "matched_local_recipe_id": None,
                        "category": "家常炒菜",
                        "prep_minutes": 12,
                        "reason": "低脂高蛋白、少油烟、12分钟出锅",
                        "source_url": "https://example.com/mushroom-chicken",
                        "key_points": ["口蘑干煎出汁更鲜"],
                    }
                ],
            },
            390,
        )


@pytest_asyncio.fixture
async def test_client() -> AsyncGenerator[tuple[AsyncClient, FakeDeepSeekClient, async_sessionmaker], None]:
    default_url = get_settings().database_url
    derived_test_url = (
        f"{default_url.rsplit('/', 1)[0]}/family_kitchen_test"
        if default_url.startswith("postgresql")
        else default_url
    )
    test_db_url = os.getenv("TEST_DATABASE_URL", derived_test_url)
    engine = create_async_engine(test_db_url, echo=False, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    fake_ds = FakeDeepSeekClient()

    app = create_app()

    async def _override_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_deepseek_client] = lambda: fake_ds
    app.dependency_overrides[get_background_session_factory] = lambda: session_factory

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, fake_ds, session_factory

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()
