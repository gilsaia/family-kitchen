"""Shared Markdown recipe parser & GitHub in-VPC catalog seeder (HowToCook + CookLikeHOC)."""
from __future__ import annotations

import io
import logging
import re
import tempfile
import zipfile
from pathlib import Path

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Recipe
from app.services.shopping_service import infer_ingredient_category, is_staple_ingredient

logger = logging.getLogger(__name__)

FOLDER_CATEGORY_MAP = {
    "meat_dish": "荤菜",
    "vegetable_dish": "素菜",
    "soup": "汤羹",
    "aquatic": "水产",
    "staple": "主食",
    "breakfast": "早餐",
    "semi-finished": "快手菜",
    "dessert": "甜品",
    "drink": "饮品",
    "condiment": "酱料",
    "炒菜": "家常炒菜",
    "炖菜": "炖煮菜",
    "蒸菜": "蒸菜",
    "汤": "汤羹",
    "主食": "主食",
    "凉拌": "凉拌菜",
    "卤菜": "卤味",
    "炸品": "炸物",
    "烤类": "烧烤",
    "早餐": "早餐",
    "烫菜": "快手烫菜",
    "煮锅": "锅仔汤品",
    "砂锅菜": "砂锅菜",
    "配料": "酱料",
    "饮品": "饮品",
}

SKIP_FILENAMES = {"readme.md", "template.md", "summary.md", "index.md", "changelog.md"}

STAR_RE = re.compile(r"★+")
TIMER_MIN_RE = re.compile(r"(\d+)\s*(?:分钟|min)")
TIMER_SEC_RE = re.compile(r"(\d+)\s*(?:秒|s\b)")
BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.、)])\s+(.*)$")
AMOUNT_SPLIT_RE = re.compile(
    r"^(?P<name>[^:：\d（(]+?)\s*(?:[:：\s]+(?P<amount>\d+(?:\.\d+)?(?:\s*[-~～]\s*\d+(?:\.\d+)?)?\s*[a-zA-Z\u4e00-\u9fa5/%]*|适量|少许|半[个根勺碗块片]|一[个根勺碗块片把盒袋]|[几数][个根片瓣段])?)?(?:\s*[（(](?P<note>[^）)]+)[）)])?$"
)
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")

GITHUB_ARCHIVE_CANDIDATES: dict[str, list[str]] = {
    "howtocook": [
        "https://github.com/Anduin2017/HowToCook/archive/refs/heads/master.zip",
        "https://ghfast.top/https://github.com/Anduin2017/HowToCook/archive/refs/heads/master.zip",
        "https://gh-proxy.com/https://github.com/Anduin2017/HowToCook/archive/refs/heads/master.zip",
    ],
    "cooklikehoc": [
        "https://github.com/Gar-b-age/CookLikeHOC/archive/refs/heads/main.zip",
        "https://ghfast.top/https://github.com/Gar-b-age/CookLikeHOC/archive/refs/heads/main.zip",
        "https://gh-proxy.com/https://github.com/Gar-b-age/CookLikeHOC/archive/refs/heads/main.zip",
    ],
}


def strip_md_links(text: str) -> str:
    return MD_LINK_RE.sub(r"\1", text).strip()


def extract_timer_seconds(text: str) -> int:
    m = TIMER_MIN_RE.search(text)
    if m:
        mins = int(m.group(1))
        if 1 <= mins <= 180:
            return mins * 60
    s = TIMER_SEC_RE.search(text)
    if s:
        secs = int(s.group(1))
        if 5 <= secs <= 600:
            return secs
    return 0


def parse_ingredient_line(raw: str) -> dict | None:
    line = strip_md_links(re.sub(r"[`*_]", "", raw)).strip()
    if not line or len(line) > 80:
        return None
    tool_words = (
        "锅",
        "铲",
        "菜刀",
        "砧板",
        "电磁炉",
        "燃气灶",
        "空气炸锅",
        "烤箱",
        "微波炉",
        "电饭煲",
        "高压锅",
        "碗",
        "盘子",
        "筷子",
    )
    if any(line == w or line.endswith(w) for w in tool_words) and not any(
        food in line for food in ("肉", "蛋", "菜", "粉", "油", "盐", "酱")
    ):
        return None

    m = AMOUNT_SPLIT_RE.match(line)
    if m:
        name = (m.group("name") or "").strip(" -·•:：")
        amount = (m.group("amount") or "适量").strip()
        note = (m.group("note") or "").strip()
    else:
        parts = re.split(r"[:：\s]+", line, maxsplit=1)
        name = parts[0].strip(" -·•:：")
        amount = parts[1].strip() if len(parts) > 1 else "适量"
        note = ""

    if not name or len(name) > 32:
        return None

    staple = is_staple_ingredient(name)
    category = infer_ingredient_category(name, staple=staple)
    return {
        "name": name,
        "amount": amount or "适量",
        "unit": "",
        "category": category,
        "is_staple": staple,
        "group": "基础调料" if staple else "主配料",
        "note": note,
    }


def parse_markdown_recipe(
    md_path: Path,
    root_dir: Path,
    source_type: str,
) -> dict | None:
    text = md_path.read_text(encoding="utf-8", errors="ignore")
    if len(text.strip()) < 40:
        return None

    rel_path = md_path.relative_to(root_dir).as_posix()
    parent_folder = md_path.parent.name
    if parent_folder == md_path.stem and md_path.parent.parent != root_dir:
        parent_folder = md_path.parent.parent.name

    category = FOLDER_CATEGORY_MAP.get(parent_folder, "家常炒菜")

    lines = text.splitlines()
    title = strip_md_links(md_path.stem)
    for ln in lines[:10]:
        if ln.startswith("# "):
            raw_t = strip_md_links(ln[2:].strip())
            raw_t = re.sub(r"的做法$", "", raw_t).strip()
            if raw_t:
                title = raw_t
            break

    difficulty = "简单"
    star_match = STAR_RE.search(text[:600])
    if star_match:
        stars = len(star_match.group(0))
        if stars >= 4:
            difficulty = "进阶"
        elif stars == 3:
            difficulty = "中等"

    sections: dict[str, list[str]] = {"_intro": []}
    current_sec = "_intro"
    for ln in lines:
        if ln.startswith("## "):
            current_sec = ln[3:].strip()
            sections.setdefault(current_sec, [])
        elif not ln.startswith("# "):
            sections.setdefault(current_sec, []).append(ln)

    ingredients: list[dict] = []
    ing_index: dict[str, int] = {}
    steps: list[dict] = []
    key_points: list[str] = []

    for sec_name, sec_lines in sections.items():
        lower_sec = sec_name.lower()
        if any(k in lower_sec for k in ("原料", "配料", "食材", "计算", "准备", "用料", "材料")):
            for ln in sec_lines:
                bm = BULLET_RE.match(ln)
                if not bm:
                    continue
                parsed = parse_ingredient_line(bm.group(1))
                if not parsed:
                    continue
                key_name = parsed["name"]
                if key_name not in ing_index:
                    ing_index[key_name] = len(ingredients)
                    ingredients.append(parsed)
                elif ingredients[ing_index[key_name]]["amount"] == "适量" and parsed["amount"] != "适量":
                    ingredients[ing_index[key_name]]["amount"] = parsed["amount"]
                    if parsed["note"] and not ingredients[ing_index[key_name]]["note"]:
                        ingredients[ing_index[key_name]]["note"] = parsed["note"]
        elif any(k in lower_sec for k in ("操作", "步骤", "做法", "制作", "烹饪", "流程")):
            for ln in sec_lines:
                bm = BULLET_RE.match(ln)
                content = bm.group(1).strip() if bm else ln.strip()
                content = re.sub(r"^\d+[.、)]\s*", "", content).strip()
                content = strip_md_links(re.sub(r"!\[[^\]]*\]\([^)]+\)", "", content)).strip()
                if not content or content.startswith(">") or content.startswith("#"):
                    continue
                if len(content) < 4:
                    continue
                short_title = re.split(r"[，。；：,:;]", content)[0][:18]
                steps.append(
                    {
                        "order": len(steps) + 1,
                        "title": short_title or f"步骤 {len(steps) + 1}",
                        "detail": content,
                        "timer_sec": extract_timer_seconds(content),
                    }
                )
        elif any(k in lower_sec for k in ("附加", "注意", "贴士", "技巧", "关键", "说明")):
            for ln in sec_lines:
                bm = BULLET_RE.match(ln)
                content = bm.group(1).strip() if bm else ln.strip()
                content = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", content).strip()
                if content and len(content) >= 6 and not content.startswith("如果您遵循"):
                    key_points.append(content[:200])

    if not steps and not ingredients:
        return None

    total_timer_min = sum(s["timer_sec"] for s in steps) // 60
    prep_minutes = max(10, min(120, total_timer_min + 10 if total_timer_min > 0 else len(steps) * 4 + 8))

    tags = [category]
    if prep_minutes <= 15:
        tags.append("快手")
    if source_type == "cooklikehoc":
        tags.append("量化配比")
    elif source_type == "howtocook":
        tags.append("家常精选")

    intro_text = " ".join(
        ln.strip()
        for ln in sections.get("_intro", [])
        if ln.strip() and not ln.strip().startswith("!") and "预估烹饪难度" not in ln
    )
    summary = re.sub(r"\s+", " ", intro_text)[:200]

    return {
        "source_key": f"{source_type}:{rel_path}",
        "source_type": source_type,
        "title": title[:120],
        "category": category,
        "cuisine": "中式家常",
        "prep_minutes": prep_minutes,
        "difficulty": difficulty,
        "summary": summary,
        "tags": list(dict.fromkeys(tags)),
        "ingredients": ingredients,
        "steps": steps,
        "key_points": key_points[:6],
        "extra_meta": {"rel_path": rel_path},
    }


def scan_repo(repo_dir: Path, source_type: str) -> list[dict]:
    results: list[dict] = []
    search_root = repo_dir / "dishes" if (repo_dir / "dishes").is_dir() else repo_dir
    for md_path in sorted(search_root.rglob("*.md")):
        if md_path.name.lower() in SKIP_FILENAMES:
            continue
        if any(
            part.startswith(".")
            or part in ("tips", "starsystem", "template", "images", "docs", "docker_support")
            for part in md_path.parts
        ):
            continue
        parsed = parse_markdown_recipe(md_path, repo_dir, source_type)
        if parsed:
            results.append(parsed)
    return results


async def upsert_catalog_recipes(db: AsyncSession, records: list[dict]) -> tuple[int, int]:
    created = 0
    updated = 0
    existing_res = await db.execute(
        select(Recipe).where(Recipe.source_key.is_not(None), Recipe.household_id.is_(None))
    )
    existing_map = {r.source_key: r for r in existing_res.scalars().all() if r.source_key}

    for rec in records:
        existing = existing_map.get(rec["source_key"])
        if existing is None:
            new_recipe = Recipe(household_id=None, stage="catalog", **rec)
            db.add(new_recipe)
            existing_map[rec["source_key"]] = new_recipe
            created += 1
        else:
            for field in (
                "title",
                "category",
                "prep_minutes",
                "difficulty",
                "summary",
                "tags",
                "ingredients",
                "steps",
                "key_points",
                "extra_meta",
            ):
                setattr(existing, field, rec[field])
            updated += 1

    await db.commit()
    return created, updated


async def _download_zip_with_fallback(client: httpx.AsyncClient, urls: list[str]) -> bytes:
    last_error: Exception | None = None
    for url in urls:
        try:
            resp = await client.get(url, follow_redirects=True)
            resp.raise_for_status()
            if len(resp.content) > 1024 and resp.content[:2] == b"PK":
                return resp.content
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed downloading %s: %s", url, exc)
            last_error = exc
    raise RuntimeError(f"无法从 GitHub 拉取菜谱仓库压缩包: {last_error}")


def _extract_repo_root(zip_bytes: bytes, target_dir: Path) -> Path:
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        zf.extractall(target_dir)
    children = [p for p in target_dir.iterdir() if p.is_dir()]
    return children[0] if len(children) == 1 else target_dir


async def seed_open_recipes_from_github(
    db: AsyncSession,
    sources: list[str] | None = None,
) -> dict[str, int | dict[str, int]]:
    selected = sources or ["howtocook", "cooklikehoc"]
    all_records: list[dict] = []
    source_counts: dict[str, int] = {}

    async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=12.0)) as client:
        with tempfile.TemporaryDirectory(prefix="kitchen_seed_") as tmp:
            tmp_path = Path(tmp)
            for src in selected:
                urls = GITHUB_ARCHIVE_CANDIDATES.get(src)
                if not urls:
                    continue
                zip_bytes = await _download_zip_with_fallback(client, urls)
                repo_root = _extract_repo_root(zip_bytes, tmp_path / src)
                parsed = scan_repo(repo_root, src)
                source_counts[src] = len(parsed)
                all_records.extend(parsed)

    created, updated = await upsert_catalog_recipes(db, all_records)
    total_catalog = int(
        (await db.execute(select(func.count(Recipe.id)).where(Recipe.household_id.is_(None)))).scalar() or 0
    )
    return {
        "created": created,
        "updated": updated,
        "parsed_total": len(all_records),
        "total_catalog": total_catalog,
        "sources": source_counts,
    }
