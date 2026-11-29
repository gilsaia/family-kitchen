from __future__ import annotations

from pathlib import Path

import pytest

from app.models.entities import Recipe
from scripts.import_recipes import parse_markdown_recipe


@pytest.mark.asyncio
async def test_auth_whitelist_and_household_bootstrap(test_client):
    client, _ds, _sf = test_client

    # Default dev admin auto-bootstraps household_id=1 as owner with approved status & AI enabled
    me_resp = await client.get("/api/users/me", headers={"x-wx-openid": "dev-admin-openid"})
    assert me_resp.status_code == 200
    admin = me_resp.json()
    assert admin["role"] == "owner"
    assert admin["is_super_admin"] is True
    assert admin["membership_status"] == "approved"
    assert admin["ai_enabled"] is True
    assert admin["household_id"] == 1

    # New family member starts as pending approval and cannot access kitchen or AI APIs
    member_resp = await client.get("/api/users/me", headers={"x-wx-openid": "member-openid-1"})
    assert member_resp.status_code == 200
    member = member_resp.json()
    assert member["role"] == "member"
    assert member["membership_status"] == "pending"
    assert member["ai_enabled"] is False
    assert member["household_id"] == 1

    # Pending user CAN update own nickname and request note so admin knows who is requesting access
    rename = await client.patch(
        "/api/users/me",
        headers={"x-wx-openid": "member-openid-1"},
        json={"nickname": "妈妈", "request_note": "刚扫码，请通过一下"},
    )
    assert rename.status_code == 200
    assert rename.json()["nickname"] == "妈妈"
    assert rename.json()["request_note"] == "刚扫码，请通过一下"

    # Pending user is blocked from recipes, meal plans, shopping, and AI endpoints
    assert (await client.get("/api/recipes", headers={"x-wx-openid": "member-openid-1"})).status_code == 403
    assert (await client.get("/api/meal-plans", headers={"x-wx-openid": "member-openid-1"})).status_code == 403
    assert (await client.get("/api/shopping", headers={"x-wx-openid": "member-openid-1"})).status_code == 403
    assert (
        await client.post(
            "/api/agent/parse-recipe",
            headers={"x-wx-openid": "member-openid-1"},
            json={"raw_text": "青椒肉丝做法"},
        )
    ).status_code == 403

    # Admin sees pending request and approves membership (without AI first)
    pending_list = await client.get("/api/users/pending", headers={"x-wx-openid": "dev-admin-openid"})
    assert pending_list.status_code == 200
    assert len(pending_list.json()) == 1
    assert pending_list.json()[0]["nickname"] == "妈妈"

    approve = await client.post(
        f"/api/users/{member['id']}/approve",
        headers={"x-wx-openid": "dev-admin-openid"},
        json={"ai_enabled": False},
    )
    assert approve.status_code == 200
    assert approve.json()["membership_status"] == "approved"
    assert approve.json()["ai_enabled"] is False

    # Approved member can now browse recipes, but still blocked from AI until whitelisted
    assert (await client.get("/api/recipes", headers={"x-wx-openid": "member-openid-1"})).status_code == 200
    assert (
        await client.post(
            "/api/agent/parse-recipe",
            headers={"x-wx-openid": "member-openid-1"},
            json={"raw_text": "青椒肉丝做法"},
        )
    ).status_code == 403

    # Admin enables AI whitelist for member
    grant = await client.patch(
        f"/api/users/{member['id']}",
        headers={"x-wx-openid": "dev-admin-openid"},
        json={"ai_enabled": True, "monthly_ai_quota": 50},
    )
    assert grant.status_code == 200
    assert grant.json()["ai_enabled"] is True

    # Member can now invoke Agent
    allowed = await client.post(
        "/api/agent/parse-recipe",
        headers={"x-wx-openid": "member-openid-1"},
        json={"raw_text": "小炒黄牛肉"},
    )
    assert allowed.status_code == 202

    # Admin revokes member -> immediately revokes both kitchen and AI access
    rev = await client.post(
        f"/api/users/{member['id']}/revoke",
        headers={"x-wx-openid": "dev-admin-openid"},
    )
    assert rev.status_code == 200
    assert rev.json()["membership_status"] == "revoked"
    assert rev.json()["ai_enabled"] is False
    assert (await client.get("/api/recipes", headers={"x-wx-openid": "member-openid-1"})).status_code == 403
    assert (
        await client.post(
            "/api/agent/parse-recipe",
            headers={"x-wx-openid": "member-openid-1"},
            json={"raw_text": "小炒黄牛肉"},
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_recipe_catalog_fork_search_and_logs(test_client):
    client, _ds, session_factory = test_client

    # Seed a shared catalog recipe (household_id=None)
    async with session_factory() as db:
        cat_recipe = Recipe(
            household_id=None,
            title="青椒肉丝",
            stage="catalog",
            source_type="cooklikehoc",
            source_key="cooklikehoc:炒菜/青椒肉丝.md",
            category="家常炒菜",
            tags=["下饭", "快手"],
            ingredients=[
                {"name": "猪里脊肉", "amount": "200", "unit": "g", "category": "肉禽蛋", "is_staple": False},
                {"name": "青椒", "amount": "2", "unit": "根", "category": "蔬菜", "is_staple": False},
                {"name": "生抽", "amount": "1", "unit": "勺", "category": "基础调料", "is_staple": True},
            ],
            steps=[{"order": 1, "title": "滑炒", "detail": "热锅冷油滑肉丝", "timer_sec": 45}],
            key_points=["横纹切肉丝"],
        )
        db.add(cat_recipe)
        await db.commit()
        await db.refresh(cat_recipe)
        cat_id = cat_recipe.id

    # Search finds catalog recipe by ingredient
    search_res = await client.get("/api/recipes?q=猪里脊")
    assert search_res.status_code == 200
    assert search_res.json()["total"] == 1
    assert search_res.json()["items"][0]["id"] == cat_id

    # Fork catalog recipe into household candidate pool
    fork_res = await client.post(f"/api/recipes/{cat_id}/fork?target_stage=candidate")
    assert fork_res.status_code == 200
    forked = fork_res.json()
    assert forked["id"] != cat_id
    assert forked["stage"] == "candidate"
    assert forked["parent_recipe_id"] == cat_id

    # Listing recipes deduplicates the forked catalog item
    list_res = await client.get("/api/recipes")
    assert list_res.json()["total"] == 1
    assert list_res.json()["items"][0]["id"] == forked["id"]

    # Adding a cooking practice log promotes recipe to 'house'
    log_res = await client.post(
        f"/api/recipes/{forked['id']}/logs",
        json={"cooked_on": "2026-11-29", "rating": 5, "feedback": "生抽放少半勺刚好"},
    )
    assert log_res.status_code == 201
    detail_res = await client.get(f"/api/recipes/{forked['id']}")
    assert detail_res.json()["stage"] == "house"
    assert len(detail_res.json()["cooking_logs"]) == 1


@pytest.mark.asyncio
async def test_meal_plan_random_pick_and_shopping_aggregation(test_client):
    client, _ds, _sf = test_client

    r1 = (
        await client.post(
            "/api/recipes",
            json={
                "title": "青椒肉丝",
                "stage": "house",
                "category": "家常炒菜",
                "ingredients": [
                    {"name": "猪里脊肉", "amount": "200", "unit": "g"},
                    {"name": "青椒", "amount": "2", "unit": "根"},
                    {"name": "生抽", "amount": "1", "unit": "勺"},
                ],
                "steps": [{"order": 1, "title": "炒", "detail": "大火快炒", "timer_sec": 60}],
            },
        )
    ).json()

    r2 = (
        await client.post(
            "/api/recipes",
            json={
                "title": "农家小炒肉",
                "stage": "candidate",
                "category": "荤菜",
                "ingredients": [
                    {"name": "猪里脊肉", "amount": "150", "unit": "g"},
                    {"name": "青椒", "amount": "3", "unit": "根"},
                    {"name": "盐", "amount": "适量", "unit": ""},
                ],
                "steps": [{"order": 1, "title": "煸炒", "detail": "煸出油后合炒", "timer_sec": 90}],
            },
        )
    ).json()

    # Random pick returns available dishes
    pick = await client.post("/api/meal-plans/random-pick", json={"count": 2})
    assert pick.status_code == 200
    assert len(pick.json()) == 2

    # Schedule both recipes on same week
    await client.post("/api/meal-plans", json={"plan_date": "2026-11-30", "meal_type": "dinner", "recipe_id": r1["id"]})
    await client.post("/api/meal-plans", json={"plan_date": "2026-12-01", "meal_type": "dinner", "recipe_id": r2["id"]})

    # Generate shopping list
    gen = await client.post(
        "/api/shopping/generate",
        json={"start_date": "2026-11-30", "end_date": "2026-12-06", "week_key": "2026-W49"},
    )
    assert gen.status_code == 200
    data = gen.json()
    assert data["week_key"] == "2026-W49"
    assert data["fresh_remaining"] == 2

    meat_items = data["fresh_groups"]["肉禽蛋"]
    veg_items = data["fresh_groups"]["蔬菜"]
    assert meat_items[0]["ingredient_name"] == "猪里脊肉"
    assert meat_items[0]["amount_display"] == "350g"
    assert set(meat_items[0]["source_recipes"]) == {"青椒肉丝", "农家小炒肉"}
    assert veg_items[0]["ingredient_name"] == "青椒"
    assert veg_items[0]["amount_display"] == "5根"

    # Staples are automatically separated and folded
    staple_names = {s["ingredient_name"] for s in data["staples"]}
    assert staple_names == {"生抽", "盐"}

    # Check off meat item + add manual item, then regenerate and verify preservation
    await client.patch(f"/api/shopping/items/{meat_items[0]['id']}", json={"checked": True})
    await client.post(
        "/api/shopping/items",
        json={"week_key": "2026-W49", "ingredient_name": "鲜牛奶", "amount_display": "2盒", "category": "其他"},
    )
    regen = await client.post(
        "/api/shopping/generate",
        json={"start_date": "2026-11-30", "end_date": "2026-12-06", "week_key": "2026-W49"},
    )
    regen_data = regen.json()
    assert regen_data["fresh_groups"]["肉禽蛋"][0]["checked"] is True
    assert any(i["ingredient_name"] == "鲜牛奶" for i in regen_data["fresh_groups"]["其他"])


@pytest.mark.asyncio
async def test_agent_parse_search_merge_and_plan_week(test_client):
    client, fake_ds, _sf = test_client

    # 1. Parse recipe via URL (uses DeepSeek native Fetch + structured JSON)
    parse_resp = await client.post(
        "/api/agent/parse-recipe",
        json={"source_url": "https://example.com/beef-stir-fry", "user_notes": "少放辣"},
    )
    assert parse_resp.status_code == 202
    task_id = parse_resp.json()["id"]

    task_res = await client.get(f"/api/agent/tasks/{task_id}")
    assert task_res.status_code == 200
    assert task_res.json()["status"] == "succeeded"
    assert task_res.json()["result_payload"]["title"] == "小炒黄牛肉"
    assert any(c["method"] == "fetch_url_markdown" for c in fake_ds.calls)

    # Apply parsed recipe into candidate pool
    apply_res = await client.post(f"/api/agent/tasks/{task_id}/apply", json={"target_stage": "candidate"})
    assert apply_res.status_code == 200
    recipe_id = apply_res.json()["recipe_id"]

    # 2. Search recipes with DeepSeek native web search
    search_resp = await client.post(
        "/api/agent/search-recipes",
        json={"query": "少油快手晚餐", "use_web_search": True},
    )
    assert search_resp.status_code == 202
    s_task = (await client.get(f"/api/agent/tasks/{search_resp.json()['id']}")).json()
    assert s_task["status"] == "succeeded"
    assert len(s_task["result_payload"]["recommendations"]) == 1
    assert any(c["method"] == "web_tools_json" and c["enable_search"] for c in fake_ds.calls)

    # 3. Cooking log -> Agent merge feedback -> Apply bumps version to V2 and marks internalized
    log = (
        await client.post(
            f"/api/recipes/{recipe_id}/logs",
            json={"rating": 4, "feedback": "生抽略咸，下次减到1勺"},
        )
    ).json()

    merge_resp = await client.post(
        "/api/agent/merge-feedback",
        json={"recipe_id": recipe_id, "log_id": log["id"]},
    )
    assert merge_resp.status_code == 202
    m_task_id = merge_resp.json()["id"]
    m_task = (await client.get(f"/api/agent/tasks/{m_task_id}")).json()
    assert m_task["status"] == "succeeded"

    apply_merge = await client.post(f"/api/agent/tasks/{m_task_id}/apply", json={"target_stage": "house"})
    assert apply_merge.status_code == 200
    assert apply_merge.json()["version"] == 2

    updated_recipe = (await client.get(f"/api/recipes/{recipe_id}")).json()
    assert updated_recipe["version"] == 2
    assert updated_recipe["cooking_logs"][0]["internalized"] is True

    # 4. Plan week
    plan_resp = await client.post(
        "/api/agent/plan-week",
        json={"start_date": "2026-12-01", "days": 3, "diners": 2, "use_reasoner": True},
    )
    assert plan_resp.status_code == 202
    p_task = (await client.get(f"/api/agent/tasks/{plan_resp.json()['id']}")).json()
    assert p_task["status"] == "succeeded"
    assert len(p_task["result_payload"]["days"]) == 1


def test_markdown_importer_parser(tmp_path: Path):
    dish_dir = tmp_path / "dishes" / "meat_dish"
    dish_dir.mkdir(parents=True)
    md_file = dish_dir / "小炒肉.md"
    md_file.write_text(
        """# 小炒肉的做法

香辣下饭的经典家常菜。
预估烹饪难度：★★★

## 必备原料和工具
- 五花肉
- 青椒
- 生抽

## 计算
- 五花肉 500g
- 青椒 3根
- 生抽 10ml

## 操作
1. 五花肉切片腌制 15 分钟
2. 大火煸炒 40 秒出锅

## 附加内容
- 肉片一定要煸出油才香
""",
        encoding="utf-8",
    )

    rec = parse_markdown_recipe(md_file, tmp_path, "howtocook")
    assert rec is not None
    assert rec["title"] == "小炒肉"
    assert rec["category"] == "荤菜"
    assert rec["difficulty"] == "中等"
    by_name = {i["name"]: i for i in rec["ingredients"]}
    assert by_name["五花肉"]["amount"] == "500g"
    assert by_name["生抽"]["is_staple"] is True
    assert rec["steps"][0]["timer_sec"] == 900
    assert rec["steps"][1]["timer_sec"] == 40
    assert len(rec["key_points"]) == 1


@pytest.mark.asyncio
async def test_household_byok_encrypted_api_key(test_client):
    client, _ds, session_factory = test_client

    # Bootstrap admin & approved non-admin member
    await client.get("/api/users/me", headers={"x-wx-openid": "dev-admin-openid"})
    member = (await client.get("/api/users/me", headers={"x-wx-openid": "member-byok"})).json()
    await client.post(
        f"/api/users/{member['id']}/approve",
        headers={"x-wx-openid": "dev-admin-openid"},
        json={"ai_enabled": True},
    )

    # Non-admin member cannot read or write household AI key
    assert (await client.get("/api/household/ai-config", headers={"x-wx-openid": "member-byok"})).status_code == 403
    assert (
        await client.put(
            "/api/household/ai-config",
            headers={"x-wx-openid": "member-byok"},
            json={"api_key": "sk-hijack"},
        )
    ).status_code == 403

    # Admin stores household's own DeepSeek API Key
    secret_key = "sk-deepseek-household-9876543210abcd"
    put_res = await client.put(
        "/api/household/ai-config",
        headers={"x-wx-openid": "dev-admin-openid"},
        json={"api_key": secret_key, "chat_model": "deepseek-chat"},
    )
    assert put_res.status_code == 200
    body = put_res.json()
    assert body["has_api_key"] is True
    assert body["key_hint"] == "sk-d****abcd"
    assert secret_key not in str(body)

    # Verify DB stores ciphertext (not plaintext) and resolves back to original key
    from sqlalchemy import select
    from app.agent.workflows import resolve_household_deepseek_client
    from app.models.entities import HouseholdAIConfig

    async with session_factory() as db:
        cfg = (await db.execute(select(HouseholdAIConfig))).scalar_one()
        assert cfg.encrypted_api_key is not None
        assert secret_key not in cfg.encrypted_api_key
        resolved = await resolve_household_deepseek_client(db, household_id=1)
        assert resolved.api_key == secret_key


@pytest.mark.asyncio
async def test_kitchen_harness_skills_research_fridge_and_repair(test_client):
    client, _ds, _sf = test_client

    # 1. Verify all 6 SKILL.md files are discovered dynamically
    skills_res = await client.get("/api/agent/skills")
    assert skills_res.status_code == 200
    skill_names = {s["name"] for s in skills_res.json()}
    assert {
        "recipe-parse",
        "recipe-research",
        "recipe-search",
        "fridge-leftover",
        "weekly-menu",
        "feedback-merge",
    }.issubset(skill_names)

    # 2. Named chef deep research + 1-click apply saves sources in extra_meta
    r_resp = await client.post("/api/agent/research-recipe", json={"topic": "王刚 回锅肉"})
    assert r_resp.status_code == 202
    r_task = (await client.get(f"/api/agent/tasks/{r_resp.json()['id']}")).json()
    assert r_task["status"] == "succeeded"
    assert r_task["result_payload"]["title"] == "回锅肉（王刚家用版）"
    assert r_task["result_payload"]["_harness_meta"]["skill"] == "recipe-research"
    assert r_task["result_payload"]["_harness_meta"]["repaired"] is False

    applied = (await client.post(f"/api/agent/tasks/{r_task['id']}/apply", json={"target_stage": "candidate"})).json()
    saved = (await client.get(f"/api/recipes/{applied['recipe_id']}")).json()
    assert saved["extra_meta"]["sources"][0]["site"] == "下厨房"

    # 3. Auto-repair loop recovers when first pass returns incomplete schema
    repair_resp = await client.post("/api/agent/research-recipe", json={"topic": "TRIGGER_REPAIR 回锅肉"})
    repair_task = (await client.get(f"/api/agent/tasks/{repair_resp.json()['id']}")).json()
    assert repair_task["status"] == "succeeded"
    assert repair_task["result_payload"]["_harness_meta"]["repaired"] is True
    assert repair_task["result_payload"]["_harness_meta"]["attempts"] == 2

    # 4. Blocked anti-bot WeChat URL fails gracefully with clear user guidance
    blocked_resp = await client.post(
        "/api/agent/parse-recipe",
        json={"source_url": "http://mp.weixin.qq.com/s?__biz=test"},
    )
    blocked_task = (await client.get(f"/api/agent/tasks/{blocked_resp.json()['id']}")).json()
    assert blocked_task["status"] == "failed"
    assert "反爬" in blocked_task["error_message"] or "验证" in blocked_task["error_message"]

    # 5. Fridge leftover reverse planning + 1-click apply into meal plans & shopping list
    f_resp = await client.post(
        "/api/agent/fridge-plan",
        json={"ingredients": ["半颗大白菜", "五花肉 300g", "粉丝"], "include_pantry": False},
    )
    assert f_resp.status_code == 202
    f_task = (await client.get(f"/api/agent/tasks/{f_resp.json()['id']}")).json()
    assert f_task["status"] == "succeeded"
    assert len(f_task["result_payload"]["dishes"]) >= 1
    assert f_task["result_payload"]["_harness_meta"]["skill"] == "fridge-leftover"

    f_apply = (await client.post(f"/api/agent/tasks/{f_task['id']}/apply", json={})).json()
    assert f_apply["applied"] is True
    assert f_apply["created_plans"] >= 1
    assert f_apply["created_shopping"] >= 1

    # 6. Plan week + 1-click apply writes meal plans into DB
    w_resp = await client.post(
        "/api/agent/plan-week",
        json={"start_date": "2026-12-01", "days": 2, "diners": 2},
    )
    w_task = (await client.get(f"/api/agent/tasks/{w_resp.json()['id']}")).json()
    assert w_task["status"] == "succeeded"
    w_apply = (await client.post(f"/api/agent/tasks/{w_task['id']}/apply", json={})).json()
    assert w_apply["applied"] is True
    assert w_apply["created_plans"] >= 1
