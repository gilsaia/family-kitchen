from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.entities import MealPlan, ShoppingItem

STAPLE_KEYWORDS = {
    "盐", "食盐", "食用油", "植物油", "花生油", "菜籽油", "猪油", "香油", "芝麻油",
    "生抽", "老抽", "酱油", "味极鲜", "蚝油", "料酒", "花雕酒", "黄酒",
    "白糖", "糖", "冰糖", "白砂糖", "红糖",
    "醋", "陈醋", "米醋", "白醋", "香醋",
    "淀粉", "玉米淀粉", "生粉", "土豆淀粉", "红薯淀粉",
    "鸡精", "味精", "松鲜鲜", "十三香", "五香粉",
    "胡椒粉", "白胡椒", "白胡椒粉", "黑胡椒", "黑胡椒粉",
    "花椒", "花椒粉", "八角", "桂皮", "香叶", "干辣椒", "辣椒粉", "辣椒面",
    "豆瓣酱", "郫县豆瓣酱", "甜面酱", "黄豆酱", "番茄酱", "孜然", "孜然粉",
    "清水", "水", "温水", "热水", "开水", "冷水",
}

CATEGORY_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("水产", ("鱼", "虾", "蟹", "贝", "蛤", "鱿鱼", "带鱼", "鲈鱼", "鲫鱼", "草鱼", "三文鱼", "海带", "紫菜", "花甲", "生蚝")),
    ("豆制品", ("豆腐", "豆干", "腐竹", "千张", "百叶", "豆皮", "素鸡", "豆芽")),
    ("蔬菜", (
        "青椒", "辣椒", "螺丝椒", "彩椒", "番茄", "西红柿", "土豆", "茄子", "黄瓜", "冬瓜", "南瓜", "丝瓜", "苦瓜",
        "白菜", "青菜", "生菜", "油麦菜", "菠菜", "空心菜", "娃娃菜", "包菜", "卷心菜", "西兰花", "菜花", "花菜",
        "鸡毛菜", "四季豆", "豆角", "扁豆", "豌豆", "荷兰豆", "毛豆", "玉米", "萝卜", "胡萝卜", "莲藕", "山药", "芋头",
        "香菇", "口蘑", "金针菇", "杏鲍菇", "平菇", "木耳", "银耳", "笋", "芹菜", "韭菜", "蒜苔", "蒜苗",
        "洋葱", "葱", "小葱", "大葱", "姜", "生姜", "蒜", "大蒜", "香菜", "小米辣", "牛油果",
    )),
    ("肉禽蛋", (
        "猪肉", "五花肉", "里脊", "排骨", "猪蹄", "猪肝", "肉丝", "肉片", "肉末", "瘦肉", "肥肠",
        "牛肉", "牛腩", "牛柳", "牛排", "肥牛", "牛吊龙", "牛霖", "牛蛙",
        "羊肉", "羊排", "羊腩", "鸡肉", "鸡胸", "鸡腿", "鸡翅", "鸡胗", "鸡爪", "土鸡", "乌鸡", "仔鸡", "鸡丁",
        "鸭肉", "鸭腿", "鹅", "鸡蛋", "鸭蛋", "鹌鹑蛋", "皮蛋", "咸蛋", "火腿", "培根", "腊肠", "香肠", "红肠",
    )),
    ("主食干货", ("大米", "糯米", "面粉", "面条", "挂面", "粉丝", "粉条", "年糕", "饺子", "馒头", "花生", "核桃", "芝麻", "芽菜", "梅干菜")),
]

NUM_UNIT_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([a-zA-Z\u4e00-\u9fa5]*)\s*$")


def is_staple_ingredient(name: str, explicit_flag: bool | None = None) -> bool:
    if explicit_flag is True:
        return True
    cleaned = name.strip()
    if cleaned in STAPLE_KEYWORDS:
        return True
    if any(k in cleaned for k in ("酱油", "生抽", "老抽", "料酒", "蚝油", "食用油", "植物油", "淀粉", "胡椒粉", "白砂糖")):
        return True
    return False


def infer_ingredient_category(name: str, explicit_category: str | None = None, staple: bool = False) -> str:
    if staple:
        return "基础调料"
    if explicit_category and explicit_category not in ("其他", ""):
        return explicit_category
    cleaned = name.strip()
    for cat, words in CATEGORY_KEYWORDS:
        if any(w in cleaned for w in words):
            return cat
    return "其他"


def normalize_week_key(start_date: date, end_date: date, custom_key: str | None = None) -> str:
    if custom_key and custom_key.strip():
        return custom_key.strip()
    iso_year, iso_week, _ = start_date.isocalendar()
    if (end_date - start_date).days <= 7:
        return f"{iso_year}-W{iso_week:02d}"
    return f"{start_date.isoformat()}_{end_date.isoformat()}"


def _format_number(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        return str(int(round(val)))
    return f"{val:.1f}".rstrip("0").rstrip(".")


def merge_amounts(raw_amounts: list[str]) -> str:
    cleaned = [a.strip() for a in raw_amounts if a and a.strip()]
    if not cleaned:
        return "适量"

    unit_totals: dict[str, float] = defaultdict(float)
    unit_order: list[str] = []
    free_texts: list[str] = []

    for token in cleaned:
        m = NUM_UNIT_RE.match(token)
        if m:
            num = float(m.group(1))
            unit = m.group(2)
            if unit not in unit_totals:
                unit_order.append(unit)
            unit_totals[unit] += num
        elif token not in free_texts:
            free_texts.append(token)

    parts = [f"{_format_number(unit_totals[u])}{u}" for u in unit_order]
    # Drop generic "适量" if we already have concrete quantities
    if parts:
        free_texts = [t for t in free_texts if t not in ("适量", "少许")]
    parts.extend(free_texts)
    return " + ".join(parts) if parts else "适量"


async def generate_shopping_list_from_plans(
    db: AsyncSession,
    household_id: int,
    start_date: date,
    end_date: date,
    custom_week_key: str | None = None,
) -> str:
    week_key = normalize_week_key(start_date, end_date, custom_week_key)

    res = await db.execute(
        select(MealPlan)
        .options(selectinload(MealPlan.recipe))
        .where(
            MealPlan.household_id == household_id,
            MealPlan.plan_date >= start_date,
            MealPlan.plan_date <= end_date,
        )
    )
    plans = list(res.scalars().all())

    # Preserve existing checked states and manual items
    existing_res = await db.execute(
        select(ShoppingItem).where(
            ShoppingItem.household_id == household_id,
            ShoppingItem.week_key == week_key,
        )
    )
    existing_items = list(existing_res.scalars().all())
    checked_map = {item.ingredient_name: item.checked for item in existing_items}
    manual_ids_to_keep = {
        item.id
        for item in existing_items
        if item.source_recipes == ["手动加购"]
    }

    # Aggregate ingredients by normalized name
    bucket: dict[str, dict] = {}
    for plan in plans:
        recipe = plan.recipe
        if not recipe:
            continue
        for ing in recipe.ingredients or []:
            name = str(ing.get("name", "")).strip()
            if not name:
                continue
            amount = str(ing.get("amount", "")).strip()
            unit = str(ing.get("unit", "")).strip()
            combined_amount = f"{amount}{unit}" if (amount and unit and not amount.endswith(unit)) else (amount or unit or "适量")
            staple = is_staple_ingredient(name, ing.get("is_staple"))
            category = infer_ingredient_category(name, ing.get("category"), staple=staple)

            if name not in bucket:
                bucket[name] = {
                    "amounts": [],
                    "category": category,
                    "is_staple": staple,
                    "recipes": [],
                }
            bucket[name]["amounts"].append(combined_amount)
            if recipe.title not in bucket[name]["recipes"]:
                bucket[name]["recipes"].append(recipe.title)

    # Clear previously generated (non-manual) items for this week_key
    delete_stmt = delete(ShoppingItem).where(
        ShoppingItem.household_id == household_id,
        ShoppingItem.week_key == week_key,
    )
    if manual_ids_to_keep:
        delete_stmt = delete_stmt.where(ShoppingItem.id.not_in(manual_ids_to_keep))
    await db.execute(delete_stmt)

    for name, info in bucket.items():
        amount_display = "核对余量" if info["is_staple"] else merge_amounts(info["amounts"])
        db.add(
            ShoppingItem(
                household_id=household_id,
                week_key=week_key,
                ingredient_name=name,
                amount_display=amount_display,
                category=info["category"],
                is_staple=info["is_staple"],
                checked=checked_map.get(name, False),
                source_recipes=info["recipes"],
            )
        )

    await db.commit()
    return week_key
