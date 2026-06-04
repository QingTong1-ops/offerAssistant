# AI 面试 API 文档

> 模块: AI 模拟面试 ｜ 负责人: A ｜ 版本: v1.0 ｜ 日期: 2026-05-17

---

## 概述

AI 面试模块提供简历解析、SSE 流式对话、面试报告生成、PDF 导出、历史记录管理共 8 个接口。

- **基础路径**: `/api/interview`
- **认证方式**: 除 `/parse-resume` 外均需 `Bearer Token`（Header: `Authorization: Bearer <access_token>`）
- **SSE 格式**: 流式接口返回 `text/event-stream`，每条数据为 `data: {"token": "..."}\n\n`，结束标志 `data: [DONE]\n\n`

---

## 1. 简历解析

```
POST /api/interview/parse-resume
认证: 否
Content-Type: multipart/form-data
```

**请求参数**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `file` | file | 是 | PDF 格式简历文件，最大 10MB |

**响应** `200`

```json
{
  "resume_text": "张三\n教育经历：清华大学 计算机科学 本科 2026届\n实习经历：...",
  "page_count": 2
}
```

**错误**

| code | 说明 |
|------|------|
| 400 | 只支持 PDF 格式的简历文件 / 文件大小不能超过 10MB |
| 422 | 无法从 PDF 中提取文本，请确认文件内容正常 |
| 500 | PDF 解析失败 |

**cURL 示例**

```bash
curl -X POST http://localhost:8000/api/interview/parse-resume \
  -F "file=@resume.pdf"
```

---

## 2. 面试开场（SSE 流式）

```
POST /api/interview/start
认证: Bearer Token
Content-Type: application/x-www-form-urlencoded
```

**请求参数**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `resume_text` | string | 否 | 简历文本内容，不传则进行通用技术面试 |

**响应** `200 — text/event-stream`

每条 SSE 消息格式：

```json
{"token": "你好，"}
{"token": "欢迎参加"}
{"token": "本次面试..."}
```

流结束时收到：

```
[DONE]
```

**完整前端接收示例**

```javascript
const eventSource = await fetch('/api/interview/start', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${token}`,
    'Content-Type': 'application/x-www-form-urlencoded',
  },
  body: new URLSearchParams({ resume_text: resumeText }),
})

const reader = eventSource.body.getReader()
const decoder = new TextDecoder()

while (true) {
  const { done, value } = await reader.read()
  if (done) break
  const text = decoder.decode(value)
  for (const line of text.split('\n')) {
    if (line.startsWith('data: ')) {
      const raw = line.slice(6)
      if (raw === '[DONE]') {
        console.log('流结束')
        break
      }
      const token = JSON.parse(raw).token
      // 逐个 token 追加到 UI
      appendToken(token)
    }
  }
}
```

---

## 3. 面试对话（SSE 流式）

```
POST /api/interview/chat
认证: Bearer Token
Content-Type: application/json
```

**请求体**

```json
{
  "resume_text": "张三\n教育经历：清华大学 计算机科学...",
  "history": [
    { "role": "assistant", "content": "你好，欢迎参加本次面试。首先请简单介绍一下你的项目经历。" },
    { "role": "user", "content": "我做过一个电商推荐系统，用了协同过滤算法..." }
  ],
  "user_message": "嗯，当时主要考虑了实时性和准确率的平衡..."
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `resume_text` | string | 是 | 简历文本 |
| `history` | array | 是 | 历史对话，`role` 取值 `"user"` 或 `"assistant"` |
| `user_message` | string | 是 | 候选人本次回复内容 |

**响应** `200 — text/event-stream`

格式同 `/start`，SSE 流式返回面试官下一条消息的 token。

---

## 4. 结束面试并生成报告（SSE 流式）

```
POST /api/interview/end
认证: Bearer Token
Content-Type: application/json
```

**请求体**

```json
{
  "resume_text": "张三\n教育经历：清华大学 计算机科学...",
  "history": [
    { "role": "assistant", "content": "你好..." },
    { "role": "user", "content": "我做过..." },
    { "role": "assistant", "content": "了解了，那你在这个项目中遇到了什么挑战？" },
    { "role": "user", "content": "主要挑战是冷启动问题..." }
  ]
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `resume_text` | string | 是 | 简历文本 |
| `history` | array | 是 | 完整面试对话记录 |

**响应** `200 — text/event-stream`

流式返回 JSON 格式的评估报告，客户端需自行拼接完整 JSON 后解析。拼接后的结构：

```json
{
  "overallScore": 78,
  "rating": "良好",
  "techDepth": 7,
  "logic": 8,
  "breadth": 6,
  "adaptability": 7,
  "granularity": 6,
  "summary": "候选人在项目实践方面有扎实的基础，对技术细节有较好的把握，但在系统架构和知识广度方面仍有提升空间。",
  "strengths": [
    "项目经验丰富，能清晰描述技术方案",
    "对分布式系统有实际应用经验"
  ],
  "weaknesses": [
    "底层原理理解不够深入",
    "前沿技术关注度不足"
  ],
  "suggestions": [
    "建议深入阅读主流中间件源码，理解其设计思想",
    "关注行业技术博客，拓宽技术视野"
  ],
  "keywords": [
    { "text": "分布式", "hit": true },
    { "text": "高并发", "hit": false },
    { "text": "微服务", "hit": true },
    { "text": "容器化", "hit": false }
  ],
  "questionCount": 8
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `overallScore` | int | 综合得分 0-100 |
| `rating` | string | 综合评级：优秀 / 良好 / 待提升 |
| `techDepth` | int | 技术深度 0-10 |
| `logic` | int | 表达逻辑 0-10 |
| `breadth` | int | 知识广度 0-10 |
| `adaptability` | int | 应变能力 0-10 |
| `granularity` | int | 细节颗粒度 0-10 |
| `summary` | string | 综合评价（~100字） |
| `strengths` | string[] | 突出优势列表 |
| `weaknesses` | string[] | 待提升点列表 |
| `suggestions` | string[] | 改进建议列表 |
| `keywords` | array | 关键词命中情况，`hit: true/false` |
| `questionCount` | int | 面试问题总数 |

**注意**: 无历史记录时返回 `{"token": "没有面试记录，无法生成报告"}` 后立即结束。

---

## 5. 导出面试报告 PDF

```
POST /api/interview/export-pdf
认证: Bearer Token
Content-Type: application/json
```

**请求体**

直接将第 4 节拼接完成的报告 JSON 作为请求体传入：

```json
{
  "overallScore": 78,
  "rating": "良好",
  "techDepth": 7,
  "logic": 8,
  "breadth": 6,
  "adaptability": 7,
  "granularity": 6,
  "summary": "候选人在项目实践方面...",
  "strengths": ["项目经验丰富..."],
  "weaknesses": ["底层原理理解不够深入..."],
  "suggestions": ["建议深入阅读..."],
  "keywords": [...],
  "questionCount": 8
}
```

**响应** `200 — application/pdf`

返回 PDF 文件流。响应头包含：

```
Content-Type: application/pdf
Content-Disposition: attachment; filename=interview_report_78.pdf
```

**前端下载示例**

```javascript
const response = await fetch('/api/interview/export-pdf', {
  method: 'POST',
  headers: {
    'Authorization': `Bearer ${token}`,
    'Content-Type': 'application/json',
  },
  body: JSON.stringify(reportData),
})

const blob = await response.blob()
const url = URL.createObjectURL(blob)
const a = document.createElement('a')
a.href = url
a.download = `interview_report_${reportData.overallScore}.pdf`
a.click()
URL.revokeObjectURL(url)
```

---

## 6. 面试历史记录列表

```
GET /api/interview/records
认证: Bearer Token
```

**响应** `200`

```json
[
  {
    "id": 12,
    "resume_file_name": "张三_后端开发.pdf",
    "resume_text": null,
    "duration_seconds": 1205,
    "overall_score": 78,
    "rating": "良好",
    "tech_depth": 7,
    "logic": 8,
    "breadth": 6,
    "adaptability": 7,
    "granularity": 6,
    "report_json": "{...}",
    "created_at": "2026-05-17T10:30:00"
  },
  {
    "id": 8,
    "resume_file_name": null,
    "resume_text": "张三\n教育经历：...",
    "duration_seconds": 980,
    "overall_score": 65,
    "rating": "待提升",
    "tech_depth": 5,
    "logic": 6,
    "breadth": 5,
    "adaptability": 5,
    "granularity": 4,
    "report_json": "{...}",
    "created_at": "2026-05-15T14:20:00"
  }
]
```

按 `created_at` 降序排列，最新记录在前。`resume_text` 字段为 null 时仅展示 `resume_file_name`。

**前端示例**

```javascript
const response = await fetch('/api/interview/records', {
  headers: { 'Authorization': `Bearer ${token}` },
})
const records = await response.json()
```

---

## 7. 面试记录详情

```
GET /api/interview/records/{record_id}
认证: Bearer Token
```

**响应** `200`

```json
{
  "id": 12,
  "user_id": 5,
  "resume_file_name": "张三_后端开发.pdf",
  "resume_text": null,
  "duration_seconds": 1205,
  "overall_score": 78,
  "rating": "良好",
  "tech_depth": 7,
  "logic": 8,
  "breadth": 6,
  "adaptability": 7,
  "granularity": 6,
  "report_json": "{\"overallScore\":78,\"rating\":\"良好\",...}",
  "created_at": "2026-05-17T10:30:00",
  "messages": [
    { "id": 101, "sequence": 1, "role": "assistant", "content": "你好，欢迎参加本次面试。首先请简单介绍一下你的项目经历。" },
    { "id": 102, "sequence": 2, "role": "user", "content": "我做过一个电商推荐系统..." },
    { "id": 103, "sequence": 3, "role": "assistant", "content": "了解了，那你在这个项目中遇到了什么技术挑战？" },
    { "id": 104, "sequence": 4, "role": "user", "content": "主要挑战是冷启动问题..." }
  ]
}
```

`messages` 按 `sequence` 升序排列，可完整回放面试对话。

**错误**

| code | 说明 |
|------|------|
| 404 | 面试记录不存在（或不属于当前用户） |

---

## 8. 删除面试记录

```
DELETE /api/interview/records/{record_id}
认证: Bearer Token
```

**响应** `200`

```json
{
  "message": "已删除"
}
```

**错误**

| code | 说明 |
|------|------|
| 404 | 面试记录不存在（或不属于当前用户） |

---

## 接口总览

| # | 方法 | 路径 | 认证 | 类型 |
|---|------|------|------|------|
| 1 | POST | `/api/interview/parse-resume` | 否 | JSON |
| 2 | POST | `/api/interview/start` | Bearer | SSE 流式 |
| 3 | POST | `/api/interview/chat` | Bearer | SSE 流式 |
| 4 | POST | `/api/interview/end` | Bearer | SSE 流式 |
| 5 | POST | `/api/interview/export-pdf` | Bearer | PDF 文件 |
| 6 | GET | `/api/interview/records` | Bearer | JSON |
| 7 | GET | `/api/interview/records/{id}` | Bearer | JSON |
| 8 | DELETE | `/api/interview/records/{id}` | Bearer | JSON |

---

## 典型前端调用流程

```
1. 上传简历         POST /api/interview/parse-resume    → 获得 resume_text
2. 开始面试         POST /api/interview/start           → SSE 流式展示面试官开场白
3. 循环对话         POST /api/interview/chat            → 每轮一问一答，SSE 流式
4. 结束面试         POST /api/interview/end             → SSE 流式输出报告 JSON
5. (可选) 导出 PDF  POST /api/interview/export-pdf       → 下载 PDF 报告
6. 查看历史         GET  /api/interview/records         → 历史列表
7. 查看详情         GET  /api/interview/records/{id}    → 含对话回放
```

## 认证说明

除 `/parse-resume` 外所有接口需在请求头携带 JWT：

```
Authorization: Bearer <access_token>
```

Token 通过 `/api/auth/login` 或 `/api/auth/register` 获取（由开发者 B 负责实现）。
