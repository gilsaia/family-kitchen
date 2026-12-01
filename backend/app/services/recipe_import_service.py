"""Shared Markdown recipe parser & fast Markdown-only CDN/GitHub seeder (HowToCook + CookLikeHOC)."""
from __future__ import annotations

import asyncio
import logging
import posixpath
import re
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from urllib.parse import quote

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
SKIP_DIR_PARTS = {"tips", "starsystem", "template", "images", "docs", "docker_support", ".github", ".vitepress"}

STAR_RE = re.compile(r"★+")
TIMER_MIN_RE = re.compile(r"(\d+)\s*(?:分钟|min)")
TIMER_SEC_RE = re.compile(r"(\d+)\s*(?:秒|s\b)")
BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.、)])\s+(.*)$")
AMOUNT_SPLIT_RE = re.compile(
    r"^(?P<name>[^:：\d（(]+?)\s*(?:[:：\s]+(?P<amount>\d+(?:\.\d+)?(?:\s*[-~～]\s*\d+(?:\.\d+)?)?\s*[a-zA-Z\u4e00-\u9fa5/%]*|适量|少许|半[个根勺碗块片]|一[个根勺碗块片把盒袋]|[几数][个根片瓣段])?)?(?:\s*[（(](?P<note>[^）)]+)[）)])?$"
)
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
MD_IMAGE_RE = re.compile(r"!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")

REMOTE_REPOS: dict[str, dict[str, str]] = {
    "howtocook": {
        "repo": "Anduin2017/HowToCook",
        "branch": "master",
        "prefix": "dishes/",
    },
    "cooklikehoc": {
        "repo": "Gar-b-age/CookLikeHOC",
        "branch": "main",
        "prefix": "",
    },
}


def resolve_recipe_image_url(raw_src: str, rel_path: str, source_type: str) -> str | None:
    src = raw_src.strip().strip("<>")
    if not src or src.startswith("data:"):
        return None
    if src.startswith("https://"):
        return src[:512]
    if src.startswith("http://"):
        return ("https://" + src[len("http://") :])[:512]

    meta = REMOTE_REPOS.get(source_type)
    if not meta:
        return None
    parent_dir = str(PurePosixPath(rel_path).parent)
    if parent_dir == ".":
        parent_dir = ""
    normalized = posixpath.normpath(posixpath.join(parent_dir, src)).lstrip("/")
    if normalized.startswith(".."):
        return None
    quoted = quote(normalized, safe="/")
    return f"https://cdn.jsdelivr.net/gh/{meta['repo']}@{meta['branch']}/{quoted}"[:512]


def _extract_images_from_line(line: str, rel_path: str, source_type: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for m in MD_IMAGE_RE.finditer(line):
        url = resolve_recipe_image_url(m.group("src"), rel_path, source_type)
        if url:
            found.append((m.group("alt").strip(), url))
    return found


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


def parse_markdown_text(text: str, rel_path: str, source_type: str) -> dict | None:
    if len(text.strip()) < 40:
        return None

    posix = PurePosixPath(rel_path)
    parent_folder = posix.parent.name
    if parent_folder == posix.stem and len(posix.parts) >= 3:
        parent_folder = posix.parent.parent.name

    category = FOLDER_CATEGORY_MAP.get(parent_folder, "家常炒菜")

    lines = text.splitlines()
    title = strip_md_links(posix.stem)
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
    intro_images: list[str] = []
    all_images: list[tuple[str, str]] = []

    for ln in sections.get("_intro", []):
        for alt, img_url in _extract_images_from_line(ln, rel_path, source_type):
            intro_images.append(img_url)
            all_images.append((alt, img_url))

    for sec_name, sec_lines in sections.items():
        lower_sec = sec_name.lower()
        if any(k in lower_sec for k in ("原料", "配料", "食材", "计算", "准备", "用料", "材料")):
            for ln in sec_lines:
                all_images.extend(_extract_images_from_line(ln, rel_path, source_type))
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
                line_imgs = _extract_images_from_line(ln, rel_path, source_type)
                all_images.extend(line_imgs)
                step_img_url = line_imgs[0][1] if line_imgs else None

                bm = BULLET_RE.match(ln)
                content = bm.group(1).strip() if bm else ln.strip()
                content = re.sub(r"^\d+[.、)]\s*", "", content).strip()
                content = strip_md_links(MD_IMAGE_RE.sub("", content)).strip()
                if not content or content.startswith(">") or content.startswith("#"):
                    # Standalone image line right after a step attaches to that step
                    if step_img_url and steps and not steps[-1].get("image_url"):
                        steps[-1]["image_url"] = step_img_url
                    continue
                if len(content) < 4:
                    if step_img_url and steps and not steps[-1].get("image_url"):
                        steps[-1]["image_url"] = step_img_url
                    continue
                short_title = re.split(r"[，。；：,:;]", content)[0][:18]
                step_obj: dict = {
                    "order": len(steps) + 1,
                    "title": short_title or f"步骤 {len(steps) + 1}",
                    "detail": content,
                    "timer_sec": extract_timer_seconds(content),
                }
                if step_img_url:
                    step_obj["image_url"] = step_img_url
                steps.append(step_obj)
        elif any(k in lower_sec for k in ("附加", "注意", "贴士", "技巧", "关键", "说明")):
            for ln in sec_lines:
                all_images.extend(_extract_images_from_line(ln, rel_path, source_type))
                bm = BULLET_RE.match(ln)
                content = bm.group(1).strip() if bm else ln.strip()
                content = MD_IMAGE_RE.sub("", content).strip()
                if content and len(content) >= 6 and not content.startswith("如果您遵循"):
                    key_points.append(content[:200])
        elif sec_name != "_intro":
            for ln in sec_lines:
                all_images.extend(_extract_images_from_line(ln, rel_path, source_type))

    if not steps and not ingredients:
        return None

    # Pick cover image: prefer explicit preview/finished photo, then intro image, then last image in doc
    cover_url: str | None = None
    for alt, url in all_images:
        if any(k in alt for k in ("成品", "预览", title[:4])) or "成品" in url:
            cover_url = url
            break
    if not cover_url and intro_images:
        cover_url = intro_images[0]
    if not cover_url and all_images:
        cover_url = all_images[-1][1]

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
        "cover_url": cover_url,
        "tags": list(dict.fromkeys(tags)),
        "ingredients": ingredients,
        "steps": steps,
        "key_points": key_points[:6],
        "extra_meta": {"rel_path": rel_path},
    }


def parse_markdown_recipe(
    md_path: Path,
    root_dir: Path,
    source_type: str,
) -> dict | None:
    text = md_path.read_text(encoding="utf-8", errors="ignore")
    rel_path = md_path.relative_to(root_dir).as_posix()
    return parse_markdown_text(text, rel_path, source_type)


def _should_include_md(rel_path: str, prefix: str = "") -> bool:
    if not rel_path.lower().endswith(".md"):
        return False
    if prefix and not rel_path.startswith(prefix):
        return False
    posix = PurePosixPath(rel_path)
    if posix.name.lower() in SKIP_FILENAMES:
        return False
    if any(part.startswith(".") or part in SKIP_DIR_PARTS for part in posix.parts[:-1]):
        return False
    return True


def scan_repo(repo_dir: Path, source_type: str) -> list[dict]:
    results: list[dict] = []
    search_root = repo_dir / "dishes" if (repo_dir / "dishes").is_dir() else repo_dir
    for md_path in sorted(search_root.rglob("*.md")):
        rel_path = md_path.relative_to(repo_dir).as_posix()
        if not _should_include_md(rel_path):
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

    batch_ops = 0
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
                "cover_url",
                "tags",
                "ingredients",
                "steps",
                "key_points",
                "extra_meta",
            ):
                setattr(existing, field, rec[field])
            updated += 1
        batch_ops += 1
        if batch_ops % 100 == 0:
            await db.commit()

    await db.commit()
    return created, updated


def _flatten_jsdelivr_tree(nodes: list[dict], prefix: str = "") -> list[str]:
    paths: list[str] = []
    for node in nodes:
        name = str(node.get("name") or "")
        full = f"{prefix}/{name}" if prefix else name
        if node.get("type") == "directory":
            paths.extend(_flatten_jsdelivr_tree(node.get("files") or [], full))
        elif node.get("type") == "file":
            paths.append(full)
    return paths


async def _fetch_repo_md_paths(client: httpx.AsyncClient, repo: str, branch: str, prefix: str) -> list[str]:
    # Primary: jsDelivr package tree API (no rate limit, China-friendly CDN, ~100KB JSON)
    try:
        r = await client.get(f"https://data.jsdelivr.com/v1/package/gh/{repo}@{branch}", timeout=15.0)
        r.raise_for_status()
        data = r.json()
        all_files = _flatten_jsdelivr_tree(data.get("files") or [])
        md_files = sorted(p for p in all_files if _should_include_md(p, prefix))
        if md_files:
            return md_files
    except Exception as exc:  # noqa: BLE001
        print(f"[seed] jsDelivr tree failed for {repo}: {exc}", flush=True)

    # Fallback: GitHub Git Trees API
    r = await client.get(
        f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1",
        headers={"Accept": "application/vnd.github+json"},
        timeout=15.0,
    )
    r.raise_for_status()
    tree = r.json().get("tree") or []
    return sorted(
        item["path"]
        for item in tree
        if item.get("type") == "blob" and _should_include_md(str(item.get("path") or ""), prefix)
    )


async def _fetch_single_md(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    repo: str,
    branch: str,
    rel_path: str,
) -> str | None:
    quoted = quote(rel_path, safe="/")
    urls = (
        f"https://cdn.jsdelivr.net/gh/{repo}@{branch}/{quoted}",
        f"https://fastly.jsdelivr.net/gh/{repo}@{branch}/{quoted}",
        f"https://raw.githubusercontent.com/{repo}/{branch}/{quoted}",
    )
    async with sem:
        for url in urls:
            try:
                resp = await client.get(url, timeout=httpx.Timeout(10.0, connect=6.0))
                if resp.status_code == 200 and resp.text:
                    return resp.text
            except Exception:  # noqa: BLE001
                continue
    return None


async def seed_open_recipes_from_github(
    db: AsyncSession,
    sources: list[str] | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> dict[str, int | dict[str, int]]:
    """Downloads ONLY Markdown files (~1.1 MB total, skipping 115+ MB of images) via jsDelivr CDN."""
    selected = sources or ["howtocook", "cooklikehoc"]
    all_records: list[dict] = []
    source_counts: dict[str, int] = {}

    def report(msg: str) -> None:
        print(f"[seed] {msg}", flush=True)
        if on_progress:
            on_progress(msg)

    sem = asyncio.Semaphore(24)
    limits = httpx.Limits(max_connections=30, max_keepalive_connections=20)
    async with httpx.AsyncClient(limits=limits, follow_redirects=True) as client:
        for src in selected:
            meta = REMOTE_REPOS.get(src)
            if not meta:
                continue
            repo, branch, prefix = meta["repo"], meta["branch"], meta["prefix"]
            report(f"正在获取 {src} 菜谱目录...")
            md_paths = await _fetch_repo_md_paths(client, repo, branch, prefix)
            report(f"正在并发拉取 {src}（共 {len(md_paths)} 篇纯文本菜谱）...")

            total_files = len(md_paths)
            done = 0

            async def _fetch_and_parse(
                path: str,
                _repo: str = repo,
                _branch: str = branch,
                _src: str = src,
                _total: int = total_files,
            ) -> dict | None:
                nonlocal done
                text = await _fetch_single_md(client, sem, _repo, _branch, path)
                done += 1
                if done % 80 == 0 or done == _total:
                    report(f"正在拉取 {_src}：{done}/{_total}")
                if not text:
                    return None
                return parse_markdown_text(text, path, _src)

            results = await asyncio.gather(*(_fetch_and_parse(p) for p in md_paths))
            valid = [r for r in results if r is not None]
            source_counts[src] = len(valid)
            all_records.extend(valid)
            report(f"{src} 解析完成：{len(valid)} 道有效菜谱")

    if not all_records:
        raise RuntimeError("未能拉取到任何开源菜谱，请检查云端出网连接后重试")

    report(f"正在写入数据库（共 {len(all_records)} 道菜谱）...")
    created, updated = await upsert_catalog_recipes(db, all_records)
    total_catalog = int(
        (await db.execute(select(func.count(Recipe.id)).where(Recipe.household_id.is_(None)))).scalar() or 0
    )
    report(f"同步完成：新增 {created}，更新 {updated}，总计 {total_catalog} 道")
    return {
        "created": created,
        "updated": updated,
        "parsed_total": len(all_records),
        "total_catalog": total_catalog,
        "sources": source_counts,
    }
