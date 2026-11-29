# Family Kitchen（家庭厨房助手）

面向家庭内部使用的厨房微信小程序 + Python FastAPI + DeepSeek Agent 项目。

## 核心能力

- **中式菜谱知识库**：支持导入开源菜谱（`HowToCook` / `CookLikeHOC`），区分「底库 / 候选池 / 我家私房」三层，支持关键词、分类、标签与食材搜索。
- **DeepSeek Agent 助手**：服务端统一保管 API Key，按微信 `openid` 白名单与月度配额授权；支持粘贴文本/链接结构化入库、定制化搜菜（本地 + 可选联网搜索）、做菜复盘一键内化回私房菜谱、周菜单智能搭配。
- **本周 / 本日菜单准备**：午晚餐排期、随机摇菜（支持按荤/素/汤组合）、烹饪模式关键点与计时器。
- **自动买菜清单**：从选定菜单自动合并同名食材、按肉蛋/蔬菜/水产/干货分组，自动折叠油盐酱醋等常备调料，支持勾选同步。
- **平滑扩展**：预留冰箱库存表与多模态识图前置扩展口。

## 目录结构

```text
family-kitchen/
├── backend/    # Python 3.12 + uv + FastAPI + SQLAlchemy 2.0 + Alembic + DeepSeek Agent
├── frontend/   # uni-app (Vue 3 + TypeScript + Vite) 小程序/H5 前端
└── docs/       # 微信云托管部署、环境变量与白名单指南
```

## 快速启动（后端本地开发）

```bash
cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

访问 `http://127.0.0.1:8000/docs` 查看交互式接口文档。

## 文档索引

- [系统架构文档（数据模型 / 技术栈 / Agent 工作流）](docs/architecture.md)
- [原生安全与权限架构设计（审批流 / RBAC / 多家庭演进）](docs/security_architecture.md)
- [部署与运维指南（微信云托管 + 腾讯云 PostgreSQL 16）](docs/deployment.md)
