# 题库练习 + 面试答题训练 — 前端对接接口文档

> 后端分支: `dev_v1.0_zhuyufan`（已合并 `DevLimuchen`） | 状态: 后端已就绪 ✅ | 日期: 2026-06-01

---

## 目录

1. [通用说明](#1-通用说明)
2. [题库练习 `/api/questions`](#2-题库练习-apiquestions)
3. [面试答题训练 `/api/mock-answer`](#3-面试答题训练-apimock-answer)
4. [涉及的数据库表](#4-涉及的数据库表)
5. [需新增的前端 API 模块](#5-需新增的前端-api-模块)
6. [需开发的页面及数据流](#6-需开发的页面及数据流)

---

## 1. 通用说明

### 1.1 基础信息

| 项 | 值 |
|----|-----|
| Base URL | `http://localhost:8000/api` |
| 认证方式 | `Authorization: Bearer <access_token>` |
| 响应格式 | `{ "code": 0, "message": "ok", "data": ... }` |
| 分页参数 | `?page=1&size=20`（size 最大 100） |

### 1.2 前端 Axios 实例（已有，无需改动）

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

### 1.3 错误码约定

| 区间 | 含义 |
|------|------|
| `0` | 成功 |
| `400xx` | 参数错误 |
| `401xx` | 认证错误 |
| `403xx` | 权限错误 |
| `404xx` | 资源不存在 |
| `500xx` | 服务端错误 |

---

## 2. 题库练习 `/api/questions`

> 全部需要 `Bearer Token`（已登录用户）

### 2.1 题目列表

```
GET /api/questions?direction=&category=&difficulty=&page=1&size=20
```

**请求参数（Query String）**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `direction` | string | 否 | 方向筛选：`后端` / `前端` / `算法` |
| `category` | string | 否 | 分类筛选：`计算机基础` / `算法` / `系统设计` / `编程语言` |
| `difficulty` | string | 否 | 难度筛选：`easy` / `medium` / `hard` |
| `page` | int | 否 | 页码，默认 1，最小 1 |
| `size` | int | 否 | 每页条数，默认 20，最大 100 |

**响应**

```json
{
  "code": 0,
  "message": "ok",
  "data": [
    {
      "id": 1,
      "direction": "后端",
      "category": "计算机基础",
      "question_type": "choice",
      "difficulty": "medium",
      "title": "以下关于 HTTP/2 多路复用的描述，正确的是？",
      "options": "{\"A\": \"选项A内容\", \"B\": \"选项B内容\", \"C\": \"选项C内容\", \"D\": \"选项D内容\"}",
      "score": 10,
      "dimension": "网络基础"
    }
  ]
}
```

**字段说明**

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | int | 题目 ID |
| `direction` | string | 方向 |
| `category` | string | 分类 |
| `question_type` | string | `choice`（选择） / `practice`（实操） |
| `difficulty` | string | `easy` / `medium` / `hard` |
| `title` | string | 题目正文 |
| `options` | string\|null | JSON 字符串，选择题选项；实操题为 null |
| `score` | int | 分值，默认 10 |
| `dimension` | string\|null | 考察维度 |

> **注意：** `options` 字段是 JSON 字符串，前端需要用 `JSON.parse()` 解析后渲染选项列表。

---

### 2.2 题目详情（不含答案）

```
GET /api/questions/{question_id}
```

**响应** — 字段同 2.1 题目列表的单项。

**错误**

| HTTP 状态码 | detail |
|-------------|--------|
| 404 | 题目不存在 |

---

### 2.3 提交答案

```
POST /api/questions/{question_id}/answer
```

**请求体**

```json
{
  "answer": "A"
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `answer` | string | 是 | 用户提交的答案（选择题填选项字母，实操题填文本） |

**响应**

```json
{
  "is_correct": true,
  "score_earned": 10,
  "correct_answer": "A",
  "explanation": "正确答案是 A"
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `is_correct` | bool | 是否正确 |
| `score_earned` | int | 得分（正确=分值，错误=0） |
| `correct_answer` | string | 正确答案 |
| `explanation` | string\|null | 解释说明。选择题给出正确答案，实操题返回 `"实操题需要人工评分"` |

**批改规则：**
- **选择题** (`question_type=choice`)：对比 `answer` 与正确答案（忽略大小写），匹配即满分
- **实操题** (`question_type=practice`)：一律返回 `is_correct=false, score_earned=0`，待后续接入 AI 评分
- **答错自动录入错题本** — 后端在 `wrong_questions` 表中记录

**错误**

| HTTP 状态码 | detail |
|-------------|--------|
| 400 | 题目不存在 |

---

### 2.4 错题本列表

```
GET /api/questions/wrong
```

**响应**

```json
[
  {
    "id": 5,
    "question_id": 12,
    "total_attempts": 3,
    "is_mastered": false,
    "last_attempt_at": "2026-06-01 10:30:00"
  }
]
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | int | 错题记录 ID（用于 `/retry` 接口） |
| `question_id` | int | 关联的题目 ID |
| `total_attempts` | int | 累计错误次数 |
| `is_mastered` | bool | 是否已掌握（答对后自动变 true） |
| `last_attempt_at` | string\|null | 最后一次尝试时间 |

> **注意：** 只返回 `is_mastered=false` 的错题（即未掌握的）。要获取题目详情（标题、选项等），需用 `question_id` 调 2.2 接口。

---

### 2.5 重做错题

```
POST /api/questions/wrong/{wrong_id}/retry
```

**请求体** — 同 2.3

```json
{
  "answer": "A"
}
```

**响应** — 同 2.3

**关键逻辑：** 如果本次答对，该错题的 `is_mastered` 自动变为 `true`，下次不会出现在错题本列表中。

**错误**

| HTTP 状态码 | detail |
|-------------|--------|
| 400 | 错题记录不存在 |

---

### 2.6 管理员：创建题目

```
POST /api/admin/questions
```

> 管理员接口，普通用户调用会 403。

**请求体**

```json
{
  "direction": "后端",
  "category": "计算机基础",
  "question_type": "choice",
  "difficulty": "medium",
  "title": "以下关于 HTTP/2 多路复用的描述，正确的是？",
  "options": "{\"A\":\"...\",\"B\":\"...\",\"C\":\"...\",\"D\":\"...\"}",
  "answer": "A",
  "score": 10,
  "dimension": "网络基础"
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `direction` | string | 是 | 后端 / 前端 / 算法 |
| `category` | string | 是 | 分类 |
| `question_type` | string | 是 | choice / practice |
| `difficulty` | string | 是 | easy / medium / hard |
| `title` | string | 是 | 题目正文 |
| `options` | string | 否 | 选择题选项 JSON，实操题可不传 |
| `answer` | string | 是 | 正确答案 |
| `score` | int | 否 | 分值，默认 10 |
| `dimension` | string | 否 | 考察维度 |

**响应**

```json
{ "id": 99, "message": "题目创建成功" }
```

---

### 2.7 管理员：更新题目

```
PUT /api/admin/questions/{question_id}
```

**请求体** — 同 2.6，所有字段均为可选，仅更新传入的字段。

**响应**

```json
{ "id": 99, "message": "题目更新成功" }
```

**错误**

| HTTP 状态码 | detail |
|-------------|--------|
| 404 | 题目不存在 |

---

## 3. 面试答题训练 `/api/mock-answer`

> 全部需要 `Bearer Token`

### 3.1 答题框架列表

```
GET /api/mock-answer/frameworks
```

**响应**

```json
[
  {
    "id": 1,
    "name": "STAR",
    "description": "情境-任务-行动-结果结构化表达法",
    "steps": [
      "Situation：描述背景与情境",
      "Task：说明任务与目标",
      "Action：阐述具体行动",
      "Result：展示量化结果"
    ]
  }
]
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | int | 框架 ID |
| `name` | string | 框架名称（用于 3.2 的 `framework` 参数） |
| `description` | string\|null | 框架说明 |
| `steps` | string[] | 框架步骤列表（已从 JSON 解析为数组） |

---

### 3.2 AI 评估回答

```
POST /api/mock-answer/evaluate
```

**请求体**

```json
{
  "question": "请描述一个你解决过的复杂技术问题",
  "framework": "STAR",
  "answer": "我在实习期间遇到过数据库慢查询的问题，后来通过加索引解决了。"
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `question` | string | 是 | 用户自己写的面试问题 |
| `framework` | string | 是 | 框架名称，如 `"STAR"` 或 `"DPPS"`（需与 3.1 返回的 name 一致） |
| `answer` | string | 是 | 用户对这道面试题的回答 |

**响应**

```json
{
  "completeness_score": 45,
  "missing_parts": [
    "缺少 S（情境）环节",
    "缺少 T（任务）环节"
  ],
  "optimized_answer": "在我实习期间，电商平台的订单查询接口在高并发场景下响应时间从 3s 增长到 8s（Situation）。我的任务是在不增加硬件成本的前提下，将接口响应时间恢复到 1s 以内（Task）。我通过分析慢查询日志定位到缺少索引和 N+1 查询问题，优化了 SQL 并引入了 Redis 缓存预热（Action）。最终接口响应时间降至 400ms，支撑了日均 50 万次查询（Result）。",
  "suggestions": [
    "建议补充具体的项目背景和业务场景",
    "建议明确你的职责和目标",
    "建议用具体数字量化优化效果"
  ]
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `completeness_score` | int | 框架完整度评分 0-100 |
| `missing_parts` | string[] | 缺失的框架步骤列表 |
| `optimized_answer` | string | AI 按框架重新组织的完整回答 |
| `suggestions` | string[] | 针对缺失环节的改进建议 |

**实现说明：**
- 调用 DeepSeek LLM 评估，耗时约 3-10 秒
- 如果 AI 返回格式异常，后端会降级返回兜底数据（score=60）
- 前端建议在按钮上显示 loading 状态

**错误**

| HTTP 状态码 | detail |
|-------------|--------|
| 400 | 框架 `{framework}` 不存在 |

---

### 3.3 历史答题记录

```
GET /api/mock-answer/history
```

**响应**

```json
[]
```

> ⚠️ **当前返回空数组。** 答题记录尚未持久化，后续版本会补充。

---

### 3.4 表达完整度成长曲线

```
GET /api/mock-answer/growth-curve
```

**响应**

```json
{
  "metric_type": "expression_completeness",
  "data_points": []
}
```

> ⚠️ **当前返回空数据。** 需等历史记录持久化完成后才有数据。

---

## 4. 涉及的数据库表

| 表名 | Model | 关键字段 | 写入时机 |
|------|-------|---------|---------|
| `questions` | `Question` | id, direction, category, question_type, difficulty, title, options, answer, score, dimension, is_active | 管理员创建/更新 |
| `user_answers` | `UserAnswer` | id, user_id, question_id, user_answer, is_correct, score_earned, created_at | 每次提交答案 |
| `wrong_questions` | `WrongQuestion` | id, user_id, question_id, total_attempts, is_mastered, last_attempt_at | 答错时自动创建或累加尝试次数 |
| `interview_frameworks` | `InterviewFramework` | id, name, description, steps, is_active | 管理员/种子数据预置 |

**错题生命周期：**

```
答错 → INSERT or UPDATE (total_attempts++, is_mastered=false)
答对 → is_mastered=true（不再出现在错题本）
再次答错 → is_mastered=false, total_attempts++
```

---

## 5. 需新增的前端 API 模块

### 5.1 `src/api/question.js`（新建）

```javascript
import client from './client'

// 题目列表（支持筛选 + 分页）
export function getQuestions(params) {
  return client.get('/questions', { params })
}

// 题目详情
export function getQuestionDetail(id) {
  return client.get(`/questions/${id}`)
}

// 提交答案
export function submitAnswer(id, answer) {
  return client.post(`/questions/${id}/answer`, { answer })
}

// 错题本
export function getWrongQuestions() {
  return client.get('/questions/wrong')
}

// 重做错题
export function retryWrongQuestion(wrongId, answer) {
  return client.post(`/questions/wrong/${wrongId}/retry`, { answer })
}
```

### 5.2 `src/api/mockAnswer.js`（新建）

```javascript
import client from './client'

// 答题框架列表
export function getFrameworks() {
  return client.get('/mock-answer/frameworks')
}

// AI 评估回答
export function evaluateAnswer(data) {
  return client.post('/mock-answer/evaluate', data)
}

// 历史记录
export function getMockHistory() {
  return client.get('/mock-answer/history')
}

// 成长曲线
export function getGrowthCurve() {
  return client.get('/mock-answer/growth-curve')
}
```

---

## 6. 需开发的页面及数据流

### 6.1 页面开发优先级

| 优先级 | 页面 | 路由 | 当前状态 | 后端接口 |
|--------|------|------|---------|---------|
| 🔴 P0 | `QuestionsView.vue` | `/questions` | 一行占位文字 | 全部就绪 ✅ |
| 🔴 P0 | `MockAnswerView.vue` | `/mock-answer` | 一行占位文字 | 全部就绪 ✅ |
| 🟡 P1 | `WrongBookView.vue` | `/wrong-book` | 一行占位文字 | 全部就绪 ✅ |

### 6.2 QuestionsView 数据流

```
QuestionsView.vue
│
├── mounted()
│   └── getQuestions({ direction, category, difficulty, page, size })
│       └── GET /api/questions?direction=后端&page=1&size=20
│       └── 渲染题目卡片列表（显示番号、难度标签、分类、题目文字）
│
├── 筛选项变化 → 重新调用 getQuestions()，重置 page=1
├── 翻页 → getQuestions() 更新 page
│
├── 点击题目 → 弹出答题面板
│   ├── getQuestionDetail(id) → GET /api/questions/{id}
│   │   └── JSON.parse(options) 渲染选项按钮（选择题）/ 文本框（实操题）
│   │
│   └── 提交答案 → submitAnswer(id, answer)
│       └── POST /api/questions/{id}/answer
│       └── 展示结果：正确/错误、得分、正确答案、解释
│           └── 如错误 → 提示"已自动收录到错题本"
```

### 6.3 MockAnswerView 数据流

```
MockAnswerView.vue
│
├── mounted()
│   └── getFrameworks() → GET /api/mock-answer/frameworks
│       └── 渲染框架选择器（下拉或卡片）
│
├── 用户操作：
│   1. 在文本框输入面试问题（或从预设中选择）
│   2. 选择答题框架（如 STAR）
│   3. 在回答区输入自己的回答
│   4. 点击"AI 评估"按钮 → 按钮显示 loading
│      └── evaluateAnswer({ question, framework, answer })
│          └── POST /api/mock-answer/evaluate
│          └── 展示评估结果：
│              ├── 完整度环形图/进度条（completeness_score）
│              ├── 缺失环节列表（missing_parts）
│              ├── 优化建议卡片（suggestions）
│              └── AI 优化后回答（optimized_answer）— 可复制
│
├── （后续版本）历史记录 tab
│   └── getMockHistory() → GET /api/mock-answer/history
│
└── （后续版本）成长曲线 tab
    └── getGrowthCurve() → GET /api/mock-answer/growth-curve
```

### 6.4 WrongBookView 数据流

```
WrongBookView.vue
│
├── mounted()
│   └── getWrongQuestions() → GET /api/questions/wrong
│       └── 对每条错题，用 question_id 调 getQuestionDetail(id)
│       └── 渲染错题列表（题目文字 + 错误次数 + 最后尝试时间）
│
├── 点击"重新作答" → 弹出答题面板
│   ├── 展示题目详情（同 QuestionsView 答题面板）
│   └── 提交答案 → retryWrongQuestion(wrongId, answer)
│       └── POST /api/questions/wrong/{wrongId}/retry
│       └── 展示结果
│           ├── 答对 → ✅ "已掌握！从错题本移除" + 刷新列表
│           └── 答错 → ❌ 展示正确答案 + 错题本尝试次数 +1
```

---

## 附录 A：SSE 流式接口补充（AI 面试，已有）

> 不属于本次新增，但 MockAnswerView 开发时可参考同样的 loading/流式展示模式。

| 接口 | 说明 |
|------|------|
| `POST /api/interview/start` | 面试开场白（SSE 流式，`data: {"token":"..."}\n\n`） |
| `POST /api/interview/chat` | 面试对话（SSE 流式） |
| `POST /api/interview/end` | 结束面试生成报告（SSE 流式） |

前端已有封装 `src/api/interview.js` 的 `streamText()` 可复用于 SSE 读取。

---

## 附录 B：项目接口实现状态一览

| 模块 | 后端 | 前端 | 备注 |
|------|------|------|------|
| 认证 `/api/auth` | ✅ | ✅ | LoginView / RegisterView |
| 用户中心 `/api/user` | ✅ | ✅ | ProfileView（含头像上传） |
| AI 面试 `/api/interview` | ✅ | ✅ | AIInterviewView / InterviewHistoryView |
| 题库练习 `/api/questions` | ✅ | 🔸 | **本次开发目标** |
| 答题训练 `/api/mock-answer` | ✅ | 🔸 | **本次开发目标** |
| 简历优化 `/api/resume` | 🔸 | 🔸 | 后端桩 + 前端 UI 骨架 |
| 诊断 `/api/diagnosis` | 🔸 | 🔸 | 后端桩 + 前端模拟数据 |
| 岗位门槛 `/api/job-requirements` | 🔸 | — | 后端桩 |
| 路径规划 `/api/learning-paths` | 🔸 | 🔸 | 后端桩 + 前端模拟数据 |
| 数据看板 `/api/dashboard` | 🔸 | 🔸 | 后端桩 + 前端 UI 骨架 |
| 管理后台 `/api/admin` | 🔸 | — | 后端桩 |

> ✅ = 已实现 &nbsp;&nbsp; 🔸 = 待实现/占位

---

## 附录 C：现有种子测试数据

数据库种子脚本位于 `.doc/seed_test_data.sql`，其中 `questions` 表预置了多道选择题和实操题，`interview_frameworks` 表预置了 STAR 框架。后端同学启动项目前可执行该脚本填充测试数据。
