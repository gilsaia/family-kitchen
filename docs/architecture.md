# 系统架构文档（Family Kitchen）

> 本文档随代码演进实时维护，记录当前仓库的总体架构、数据模型、权限隔离与 DeepSeek Agent 工作流。

## 1. 总体架构

```mermaid
flowchart TD
    subgraph Client["前端层 (uni-app: Vue 3 + TS + wot-design-uni)"]
        MP["微信小程序体验版 (暖米白 × 番茄橙)"]
        H5["可选扩展: H5 网页版"]
        REQ["自适应请求层 (线上 callContainer 免域名 / 本地 HTTP)"]
        MP --> REQ
        H5 --> REQ
    end

    subgraph CloudRun["后端层 (微信云托管: Python 3.12 + uv + FastAPI)"]
        AUTH["Fail-Closed 身份与 RBAC 守卫 (x-wx-openid + household_members)"]
        API["核心业务 API (菜谱 / 菜单 / 买菜清单 / 复盘 / 审批)"]
        TASK["异步任务引擎 (BackgroundTasks + agent_tasks 防 15s 超时)"]
        AGENT["DeepSeek Agent 服务 (结构化解析 / 联网搜菜 / 复盘内化 / 周规划)"]
        AUTH --> API
        AUTH --> TASK
        TASK --> AGENT
    end

    subgraph Data["数据与外部能力层"]
        PG[("PostgreSQL 16 (JSONB + GIN 索引 + 预留 pgvector)")]
        DS["DeepSeek 官方 API (单一 Key: Chat + Reasoner + 原生 web_search / read_url)"]
        SEED["开源中式菜谱导入脚本 (HowToCook 374 + CookLikeHOC 294)"]
    end

    REQ --> AUTH
    API --> PG
    TASK --> PG
    AGENT --> DS
    SEED --> PG
```

## 2. 技术栈定稿

| 层级 | 选型 | 说明 |
| :--- | :--- | :--- |
| **前端** | `uni-app`（Vue 3 + TypeScript + Vite + `wot-design-uni`） | 方案 A 暖米白 `#FAF7F2` × 番茄橙 `#D95D39` × 青椒绿 `#3E8E63` × 琥珀黄 `#C48319`；支持微信小程序体验版与未来 H5 双端。 |
| **后端** | Python 3.12 + `uv` + FastAPI + Pydantic v2 + SQLAlchemy 2.0 (`asyncpg`) + Alembic | 异步高并发，Alembic 严格管理版本迁移，零重型 Agent 框架依赖。 |
| **数据库** | **PostgreSQL 16**（开发机 `pgvector/pgvector:pg16`；线上推荐腾讯云 PostgreSQL 基础版 1C2G 同 VPC 内网直连） | 关系骨架 + `JSONB` 弹性存非标准菜谱食材/步骤/扩展元信息 + 原生 `pgvector` 就绪。 |
| **AI 引擎** | **DeepSeek 官方 API**（分家庭 BYOK 加密密钥） | 全链路默认使用 **`deepseek-flash`**（DS V4.1 Flash），同时负责结构化 JSON、复盘内化、周菜单规划及原生服务端 `deepseek_web_search` / `deepseek_read_url`（预留按家庭切换其他模型）。 |
| **部署** | 微信云托管（CloudRun） | 关闭公网访问仅留 `callContainer` 私有专线，免域名、免 ICP 备案，闲置缩容到 0。 |

## 3. 数据库与多家庭隔离模型

完整权限模型详见 [security_architecture.md](security_architecture.md)。核心表结构如下：

* **`households`**：家庭空间实体（v1 仅存在默认家庭 `id = 1`，不开放新建家庭接口）。
* **`users`**：全局微信用户身份（`openid`、`is_super_admin`、`ai_enabled`、`monthly_ai_quota`、`monthly_ai_used`）。
* **`household_members`**：权威 RBAC 与审批审计表（`household_id`、`user_id`、`role`: `owner/admin/member`、`status`: `pending/approved/rejected/revoked`、`request_note`、`reviewed_by`、`reviewed_at`）。
* **`household_ai_configs`**：分家庭 BYOK 模型与加密密钥表（仅本家庭管理员可写，Fernet 密文落库 + 脱敏尾号显示，永不明文回显）。
* **`recipes`**：菜谱表（`household_id = NULL` 为只读共享开源底库；非空为家庭专属 `candidate` 候选池或 `house` 私房库；`tags`、`ingredients`、`steps`、`key_points`、`extra_meta` 全部使用 PostgreSQL `JSONB` 并建有 GIN 索引）。
* **`cooking_logs`**：实践复盘记录表（支持一键触发 DeepSeek 将心得内化并升级私房菜谱版本号）。
* **`meal_plans`**：本日 / 本周菜单排期表（支持午晚餐排期与分类均衡随机摇菜）。
* **`shopping_items`**：买菜清单表（按菜单区间自动合并同名食材数量、按生鲜分类分组、自动折叠油盐酱醋等常备调料，并保留已勾选状态与手动加购项）。
* **`agent_tasks`**：异步 Agent 任务表（`pending` → `running` → `succeeded/failed`，支持前端轮询与 `/apply` 一键确认入库）。
* **`pantry_items`**：预留冰箱/橱柜食材库存表（Phase 4 扩展用）。

## 4. 轻量级 Kitchen Harness 与标准 `SKILL.md` 机制

为确保每次发起自主 Agent 任务都能拿到**完整、可直接入库**的结构化结果，后端内置了轻量级 **Kitchen Harness**（`backend/app/agent/harness.py`）：

* **标准技能库（`backend/skills/*/SKILL.md`）**：所有厨房任务规范均以标准 YAML Frontmatter + Markdown SOP 存放（支持 `GET /api/agent/skills` 查看，改规则无需改业务代码，也兼容未来接入外部 Harness）：
  * `recipe-parse`：粘贴文本 / 开放链接菜谱结构化清洗；
  * `recipe-research`：按名厨/菜名深度思考 + 联网搜索交叉印证，直接输出可入库完整菜谱与来源引用；
  * `recipe-search`：结合本地底库与联网搜索按口味推荐 3~5 道菜；
  * `fridge-leftover`：清冰箱剩余食材零浪费反推菜单 + 仅需补买清单；
  * `weekly-menu`：多日家庭菜单统筹 + 食材复用策略 + 合并买菜预览；
  * `feedback-merge`：实践复盘无损内化与私房菜谱升版。
* **完整度校验 + 自动 Repair 循环**：每个 Skill 绑定严格 Pydantic 契约；若首次输出缺少食材/步骤/关键点，Harness 自动发起 1 次自检补全修复。
* **反爬拦截友好守卫**：抓取链接遇到公众号/小红书验证码或“环境异常”页面时自动识别并给出清晰操作指引，杜绝空菜谱入库。

## 5. 核心文档索引

* 权限、审批与多家庭原生安全设计：[docs/security_architecture.md](security_architecture.md)
* 微信云托管与腾讯云 PostgreSQL 16 部署手册：[docs/deployment.md](deployment.md)
