# DevWangcairui 分支合并 — 前端对接接口文档

> 合并分支: `DevWangcairui` → `dev_v1.0_zhuyufan` | 状态: 后端已就绪 ✅ | 日期: 2026-06-01

---

## 目录

1. [本次合并变更概览](#1-本次合并变更概览)
2. [通用说明](#2-通用说明)
3. [岗位门槛库 `/api/job-requirements`](#3-岗位门槛库-apijob-requirements)
4. [管理员认证体系](#4-管理员认证体系)
5. [验证码发送系统升级](#5-验证码发送系统升级)
6. [认证接口变更说明](#6-认证接口变更说明)
7. [涉及的数据库表](#7-涉及的数据库表)
8. [需新增的前端 API 模块](#8-需新增的前端-api-模块)
9. [需开发的页面及数据流](#9-需开发的页面及数据流)
10. [服务端配置变更](#10-服务端配置变更)

---

## 1. 本次合并变更概览

| 模块 | 变更类型 | 说明 |
|------|---------|------|
| 岗位门槛库 | 🆕 新增 | 完整的公开查询 + 管理后台 CRUD |
| 管理员体系 | 🆕 新增 | Admin 模型、独立 JWT 认证、`get_current_admin` 依赖 |
| 验证码发送 | 🔄 增强 | 内存存储 → Redis 优先 + 阿里云短信 + SMTP 邮件 |
| 配置项 | 🔄 扩展 | 新增阿里云短信、SMTP、Redis 配置 |
| 单元测试 | 🆕 补充 | `test_user.py`、`test_job_requirement.py` |
| ApiResponse | 🔄 调整 | 去掉泛型参数（解决 OpenAPI anyOf 兼容性问题） |

---

## 2. 通用说明

### 2.1 基础信息

| 项 | 值 |
|----|-----|
| Base URL | `http://localhost:8000/api` |
| 用户认证 | `Authorization: Bearer <user_access_token>` |
| 管理员认证 | `Authorization: Bearer <admin_access_token>`（**不同于用户 token**） |
| 响应格式 | `{ "code": 0, "message": "ok", "data": ... }` |

### 2.2 前端 Axios 实例（已有，无需改动）

```javascript
// src/api/client.js — 已封装
import axios from 'axios'
const client = axios.create({
  baseURL: 'http://localhost:8000/api',
  timeout: 60000,
})
// 请求拦截器自动注入 JWT
// 响应拦截器自动解包 response.data
```

### 2.3 错误码约定

| 区间 | 含义 |
|------|------|
| `0` | 成功 |
| `400xx` | 参数错误（40001=账号已注册/格式错误, 40002=参数无效, 40003=验证码错误） |
| `401xx` | 认证错误（40100=token无效, 40101=账号密码错误, 40102=账号不存在） |
| `403xx` | 权限错误（40300=账号禁用） |
| `404xx` | 资源不存在（40401=门槛数据不存在, 40400=用户不存在） |
| `500xx` | 服务端错误（50000=短信/邮件发送失败） |

---

## 3. 岗位门槛库 `/api/job-requirements`

> 公开接口无需认证；管理接口需要 **Admin Token**（不是普通用户 Token）。

### 3.1 门槛列表（公开）

```
GET /api/job-requirements?direction=&tier=
```

**请求参数（Query String）**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `direction` | string | 否 | 方向筛选：`后端` / `前端` / `算法` / `测试` |
| `tier` | string | 否 | 梯度筛选：`大厂` / `中厂` / `小厂` |

**响应**

```json
{
  "code": 0,
  "message": "ok",
  "data": [
    {
      "id": 1,
      "direction": "后端",
      "company_tier": "大厂",
      "company_name": "字节跳动",
      "position_name": "后端开发工程师",
      "education_requirement": "硕士及以上",
      "skill_requirements": "[\"Go\", \"微服务\", \"Redis\"]",
      "experience_requirement": "3年以上后端开发经验",
      "bonus_items": "[\"开源贡献\", \"高并发经验\"]",
      "semester": "2026春招"
    }
  ]
}
```

**字段说明**

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | int | 门槛数据 ID |
| `direction` | string | 技术方向：后端 / 前端 / 算法 / 测试 |
| `company_tier` | string | 公司梯度：大厂 / 中厂 / 小厂 |
| `company_name` | string\|null | 具体公司名，可为 null |
| `position_name` | string | 岗位名称 |
| `education_requirement` | string\|null | 学历要求 |
| `skill_requirements` | string\|null | 技能要求，JSON 数组字符串 |
| `experience_requirement` | string\|null | 经验要求 |
| `bonus_items` | string\|null | 加分项，JSON 数组字符串 |
| `semester` | string | 招聘批次（如 `2026春招`、`2026秋招`） |

> **注意：** `skill_requirements` 和 `bonus_items` 是 JSON 字符串数组，前端需用 `JSON.parse()` 解析后渲染标签列表。

**筛选示例**

```
GET /api/job-requirements?direction=后端&tier=大厂
→ 返回所有"后端 + 大厂"的门槛记录

GET /api/job-requirements?direction=前端
→ 返回所有前端方向的门槛记录（不限梯度）

GET /api/job-requirements
→ 返回所有活跃的门槛记录
```

---

### 3.2 门槛详情（公开）

```
GET /api/job-requirements/{id}
```

**响应** — 字段同 3.1 的单项。

**错误**

| code | message |
|------|---------|
| 40401 | 门槛数据不存在 |

---

### 3.3 管理员：创建门槛

```
POST /api/admin/job-requirements
```

> ⚠️ **管理员接口，需要 Admin Token**。普通用户 Token 会返回 401。

**请求头**

```
Authorization: Bearer <admin_access_token>
```

**请求体**

```json
{
  "direction": "后端",
  "company_tier": "大厂",
  "company_name": "字节跳动",
  "position_name": "后端开发工程师",
  "education_requirement": "硕士及以上",
  "skill_requirements": "[\"Go\", \"微服务\", \"Redis\"]",
  "experience_requirement": "3年以上后端开发经验",
  "bonus_items": "[\"开源贡献\", \"高并发经验\"]",
  "semester": "2026春招"
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `direction` | string | 是 | 后端 / 前端 / 算法 / 测试 |
| `company_tier` | string | 是 | 大厂 / 中厂 / 小厂 |
| `company_name` | string | 否 | 具体公司名 |
| `position_name` | string | 是 | 岗位名称 |
| `education_requirement` | string | 否 | 学历要求 |
| `skill_requirements` | string | 否 | 技能要求 JSON 数组字符串 |
| `experience_requirement` | string | 否 | 经验要求 |
| `bonus_items` | string | 否 | 加分项 JSON 数组字符串 |
| `semester` | string | 是 | 招聘批次 |

**响应**

```json
{
  "code": 0,
  "message": "门槛数据已创建",
  "data": { ... }
}
```

---

### 3.4 管理员：更新门槛

```
PUT /api/admin/job-requirements/{id}
```

**请求体** — 同 3.3，所有字段均为**可选**，仅更新传入的字段。

额外字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `is_active` | bool | 否 | 可通过 API 开关某条门槛的可见性 |

**响应**

```json
{
  "code": 0,
  "message": "门槛数据已更新",
  "data": { ... }
}
```

**错误**

| code | message |
|------|---------|
| 40401 | 门槛数据不存在 |

---

### 3.5 管理员：删除门槛（软删除）

```
DELETE /api/admin/job-requirements/{id}
```

> 实际效果为 `is_active = false`，数据不会物理删除。公开接口不再返回该记录。

**响应**

```json
{
  "code": 0,
  "message": "门槛数据已删除",
  "data": null
}
```

**错误**

| code | message |
|------|---------|
| 40401 | 门槛数据不存在 |

---

## 4. 管理员认证体系

### 4.1 管理员 vs 普通用户

| 特性 | 普通用户 | 管理员 |
|------|---------|--------|
| 模型 | `User` (users 表) | `Admin` (admins 表) |
| 接口前缀 | `/api/auth` → 获取 user token | **暂无公开登录接口**（需直接操作数据库创建） |
| Token 签发 | `create_access_token({"sub": str(user.id)})` | `create_access_token({"sub": str(admin.id)})` |
| 依赖注入 | `get_current_user` | `get_current_admin` |
| 权限 | 访问公开 API | 访问 `/api/admin/*` 管理接口 |

### 4.2 当前管理员创建方式

> ⚠️ **管理员登录接口尚未开发。** 当前测试时，管理员账号通过 SQL 种子脚本直接插入 `admins` 表：

```sql
INSERT INTO admins (username, password_hash, role, is_active)
VALUES ('admin', '<bcrypt_hash>', 'admin', 1);
```

管理员登录接口属于后续开发任务，届时会新增 `POST /api/admin/auth/login` 等接口。

### 4.3 管理员 Token 用于哪些接口

| 接口 | 依赖 |
|------|------|
| `POST /api/admin/job-requirements` | `get_current_admin` |
| `PUT /api/admin/job-requirements/{id}` | `get_current_admin` |
| `DELETE /api/admin/job-requirements/{id}` | `get_current_admin` |
| `POST /api/admin/questions` | `get_current_admin` |
| `PUT /api/admin/questions/{id}` | `get_current_admin` |

### 4.4 前端对接要点

```javascript
// 管理员请求示例
const adminToken = '...'  // 需从管理员登录获取
await axios.post('/api/admin/job-requirements', payload, {
  headers: { Authorization: `Bearer ${adminToken}` }
})

// 普通用户 token 调管理接口 → 401
// "detail": "管理员不存在"
```

---

## 5. 验证码发送系统升级

### 5.1 变更对比

| 项目 | 旧版（HEAD 原代码） | 新版（DevWangcairui） |
|------|-------------------|---------------------|
| 存储 | 内存字典 `_code_store` | Redis 优先 + 内存 `_fallback_store` 兜底 |
| 短信 | 无，仅控制台 print | 阿里云短信 SDK（需配置 AK） |
| 邮件 | 无 | SMTP 邮件（需配置 SMTP 服务器） |
| 开发环境 | `print("验证码: 123456")` | `logger.warning("验证码: 123456")` |
| 响应 | 包含 `code` 字段（开发用） | **不再包含 `code` 字段**（生产安全） |

### 5.2 `POST /api/auth/send-code` 响应变更

**新版响应（生产环境）：**

```json
{
  "code": 0,
  "message": "验证码已发送",
  "data": {
    "account": "13800138000",
    "sent": true
  }
}
```

> ⚠️ **兼容性注意：** 旧版响应的 `data.code` 字段已移除。前端测试时，验证码需从后端控制台日志获取。在 `.env` 未配置短信/邮件服务时，验证码会打印在日志中：`[DEV] 验证码已发送到 138xxxx，验证码为: 123456`

### 5.3 发送策略

```
is_phone(account) && sms_client 已配置  →  发送短信
is_email(account) && email_client 已配置 →  发送邮件
以上都不满足                        →  开发环境兜底：logger.warning 打印到控制台
```

---

## 6. 认证接口变更说明

### 6.1 `response_model` 类型变更

| 接口 | 旧版 | 新版 |
|------|------|------|
| `POST /api/auth/register` | `ApiResponse[TokenResponse]` | `ApiResponse` |
| `POST /api/auth/login` | `ApiResponse[TokenResponse]` | `ApiResponse` |
| `POST /api/auth/login-by-code` | `ApiResponse[TokenResponse]` | `ApiResponse` |
| `POST /api/auth/send-code` | `ApiResponse[dict]` | `ApiResponse` |
| `POST /api/auth/refresh` | `ApiResponse[TokenResponse]` | `ApiResponse` |

> **对前端的影响：** 泛型参数仅在 OpenAPI/Swagger 文档中有区别，实际 HTTP 响应 JSON 结构**完全不变**。前端无需任何改动。

### 6.2 已解决：合并冲突的最终策略

合并时冲突的策略：保留 HEAD 的泛型 `response_model`（提供更完善的 API 文档），同时采用 DevWangcairui 的新版 `auth_service.py`（Redis + SMS/Email 验证码系统）。

---

## 7. 涉及的数据库表

| 表名 | Model | 关键字段 | 写入时机 |
|------|-------|---------|---------|
| `job_requirements` | `JobRequirement` | id, direction, company_tier, company_name, position_name, education_requirement, skill_requirements, experience_requirement, bonus_items, semester, is_active | 管理员创建/更新 |
| `admins` | `Admin` | id, username, password_hash, role, is_active | 种子数据 / 管理员创建 |
| 验证码 | Redis `code:{account}` | account → code (TTL=300s) | `send_code` 调用时写入 |

**门槛数据生命周期：**

```
管理员创建 → POST /api/admin/job-requirements → is_active=true → 公开接口可见
管理员更新 → PUT /api/admin/job-requirements/{id} → 部分字段更新
管理员删除 → DELETE /api/admin/job-requirements/{id} → is_active=false（软删除）
公开查询 → GET /api/job-requirements → WHERE is_active=true
```

---

## 8. 需新增的前端 API 模块

### 8.1 `src/api/jobRequirement.js`（新建）

```javascript
import client from './client'

// ===== 公开接口 =====

// 门槛列表（支持 direction + tier 筛选）
export function getJobRequirements(params) {
  return client.get('/job-requirements', { params })
}

// 门槛详情
export function getJobRequirementDetail(id) {
  return client.get(`/job-requirements/${id}`)
}

// ===== 管理后台接口（需要 Admin Token）=====

// 创建门槛
export function createJobRequirement(data, adminToken) {
  return client.post('/admin/job-requirements', data, {
    headers: { Authorization: `Bearer ${adminToken}` }
  })
}

// 更新门槛
export function updateJobRequirement(id, data, adminToken) {
  return client.put(`/admin/job-requirements/${id}`, data, {
    headers: { Authorization: `Bearer ${adminToken}` }
  })
}

// 删除门槛（软删除）
export function deleteJobRequirement(id, adminToken) {
  return client.delete(`/admin/job-requirements/${id}`, {
    headers: { Authorization: `Bearer ${adminToken}` }
  })
}
```

---

## 9. 需开发的页面及数据流

### 9.1 页面开发优先级

| 优先级 | 页面 | 路由 | 当前状态 | 后端接口 |
|--------|------|------|---------|---------|
| 🔴 P0 | `JobRequirementsView.vue` | `/job-requirements` | 待开发 | 全部就绪 ✅ |
| 🟡 P1 | `AdminDashboardView.vue` | `/admin` | 待开发 | 部分就绪 🔸 |
| 🟡 P1 | `AdminJobRequirementsView.vue` | `/admin/job-requirements` | 待开发 | 全部就绪 ✅ |

### 9.2 JobRequirementsView 数据流（公开用户端）

```
JobRequirementsView.vue
│
├── mounted()
│   └── getJobRequirements({ direction, tier })
│       └── GET /api/job-requirements?direction=后端&tier=大厂
│       └── 渲染门槛卡片列表
│           ├── 方向标签（后端/前端/算法/测试）
│           ├── 梯度标签（大厂/中厂/小厂）
│           ├── 公司名 + 岗位名
│           ├── 学历要求
│           ├── 技能要求 —— JSON.parse(skill_requirements) 渲染技能标签
│           ├── 经验要求
│           ├── 加分项 —— JSON.parse(bonus_items) 渲染标签
│           └── 招聘批次
│
├── 筛选器变化 → 重新调用 getJobRequirements()
│   ├── 方向筛选（下拉：全部 / 后端 / 前端 / 算法 / 测试）
│   └── 梯度筛选（下拉：全部 / 大厂 / 中厂 / 小厂）
│
└── 点击卡片 → getJobRequirementDetail(id)
    └── GET /api/job-requirements/{id}
    └── 展开详情面板或跳转详情页
```

### 9.3 AdminJobRequirementsView 数据流（管理后台）

```
AdminJobRequirementsView.vue
│
├── 认证检查
│   └── 管理员登录 → 获取 adminToken → 存入 store/localStorage
│
├── mounted()
│   └── getJobRequirements() → 渲染门槛管理列表
│       └── 每行：岗位名 | 公司 | 批次 | 操作按钮
│
├── 创建门槛
│   └── 表单 → createJobRequirement(data, adminToken)
│       └── POST /api/admin/job-requirements
│       └── 刷新列表
│
├── 编辑门槛
│   └── 点击编辑 → 弹窗预填数据 → updateJobRequirement(id, data, adminToken)
│       └── PUT /api/admin/job-requirements/{id}
│       └── 刷新列表
│
└── 删除门槛
    └── 确认弹窗 → deleteJobRequirement(id, adminToken)
        └── DELETE /api/admin/job-requirements/{id}
        └── 从列表中移除该项
```

---

## 10. 服务端配置变更

### 10.1 `.env` 新增配置项

在 `.env` 文件中新增以下配置（均可选，未配置时使用开发环境兜底）：

```bash
# ── 阿里云短信（可选）────
ALIYUN_ACCESS_KEY_ID=
ALIYUN_ACCESS_KEY_SECRET=
ALIYUN_SMS_SIGN_NAME=
ALIYUN_SMS_TEMPLATE_CODE=

# ── SMTP 邮件（可选）────
SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM_ADDR=
SMTP_FROM_NAME=Offer指南针
SMTP_USE_TLS=true

# ── Redis 验证码存储（可选）────
REDIS_URL=
```

### 10.2 `requirements.txt` 新增依赖

```
alibabacloud_dysmsapi20170525>=2.0.0   # 阿里云短信 SDK
aiosmtplib>=3.0.0                       # 异步 SMTP 邮件
redis[hiredis]>=5.0.0                   # Redis 客户端
```

> 运行 `pip install -r requirements.txt` 安装新增依赖。

---

## 附录 A：项目接口实现状态一览（更新）

| 模块 | 后端 | 前端 | 备注 |
|------|------|------|------|
| 认证 `/api/auth` | ✅ | ✅ | LoginView / RegisterView |
| 用户中心 `/api/user` | ✅ | ✅ | ProfileView（含头像上传） |
| AI 面试 `/api/interview` | ✅ | ✅ | AIInterviewView / InterviewHistoryView |
| 题库练习 `/api/questions` | ✅ | 🔸 | 开发中 |
| 答题训练 `/api/mock-answer` | ✅ | 🔸 | 开发中 |
| **岗位门槛 `/api/job-requirements`** | ✅ | 🔸 | **本次新增，待开发** |
| **管理后台 `/api/admin/...`** | 🔸 | 🔸 | **本次新增，Admin 登录接口待开发** |
| 简历优化 `/api/resume` | 🔸 | 🔸 | 后端桩 + 前端 UI 骨架 |
| 诊断 `/api/diagnosis` | 🔸 | 🔸 | 后端桩 + 前端模拟数据 |
| 路径规划 `/api/learning-paths` | 🔸 | 🔸 | 后端桩 + 前端模拟数据 |
| 数据看板 `/api/dashboard` | 🔸 | 🔸 | 后端桩 + 前端 UI 骨架 |

> ✅ = 已实现 &nbsp;&nbsp; 🔸 = 待实现/占位

---

## 附录 B：种子测试数据

### 岗位门槛库种子数据

通过 `scripts/seed_job_requirements.py` 可向 `job_requirements` 表预置测试数据，包含以下方向的门槛示例：

| 方向 | 公司梯度 | 岗位 | 批次 |
|------|---------|------|------|
| 后端 | 大厂 | 后端开发工程师 | 2026春招 |
| 前端 | 大厂 | 前端开发工程师 | 2026春招 |
| 算法 | 大厂 | 算法工程师 | 2026春招 |
| 测试 | 中厂 | 测试开发工程师 | 2026春招 |
| 后端 | 中厂 | Golang 后端开发 | 2026秋招 |

### 管理员种子数据

管理员账号需手动插入 `admins` 表，密码使用 bcrypt 哈希。Python 生成方式：

```python
from app.security import hash_password
print(hash_password("admin123"))  # 将输出存入 admins.password_hash
```

---

## 附录 C：验证码获取方式（开发/测试期）

在 `.env` 中未配置短信/邮件服务时：

1. 调用 `POST /api/auth/send-code`
2. 查看后端控制台输出：`[DEV] 验证码已发送到 138xxxx，验证码为: 123456`
3. 在 API 请求中使用该 6 位验证码

单元测试中使用 `_fallback_store` 直接读取内存中的验证码（无需查看控制台）。
