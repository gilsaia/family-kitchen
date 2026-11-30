# 部署与运维指南（微信云托管 + Serverless MySQL 8.0 / PostgreSQL 16）

## 1. 架构概览

- **小程序端**：`uni-app` 编译为微信小程序体验版，通过 `wx.cloud.callContainer()` 免域名、免备案调用后端。
- **后端容器**：`backend/Dockerfile` 直接部署至**微信云托管（CloudRun）**，服务名 `kitchen-api`，开启最小实例 `0`（闲置自动缩容省钱）。
- **数据库（双库兼容）**：
  - **推荐低成本生产方案**：**微信云托管内置 Serverless MySQL 8.0**（闲置自动休眠到 0，3 个月 400 元免费试用额度覆盖，之后家庭用量每月仅几元，且天生同环境纯内网零公网暴露）。
  - **进阶可选方案**：PostgreSQL 16（支持原生 `JSONB` / `pgvector` 扩展），本地开发或自建服务器可无缝切换。
- **AI 能力**：仅需配置单一 `DEEPSEEK_API_KEY`，复用 DeepSeek 官方对话、JSON 结构化与原生 `deepseek_web_search` / `deepseek_read_url` 联网读网页工具。

---

## 2. 微信云托管环境变量配置

在微信云托管服务配置中填写以下环境变量：

| 变量名 | 说明 | 示例 |
| :--- | :--- | :--- |
| `APP_ENV` | 运行环境 | `prod` |
| `APP_DEBUG` | 关闭调试 | `false` |
| `ALLOW_DEV_OPENID_FALLBACK` | **生产务必关闭**，强制走微信 `x-wx-openid` | `false` |
| `APP_SECRET_KEY` | 主加密密钥（Fernet 加密家庭 BYOK API Key，可用 `python -c "import secrets; print(secrets.token_urlsafe(32))"` 生成） | `随机32+位密钥` |
| `MYSQL_ADDRESS` | 云托管 MySQL 内网地址（与 `MYSQL_USERNAME`/`MYSQL_PASSWORD` 配合自动拼装连接串，免手动转义密码；也可直接填 `DATABASE_URL`） | `10.x.x.x:3306` |
| `MYSQL_USERNAME` | 云托管 MySQL 用户名 | `root` |
| `MYSQL_PASSWORD` | 云托管 MySQL 密码 | `你的密码` |
| `MYSQL_DATABASE` | 数据库名（容器启动自动 `CREATE DATABASE IF NOT EXISTS`） | `family_kitchen` |
| `DATABASE_URL` | 若使用 PostgreSQL 16 或自定义连接串时填写（支持 `postgresql+asyncpg://` 或 `mysql+aiomysql://`） | `可选` |
| `ADMIN_OPENIDS` | 管理员微信 `openid`（逗号分隔；首次手机打开体验版可在待审批页一键复制） | `oXXXX_your_openid` |
| `DEEPSEEK_API_KEY` | DeepSeek API Key（可选，也可上线后在「家庭」页加密写入） | `sk-xxxx` |
| `DEEPSEEK_CHAT_MODEL` | 主力结构化与复盘模型 | `deepseek-flash` |
| `DEEPSEEK_WEB_MODEL` | 原生联网搜索/读链接模型 | `deepseek-flash` |
| `DEEPSEEK_REASONER_MODEL` | 周菜单规划模型（默认与主力一致） | `deepseek-flash` |

> 容器启动命令会自动建库（MySQL 模式）并执行 `/app/.venv/bin/alembic upgrade head`（内置 Serverless 休眠唤醒重试）。上线后管理员在小程序「家庭」页点击 **「一键同步 668+ 道开源菜谱」**，由云端容器直接从 GitHub 拉取并写入内网库，全程无需开启数据库公网访问。使用微信云托管时由网关自动注入 `x-wx-openid`，**无需**生成小程序 `AppSecret`，也**无需**备案或配置传统服务器域名。

---

## 3. 权限与入家审批机制

1. 第一版仅存在默认家庭（`household_id = 1`），不提供新建家庭接口。
2. 管理员 `openid` 填入 `ADMIN_OPENIDS` 后首次打开小程序即自动成为管理员（`approved` + `ai_enabled=true`）。
3. 任意新家庭成员首次打开小程序后，账号状态默认为 `pending`（待审批），除填昵称与查看状态外，所有菜谱/菜单/买菜/AI 接口均被服务端 `403` 拦截。
4. 管理员在小程序「家庭」Tab 的「新成员入家审批」卡片中点「通过入家」或「通过 + 开 AI」即可放行。

---

## 4. 本地开发与导入开源菜谱

### 4.1 在 Linux 开发机启动 PostgreSQL 16
```bash
cd backend
docker compose up -d
```

### 4.2 初始化表结构并导入 HowToCook + CookLikeHOC
```bash
cd backend
uv sync
uv run alembic upgrade head
uv run python scripts/import_recipes.py \
  --howtocook-dir ../../data-sources/HowToCook \
  --cooklikehoc-dir ../../data-sources/CookLikeHOC
```

### 4.3 启动前端并编译微信小程序（需 Node.js 22 LTS + pnpm）
```bash
cd frontend
cp .env.example .env
pnpm install
pnpm dev:mp-weixin
```
使用**微信开发者工具**打开 `frontend/dist/dev/mp-weixin` 即可预览并点击「上传」发布家庭体验版（上线前在 `frontend/.env` 将 `VITE_TRANSPORT` 改为 `cloudrun` 并填入云托管 `VITE_CLOUD_ENV`）。
