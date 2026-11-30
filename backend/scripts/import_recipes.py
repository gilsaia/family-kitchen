"""Idempotent importer for HowToCook and CookLikeHOC Markdown recipe repositories.

Usage:
    # Import from local cloned folders
    uv run python scripts/import_recipes.py \
        --howtocook-dir ../../data-sources/HowToCook \
        --cooklikehoc-dir ../../data-sources/CookLikeHOC

    # Or download directly from GitHub inside a private-VPC container (no public DB needed)
    uv run python scripts/import_recipes.py --from-github
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

# Ensure `app` package is importable when invoked directly
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.services.recipe_import_service import (  # noqa: E402, F401
    extract_timer_seconds,
    parse_ingredient_line,
    parse_markdown_recipe,
    scan_repo,
    seed_open_recipes_from_github,
    strip_md_links,
    upsert_catalog_recipes,
)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Import HowToCook and CookLikeHOC recipes into database.")
    parser.add_argument("--howtocook-dir", type=Path, default=None)
    parser.add_argument("--cooklikehoc-dir", type=Path, default=None)
    parser.add_argument("--from-github", action="store_true", help="Download archives directly from GitHub")
    args = parser.parse_args()

    if args.from_github:
        async with AsyncSessionLocal() as db:
            summary = await seed_open_recipes_from_github(db)
        print(f"GitHub seed complete: {summary}")
        return

    all_records: list[dict] = []
    if args.howtocook_dir and args.howtocook_dir.is_dir():
        htc = scan_repo(args.howtocook_dir, "howtocook")
        print(f"Parsed {len(htc)} recipes from HowToCook ({args.howtocook_dir})")
        all_records.extend(htc)
    if args.cooklikehoc_dir and args.cooklikehoc_dir.is_dir():
        hoc = scan_repo(args.cooklikehoc_dir, "cooklikehoc")
        print(f"Parsed {len(hoc)} recipes from CookLikeHOC ({args.cooklikehoc_dir})")
        all_records.extend(hoc)

    if not all_records:
        print("No recipe repositories found. Pass --howtocook-dir / --cooklikehoc-dir or --from-github.")
        return

    async with AsyncSessionLocal() as db:
        created, updated = await upsert_catalog_recipes(db, all_records)
    print(f"Import complete: {created} created, {updated} updated (total {len(all_records)}).")


if __name__ == "__main__":
    asyncio.run(main())
