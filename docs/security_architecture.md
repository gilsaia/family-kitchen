# 原生安全与权限架构设计（RBAC + 多家庭就绪）

## 1. 核心安全原则（Default-Deny / Fail-Closed）

1. **不可伪造的身份来源**：
   * 生产环境部署在**微信云托管（CloudRun）**并**关闭服务公网访问**，仅允许微信小程序通过微信私有内网通道 `wx.cloud.callContainer()` 访问。
   * `x-wx-openid` 由微信网关注入，客户端无法伪造。
   * 代码层硬约束：只要 `APP_ENV != "dev"`，后端强制忽略 `x-dev-openid` 与开发默认账号，绝不因环境变量误配导致鉴权绕过。
2. **默认拒绝 + 实时生效**：
   * 任何不在 `ADMIN_OPENIDS` 中的新微信用户首次进入，自动落库为 `household_members.status = "pending"`。
   * 除 `GET /api/users/me`、`PATCH /api/users/me`（填申请称呼与备注）外，**所有业务接口与 AI 接口统一由 `require_approved_member` 守卫拦截返回 `403`**。
   * 权限校验每次实时查库，管理员点击「拒绝（`rejected`）」或「移除（`revoked`）」后立即生效，无过期 Token 窗口期。
3. **分家庭自带密钥（BYOK）加密存储 + AI 额度原子防刷**：
   * 每个家庭可由本家庭 `owner/admin` 通过 `PUT /api/household/ai-config` 自主配置与轮换自己的 DeepSeek API Key，存入独立的 `household_ai_configs` 表。
   * **静态加密（Encryption at Rest）**：服务端使用环境主密钥 `APP_SECRET_KEY`（Fernet AES-CBC + HMAC-SHA256）加密后入库，数据库不存明文；生产环境未配置 `APP_SECRET_KEY` 将直接拒绝加解密（Fail-Closed）。
   * **只写不回显**：接口永远只返回脱敏尾号（如 `sk-d****abcd`），普通成员调用配置接口直接 `403`。
   * 调用 DeepSeek Agent 必须同时满足：① 成员状态为 `approved`；② 管理员显式开启 `ai_enabled = true`；③ 本月配额未满（PostgreSQL 原子条件更新防止并发超刷）。
   * 运行时优先解密使用本家庭自己的 Key；`APP_SECRET_KEY` 与解密后的密钥严禁返回给前端或打印到异常日志。

---

## 2. 用户审批全流程

```mermaid
stateDiagram-v2
    [*] --> pending: 新微信号首次进入默认家庭
    pending --> approved: 管理员审批通过 (记录 reviewed_by / reviewed_at)
    pending --> rejected: 管理员拒绝 (禁止访问且不可自行刷申请)
    approved --> revoked: 管理员移出家庭 (立即 403 且自动关闭 AI)
    rejected --> approved: 管理员主动重新放行
    revoked --> approved: 管理员重新恢复
```

* **新用户进入**：小程序调用 `GET /api/users/me` 拿到 `membership_status = "pending"` → 自动跳到「等待审批页」，用户可填称呼（如“妈妈”）与申请备注。
* **管理员审批**：管理员在「家庭」Tab 的「待审批列表」核对昵称与备注，选择「仅通过入家」或「通过并开启 AI 白名单」，审批记录完整审计留痕（`reviewed_by`、`reviewed_at`）。

---

## 3. 多家庭未来演进设计（零架构推翻）

第一版严格限制：**仅存在默认家庭（`households.id = 1`），`ALLOW_CREATE_HOUSEHOLD = false`，不暴露新建家庭接口**。

底层表结构已按标准多租户解耦：
* **`users`**：全局微信用户身份（`openid`、`is_super_admin`、`active_household_id`、全局 AI 白名单/配额）。
* **`households`**：家庭空间实体（`id`、`name`、`owner_user_id`、`invite_code`）。
* **`household_members`**：用户与家庭的多对多 RBAC 成员关系表（`household_id`、`user_id`、`role`: `owner/admin/member`、`status`: `pending/approved/rejected/revoked`、`request_note`、`reviewed_by`、`reviewed_at`）。
* **业务表隔离**：`recipes`、`cooking_logs`、`meal_plans`、`shopping_items`、`agent_tasks`、`pantry_items` 全部强绑定 `household_id`（仅开源底库 `stage='catalog'` 允许 `household_id = NULL` 只读共享，普通家庭用户不可写/删）。

### 未来开启多家庭只需 3 步（零改表）
1. 打开开关并开放 `POST /api/households`（创建者自动写入 `household_members(role='owner', status='approved')`）。
2. 新用户通过家庭邀请码 `POST /api/households/join` 提交 `pending` 申请，由该家庭的 `owner/admin` 审批（互相看不到其他家庭的数据）。
3. 同一用户若加入多个家庭，通过 `PATCH /api/users/me/active-household` 切换当前家庭——后端强校验 `household_members(user_id, household_id, status='approved')`，并可按需在 PostgreSQL 开启原生 Row-Level Security（RLS）作为数据库层第二道防线。
