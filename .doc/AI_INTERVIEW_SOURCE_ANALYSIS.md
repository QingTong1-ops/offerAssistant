# AI 面试 Agent 源码逆向分析（分阶段）

> 分析对象：`D:\code\offerAssistant\backend\offerAssistant`
> 分析原则：只依据仓库内的源码、配置、SQL/ORM、测试与文档。
>
> 标记约定：
> - **【事实】** 源码中可直接验证
> - **【推断】** 根据代码结构合理推断的设计意图，非源码明示
> - **【待确认】** 仓库内证据不足，需运行或外部信息才能确认

---

# 第一阶段：项目地图

## 1.1 项目解决的问题

**【事实】** 这是一个名为「Offer指南针 API」的 FastAPI 后端（`app/__init__.py:16`），注册了认证、用户、诊断、岗位要求、学习路径、模拟答题、题库、AI 面试、简历、反馈、社区、看板、管理后台等路由（`app/api/__init__.py:21-40`）。

**【事实】** 其中与本分析相关的核心功能是 **AI 面试**：通过 SSE 提供「开场白 → 多轮问答 → 结束报告」，并在结束时把面试记录与长期画像落库。

**【事实】** AI 面试的实现特征：
- 多阶段状态机：`INTERVIEW_PHASES`（`agent/interview/prompts.py:5`）。
- 显式 tool-calling 循环：`stream_tool_agent_loop`（`agent/core/loop.py:72`）。
- 4 个工具：题库、简历上下文、简历出题、答案评分（`agent/interview/tools.py:21`）。
- 短期记忆 + 长期画像（`agent/interview/memory.py:8`、`:189`）。
- SSE 输出契约：`data: {"token": ...}` + `data: [DONE]`（`agent/interview/agent.py:237`、`:321`）。

**【推断】** 产品目标是帮助求职者做「简历 → 模拟面试 → 评估报告 → 能力画像/学习建议」的闭环；但本阶段只依据代码描述，不评价产品效果。

**【事实】** 仓库内**没有 RAG / 向量检索**：无 embedding、向量库、retriever 相关代码（全仓 grep `embedding|FAISS|Chroma|vector|retriever|RAG` 无命中）；题库是结构化表 `questions`。

## 1.2 用户请求的入口

### HTTP 入口
| 内容 | 位置 |
|---|---|
| 应用工厂 `create_app()` | `app/__init__.py:14` |
| 全局 `app = create_app()` | `app/__init__.py:81` |
| 所有业务路由统一前缀 `/api` | `app/__init__.py:64-66` |
| 健康检查 `GET /health` | `app/__init__.py:74-76` |
| 静态文件 `/api/static` | `app/__init__.py:27-31` |

### AI 面试入口
| 方法/路径 | 函数 | 位置 |
|---|---|---|
| `POST /api/interview/parse-resume` | `parse_resume` | `app/api/interview.py:16` |
| `POST /api/interview/start` | `interview_start` | `app/api/interview.py:30` |
| `POST /api/interview/chat` | `interview_chat` | `app/api/interview.py:49` |
| `POST /api/interview/end` | `interview_end` | `app/api/interview.py:69` |
| `POST /api/interview/export-pdf` | `export_interview_pdf` | `app/api/interview.py:89` |
| `GET /api/interview/records` | `list_records` | `app/api/interview.py:110` |
| `GET /api/interview/records/{id}` | `get_record` | `app/api/interview.py:120` |
| `DELETE /api/interview/records/{id}` | `delete_record` | `app/api/interview.py:134` |

**【事实】** `/start`、`/chat`、`/end` 均返回 `StreamingResponse(..., media_type="text/event-stream")`（`app/api/interview.py:43-46`、`:57-66`、`:77-86`），并用 `Depends(get_current_user)` 做 JWT 鉴权。

### 认证入口
| 方法/路径 | 位置 |
|---|---|
| `POST /api/auth/register` | `app/api/auth.py:17` |
| `POST /api/auth/login` | `app/api/auth.py:26` |
| `POST /api/auth/login-by-code` | `app/api/auth.py:35` |
| `POST /api/auth/send-code` | `app/api/auth.py:44` |
| `POST /api/auth/refresh` | `app/api/auth.py:53` |

**【事实】** 受保护接口通过 HTTP Bearer + JWT 解析当前用户：`get_current_user`（`app/api/deps.py:16-55`）。

## 1.3 目录和模块职责

| 目录/文件 | 职责 | 关键位置 |
|---|---|---|
| `agent/` | **Agent 设计层（纯逻辑，不 import `app.*`）** | 已验证全目录无 `from app` |
| `agent/ports.py` | 端口 Protocol + `AgentDependencies` | `agent/ports.py:20-91` |
| `agent/core/loop.py` | 通用流式 tool-calling 循环 | `:46` `execute_tool_call`、`:72` `stream_tool_agent_loop` |
| `agent/interview/prompts.py` | 提示词 + 阶段状态机 | `:5` `INTERVIEW_PHASES` |
| `agent/interview/memory.py` | 短期记忆、长期画像数据类 | `:8`、`:189` |
| `agent/interview/tools.py` | 4 个工具（依赖注入） | `:21` `create_interview_tools` |
| `agent/interview/agent.py` | 面试编排 | `:56` `InterviewAgent`、`:249` `chat` |
| `app/api/` | FastAPI 路由层 | `app/api/interview.py`、`app/api/auth.py` |
| `app/services/` | 业务逻辑层 | `app/services/interview_service.py:43` |
| `app/adapters/` | 后端适配层：实现 `agent/ports.py` | `app/adapters/agent_adapters.py` |
| `app/models/` | SQLAlchemy ORM | `app/models/__init__.py:18-45` |
| `app/schemas/` | Pydantic v2 请求/响应 | `app/schemas/interview.py` |
| `app/utils/` | LLM、PDF、短信、邮件、验证码存储 | `llm.py`、`pdf.py`、`sms.py`、`email.py`、`code_store.py` |
| `app/config.py` | 全局配置 | `:13-52` |
| `app/database.py` | 异步引擎/会话/Base | `:8-28` |
| `app/security.py` | 密码哈希与 JWT | `:11-38` |
| `tests/` | pytest 测试 | `tests/test_interview_agent.py` 等 |
| `alembic/`、`init_db.py` | 数据库迁移/安全建表 | `init_db.py:1` |
| `scripts/` | 岗位数据抓取/种子脚本 | `scripts/*.py` |

**【事实】** 认证依赖实际位于 `app/api/deps.py`，仓库中不存在 `app/dependencies/` 目录（与项目说明文档中的描述不一致，以源码为准）。

## 1.4 启动方式

| 方式 | 证据 |
|---|---|
| `python main.py` | `main.py:6-12` 调用 `uvicorn.run("app:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)` |
| `uvicorn app:app --host ... --port ...` | 应用对象 `app = create_app()`（`app/__init__.py:81`） |
| 启动时自动建表 | `@app.on_event("startup")` → `Base.metadata.create_all`（`app/__init__.py:69-72`） |
| 安全建表脚本 | `init_db.py:1` 注释为「仅新增表和列，不删除已有数据」；`alembic/` 存在迁移目录 |

**【推断】** 日常开发可能依赖启动时 `create_all`；`init_db.py`/Alembic 用于已有数据库的结构演进。具体团队流程仓库内无文档说明，属【待确认】。

## 1.5 配置项

**【事实】** 加载顺序：`.env` → `.env.secret`（override）→ `.env.local`（override）（`app/config.py:8-10`）。因此同名键可能被后续文件覆盖。

| 配置 | 默认值/说明 | 位置 |
|---|---|---|
| `DATABASE_URL` | 无默认值，异步 MySQL 连接串 | `app/config.py:17` |
| `JWT_SECRET_KEY` | 默认 `change-me-to-a-random-secret` | `:20` |
| `JWT_ALGORITHM` | 默认 `HS256` | `:21` |
| `JWT_EXPIRE_MINUTES` | 默认 1440（24h） | `:22` |
| `DEEPSEEK_API_KEY` | 默认空 | `:25` |
| `DEEPSEEK_BASE_URL` | 默认 `https://api.deepseek.com/v1` | `:26` |
| `HOST` / `PORT` / `DEBUG` | `0.0.0.0` / `8000` / `false` | `:29-31` |
| 阿里云短信 4 项 | 默认空 | `:34-37` |
| SMTP 7 项 | 默认空；`SMTP_FROM_NAME=Offer指南针` | `:40-46` |
| `REDIS_URL` | 默认空（为空则不启用 Redis 验证码存储） | `:49` |
| `MAX_PDF_SIZE` | 10MB（硬编码） | `:52` |

**【事实】** `.env` 中存在 `DATABASE_URL / JWT_* / DEEPSEEK_BASE_URL / SMTP_* / HOST / PORT / DEBUG` 等键；`.env.secret` 中存在 `DEEPSEEK_API_KEY / JWT_SECRET_KEY / SMTP_PASSWORD / ALIYUN_* / REDIS_URL` 等敏感键（此处不展示值）。

**【事实】** 验证码发送当前**仅走邮件**，注释写明「阿里云短信已弃用」（`app/services/auth_service.py:164`）；未配置 `email_client` 时打印验证码到日志（`:213-215`）。

## 1.6 数据库表

**【事实】** ORM 基类 `Base`（`app/database.py:17`），所有模型在 `app/models/__init__.py` 汇总。共 **25 张表**：

| 领域 | 表名 | 模型位置 |
|---|---|---|
| 用户 | `users` | `app/models/user.py:10` |
| 用户 | `user_profiles` | `app/models/user.py:36` |
| 管理 | `admins` | `app/models/admin.py:10` |
| 诊断 | `diagnosis_records` | `app/models/diagnosis.py:10` |
| 诊断 | `diagnosis_details` | `app/models/diagnosis.py:28` |
| 岗位 | `job_requirements` | `app/models/job_requirement.py:10` |
| 学习 | `learning_paths` | `app/models/learning_path.py:10` |
| 学习 | `path_tasks` | `app/models/learning_path.py:32` |
| 学习 | `learning_resources` | `app/models/learning_path.py:47` |
| 模拟答题 | `mock_answer_records` | `app/models/mock_answer.py:9` |
| 题库 | `questions` | `app/models/question.py:10` |
| 题库 | `user_answers` | `app/models/question.py:27` |
| 题库 | `wrong_questions` | `app/models/question.py:40` |
| 面试 | `interview_records` | `app/models/interview.py:10` |
| 面试 | `interview_messages` | `app/models/interview.py:37` |
| 面试 | `interview_frameworks` | `app/models/interview.py:49` |
| 简历 | `resume_drafts` | `app/models/resume.py:10` |
| 简历 | `resume_sections` | `app/models/resume.py:28` |
| 反馈 | `feedbacks` | `app/models/feedback.py:27` |
| 社区 | `post_categories` | `app/models/community.py:11` |
| 社区 | `posts` | `app/models/community.py:24` |
| 社区 | `comments` | `app/models/community.py:49` |
| 社区 | `post_likes` | `app/models/community.py:67` |
| 看板 | `growth_metrics` | `app/models/dashboard.py:9` |
| 面试画像 | `user_interview_profiles` | `app/models/user_interview_profile.py:10` |

**面试主链涉及的表：**
- `interview_records`：一次面试的汇总与报告 JSON（`app/models/interview.py:9-33`）。
- `interview_messages`：逐条对话，`role` 为 `interviewer/candidate`（`app/models/interview.py:36-45`）。
- `user_interview_profiles`：跨面试长期画像（`app/models/user_interview_profile.py:10`）。
- `questions`：题库，面试工具按 `difficulty/category/title` 检索（`app/models/question.py:10-23`）。
- `resume_drafts` / `resume_sections` / `user_profiles`：简历上下文工具的数据源。

## 1.7 外部服务

| 服务 | 用途 | 证据 | 运行时开关 |
|---|---|---|---|
| DeepSeek（OpenAI 兼容） | 所有 LLM 调用 | `app/utils/llm.py:6-14`；模型 `deepseek-v4-flash`，`temperature=1.2` | 需要 `DEEPSEEK_API_KEY` |
| MySQL 8 + asyncmy | 全部业务数据 | `DATABASE_URL`；`app/database.py:8` | 必需 |
| Redis（可选） | 邮箱验证码存储 | `app/utils/code_store.py:17-47`；`:47` 仅当 `REDIS_URL` 非空时创建 | 可选，另有内存兜底（`auth_service.py:30` 注释） |
| SMTP（可选） | 发送验证码邮件 | `app/utils/email.py:27`；`auth_service.py:209-215` | 未启用时验证码打印到日志 |
| 阿里云短信（已弃用） | 代码仍存在 | `app/utils/sms.py:15-30`；`auth_service.py:164` 注释 | 当前发送链路未使用 |
| 文件系统静态目录 | 头像等 | `app/__init__.py:27-31`；`static/` | 必需 |
| pypdf / reportlab | PDF 解析与报告导出 | `app/utils/pdf.py:34`、`:56` | 本地库，无外部服务 |

**【事实】** 没有外部向量数据库、没有消息队列、没有任务队列（requirements 与全仓 grep 均无相关依赖）。

## 1.8 主要依赖

来源：`requirements.txt`

| 类别 | 依赖 |
|---|---|
| Web | `fastapi==0.111.0`、`uvicorn[standard]==0.29.0`、`python-multipart==0.0.9`、`httpx==0.27.0` |
| 数据库 | `sqlalchemy[asyncio]==2.0.30`、`asyncmy==0.2.9`、`alembic==1.13.1` |
| 认证 | `python-jose[cryptography]==3.3.0`、`bcrypt==4.2.1` |
| LLM | `langchain==0.2.6`、`langchain-openai==0.1.14`、`langchain-community==0.2.6` |
| 文档/导出 | `pypdf==4.2.0`、`reportlab==4.0.8` |
| 配置/校验 | `python-dotenv==1.0.1`、`pydantic==2.7.4` |
| 通知/缓存 | `alibabacloud_dysmsapi20170525>=2.0.0`、`aiosmtplib>=3.0.0`、`redis[hiredis]>=5.0.0` |

**【事实】** `langgraph` **未安装**，Agent 循环为手写实现（`agent/core/loop.py`）。

## 1.9 三条最重要的调用链

### 调用链 A：AI 面试 SSE 主链（本项目核心）

```text
POST /api/interview/start
  → get_current_user（JWT）                         app/api/deps.py:16
  → InterviewService.generate_start                 app/services/interview_service.py:62
  → build_agent_dependencies(db)（装配端口）         app/adapters/agent_adapters.py:282
  → InterviewAgent.generate_start                   agent/interview/agent.py:212
  → deps.llm_factory(streaming=True).astream(...)   app/utils/llm.py:6
  → yield data: {"token":...} / data: [DONE]

POST /api/interview/chat
  → InterviewService.chat                           app/services/interview_service.py:88
  → 命中 _active_sessions[session_id]               app/services/interview_service.py:27
      （未命中则新建 agent 并从 history 重建记忆）
  → InterviewAgent.chat                             agent/interview/agent.py:249
  → _tools_for_phase(phase)                         agent/interview/agent.py:193
  → stream_tool_agent_loop                          agent/core/loop.py:72
  → execute_tool_call → tool.ainvoke                agent/core/loop.py:46
  → 端口实现（题库/简历/LLM）                        app/adapters/agent_adapters.py
  → 仅最终答案逐 token 输出 + 一次 [DONE]

POST /api/interview/end
  → InterviewService.end_interview                  app/services/interview_service.py:125
  → InterviewAgent.end_interview                    agent/interview/agent.py:409
  → 报告 LLM 流式输出
  → record_store.save_record（独立 session 落库）    app/adapters/agent_adapters.py:227
  → profile_store.save（长期画像）                   app/adapters/agent_adapters.py:169
  → 最后发 [DONE]
```

### 调用链 B：认证与鉴权

```text
POST /api/auth/send-code
  → AuthService.send_code                           app/services/auth_service.py:166
  → set_code（Redis 或内存）                         app/utils/code_store.py
  → 邮件发送 / 开发环境打印验证码                    app/services/auth_service.py:206-215

POST /api/auth/login
  → AuthService.login                               app/services/auth_service.py:130
  → verify_password（bcrypt）                        app/security.py:16
  → create_access_token（HS256 JWT）                 app/security.py:23

受保护请求
  → HTTPBearer → decode_access_token                 app/api/deps.py:24-31
  → 查询 users 表、校验 is_active                     app/api/deps.py:43-54
```

### 调用链 C：简历解析（面试前的数据入口）

```text
POST /api/interview/parse-resume（无需登录）
  → InterviewService.parse_resume                    app/services/interview_service.py:55
  → parse_pdf（pypdf 提取文本 + 页数）                app/utils/pdf.py:34
  → 返回 {resume_text, page_count}
```

**【推断】** 解析出的 `resume_text` 由前端在 `/start`、`/chat`、`/end` 请求中回传（`app/api/interview.py:44`、`:59`、`:79`），因此简历文本不强制落库；是否落库取决于 `end_interview` 时的记录写入。

## 1.10 整体架构图

```mermaid
flowchart TB
    Client[前端 / API 调用方]

    subgraph FastAPI["FastAPI 应用（app/__init__.py）"]
        MW[日志中间件 + CORS]
        AUTH["认证依赖 get_current_user（app/api/deps.py）"]
        ROUTES["路由 /api/*（app/api/*.py）"]
    end

    subgraph Service["业务层（app/services）"]
        IS[InterviewService]
        AS[AuthService]
    end

    subgraph Design["Agent 设计层（agent/，纯逻辑）"]
        IA[InterviewAgent]
        LOOP[stream_tool_agent_loop]
        TOOLS[create_interview_tools]
        MEM["Memory / 画像数据类"]
        PROMPT["INTERVIEW_PHASES / Prompt"]
        PORT["Ports（Protocol）"]
    end

    subgraph Adapter["适配层（app/adapters）"]
        AD["build_agent_dependencies\nSQLAlchemy/LLM 实现"]
    end

    DB[(MySQL)]
    LLM["DeepSeek\nOpenAI 兼容端点"]
    Redis[(Redis 可选)]
    Mail["SMTP 邮件"]
    FS[(静态文件目录)]

    Client -->|HTTP + JWT| MW --> AUTH --> ROUTES
    ROUTES --> IS
    ROUTES --> AS
    ROUTES --> FS

    IS -->|注入 deps| IA
    IA --> MEM
    IA --> PROMPT
    IA --> LOOP
    LOOP -->|bind_tools + astream| LLM
    LOOP --> TOOLS
    TOOLS --> PORT
    IA --> PORT
    AD -.实现.-> PORT
    PORT --> AD
    AD --> DB

    AS --> DB
    AS --> Redis
    AS --> Mail

    IS -->|SSE text/event-stream| Client
```

---

## 本阶段结论与边界

**【事实】**
1. 核心链路是 `API → InterviewService → InterviewAgent → Loop/Tools → Adapters → MySQL/DeepSeek`。
2. `agent/` 是纯设计层，依赖通过 `AgentDependencies` 注入，不直接连接数据库。
3. 面试会话缓存 `_active_sessions` 是**进程内字典**（`app/services/interview_service.py:27`），不是 Redis。
4. 仓库内没有 RAG/向量检索；题库是结构化 MySQL 表。

**【待确认】**
- 团队实际使用的建表流程（`create_all` vs `init_db.py` vs Alembic）。
- 前端是否强依赖 `/start` 返回的首条 `session_id`、断线后的重试策略。
- 生产环境是否启用 Redis / SMTP / 阿里云短信。

---

# 第二阶段：Agent 主循环

## 2.1 代码定位

| 环节 | 函数/位置 |
|---|---|
| 单轮对话入口 | `InterviewAgent.chat` — `agent/interview/agent.py:249` |
| 通用循环 | `stream_tool_agent_loop` — `agent/core/loop.py:72` |
| 单次工具执行 | `execute_tool_call` — `agent/core/loop.py:46` |
| 工具工厂 | `create_interview_tools` — `agent/interview/tools.py:21` |
| 结果序列化 | `_stringify` — `agent/core/loop.py:32` |
| 输出清洗 | `_clean_output` — `agent/interview/agent.py:39` |

**【事实】** 循环是手写的，不依赖 `AgentExecutor` 或 LangGraph（`agent/core/loop.py:8`）。

## 2.2 初始消息如何构造

`InterviewAgent.chat`（`agent/interview/agent.py:249-324`）的顺序：

1. `await self._load_profile()`：加载/创建长期画像（`:258`）。
2. `self.memory.add_exchange("user", user_message)`：写入短期记忆（`:261`）。
3. **时长检查**：若 `memory.is_time_up()` 为真，走独立收尾 LLM 调用，直接结束，不进入工具循环（`:264-272`）。
4. 从**请求参数 `history`** 取最近 8 条，构造 `HumanMessage/AIMessage`（`:274-280`）。
5. `tools = self._tools_for_phase(phase)`：按当前阶段裁剪工具（`:282-284`）。
6. 构造最终消息：

```python
messages = [
    SystemMessage(content=self._build_system_prompt()),
    *chat_history,
    HumanMessage(content=user_message),
]
```

（`agent/interview/agent.py:286-291`）

**【重要事实】** 送给模型的对话历史来自 **API 请求里的 `history` 参数**（`:274-280`），不是 `memory.conversation_window`。`memory` 主要用于结构化状态与时长控制。因此：**客户端每次都要回传历史**；若客户端少传，模型上下文会缺段。

**【事实】** 主工具路径调用 `_build_system_prompt()` 时不传参考题（`:288`），即默认空串；只有在循环无产出的降级分支才会调用 `_retrieve_reference_question()` 做服务端预取（`:304-309`）。

## 2.3 System Prompt 如何加载

| 环节 | 位置 |
|---|---|
| 模板常量 `SYSTEM_PROMPT_TEMPLATE` | `agent/interview/prompts.py:52` |
| 格式化函数 `_build_system_prompt` | `agent/interview/agent.py:106-142` |
| 动态状态 `get_context()` | `agent/interview/memory.py:137-153` |
| 画像文本 `format_for_prompt()` | `agent/interview/memory.py:201-216` |

**注入的动态字段（`agent/interview/agent.py:130-142`）：**

| 占位符 | 来源 |
|---|---|
| `resume_section` | `self.resume_text[:3000]`，无简历时给通用提示（`:114-123`） |
| `phase_name` | `memory.get_context()["current_phase"]` |
| `phase_description` | `INTERVIEW_PHASES[phase]["description"]`（`memory.py:164-169`） |
| `remaining_rounds` | `max_rounds - round_count`（`memory.py:155-162`） |
| `difficulty_level` | 1–5，状态机维护 |
| `time_status` | 6/12/18 分钟分档描述（`memory.py:59-71`） |
| `user_profile` | 长期画像或「首次面试」（`memory.py:201-204`） |
| `asked_questions` / `weak_points` / `score_trend` | `session_state` 摘要 |
| `reference_question` | 主路径为空 → 使用默认文案「本题由你根据简历与阶段自行出题」 |

**【事实】** 模板中还包含阶段状态机、追问策略、输出约束，以及「工具使用（框架已注入）」段落（`prompts.py:52` 起）。该段落**不枚举工具名与签名**。

## 2.4 工具 schema 如何传给模型

| 事实 | 位置 |
|---|---|
| 4 个工具用 `@tool` 装饰的 `async def` | `agent/interview/tools.py:45-46`、`:61-62`、`:73-74`、`:131-132` |
| 工具名 = 函数名；参数 schema 由类型注解生成 | LangChain `@tool` 行为【框架事实】 |
| 绑定执行 `llm.bind_tools(list(tools))` | `agent/core/loop.py:92` |
| 无工具时直接用裸 `llm` | `agent/core/loop.py:92` |

**【事实】** 工具集已在上游按阶段裁剪：`_tools_for_phase` 读取 `INTERVIEW_PHASES[phase].get("tools", [])`，再交给 `create_interview_tools` 返回白名单列表（`agent/interview/agent.py:193-208`）。

**【框架事实】** `bind_tools` 把每个工具的 name、description（函数 docstring）、args JSON Schema 转成模型的 function-calling 定义；模型据此返回结构化 `tool_calls`，而不是文本。

## 2.5 模型如何返回 tool call、如何解析

```mermaid
sequenceDiagram
    participant A as InterviewAgent.chat
    participant L as stream_tool_agent_loop
    participant M as LLM(bind_tools)
    participant T as Tool
    A->>L: messages + tools
    L->>M: astream(messages)
    M-->>L: AIMessageChunk(content="", tool_call_chunks=[...])
    L->>L: agg = agg + chunk（按 index 拼 args）
    L->>L: agg.tool_calls → [{name,args,id}]
    L->>T: await tool.ainvoke(args)
    T-->>L: dict/str
    L->>L: scratchpad += [AIMessage(tool_calls), ToolMessage(result)]
    L->>M: astream(messages + scratchpad)
    M-->>L: 最终答案 content 分片
    L-->>A: yield 最终答案 token
```

**关键实现（`agent/core/loop.py`）：**

- 流式累积：`agg = chunk if agg is None else agg + chunk`（`:107`）。**不能用 `.merge()`**，`AIMessageChunk` 没有该方法（`:106` 注释）。
- 工具分片标记：`if chunk.tool_call_chunks: saw_tool_chunk = True`（`:108-109`）。
- 只外泄最终答案：`if chunk.content and not saw_tool_chunk: yield chunk.content`（`:111-112`）。
- 取结构化调用：`tool_calls = getattr(agg, "tool_calls", None)`（`:117`）。

**【事实】** 解析完全依赖框架把 `tool_call_chunks` 合并成 `tool_calls`，**没有对模型文本做正则解析**。这是避免「工具调用被当文本输出」的核心。

## 2.6 工具名与参数如何解析

```python
name = tool_call.get("name")
args = tool_call.get("args") or {}
```

（`agent/core/loop.py:56-57`）

- 工具映射：`tool_map = {t.name: t for t in tools}`（`:93`）。
- 未知工具：不抛异常，返回 JSON 错误串（`:59-62`）。

## 2.7 参数如何校验

| 层次 | 行为 | 位置 |
|---|---|---|
| 框架层 | `@tool` 根据类型注解生成 `args_schema`，`tool.ainvoke(args)` 时校验 | `agent/interview/tools.py:45-132`【框架事实】 |
| 业务层 | 校验失败会抛异常 → 被 `execute_tool_call` 捕获 → `{"error": ...}` 回灌 | `agent/core/loop.py:64-69` |
| 业务约束 | `difficulty` 只写在 docstring「1-5」，**函数体未做范围校验** | `tools.py:46-55`；适配层 `diff_map.get(difficulty, "medium")` 对越界值降级为 medium（`app/adapters/agent_adapters.py:70-72`） |

**【事实】** 因此 `difficulty=999` 不会报错，而是按 `medium` 查询；这属于「参数可接受但语义不严」的设计。

## 2.8 工具如何异步执行

- 4 个工具均为 `async def`（`tools.py:46/62/74/132`）。
- 执行：`result = await tool.ainvoke(args)`（`loop.py:65`）。
- 工具内部：DB 走 `await`（适配层），LLM 走 `await llm.ainvoke`（`tools.py:110`、`:172`）。
- **单轮多个 tool_calls 串行执行**：`for tc in tool_calls: await ...`（`loop.py:127-131`）。

**【推断】** 串行的原因是工具闭包共享同一个 `AsyncSession`，而 SQLAlchemy `AsyncSession` 非并发安全；代码本身未写注释说明这一点。

## 2.9 工具结果如何回灌

1. `_stringify` 统一序列化（`loop.py:32-43`）：
   - `ToolMessage` → 取其 `content`；
   - `str` → 原样；
   - 其他 → `json.dumps(..., default=str)`。
2. 追加到 scratchpad（`loop.py:124-131`）：

```python
scratchpad.append(AIMessage(content=agg.content or "", tool_calls=tool_calls))
for tc in tool_calls:
    content = await execute_tool_call(tool_map, tc)
    scratchpad.append(ToolMessage(content=content, tool_call_id=tc.get("id") or ""))
```

3. 下一轮请求消息为 `[*messages, *scratchpad]`（`loop.py:105`）。

**【事实】** 若模型在工具轮同时输出了文本前言，这段文本会保留进 `AIMessage.content` 供模型自用，但不会流给前端（`loop.py:110-112`、`:121-126`）。

## 2.10 循环如何结束、最大次数在哪里限制

| 结束条件 | 位置 | 结果 |
|---|---|---|
| 模型空流（`agg is None`） | `loop.py:114-115` | 直接返回，无输出 |
| 本轮无 `tool_calls` | `loop.py:118-119` | 正常结束，该轮内容即最终答案 |
| 达到 `max_steps` | `loop.py:97`（默认 `:77` = 6） | 跳出，解绑工具收尾 |
| 超过 `timeout_s` | `loop.py:98-100`（默认 `:78` = 90s） | 跳出，解绑工具收尾 |

**收尾逻辑（`loop.py:133-137`）：** 用**裸 `llm`**（不带工具）追加一条 `_EXHAUSTED_HINT`（`:26-29`）后 `astream`，仍只输出 `content`。

**【事实】** `InterviewAgent.chat` 调用 `stream_tool_agent_loop(llm, tools, messages)` 时未显式传参（`agent.py:297`），因此使用默认值 `max_steps=6`、`timeout_s=90`。

## 2.11 异常、超时与非法输出如何处理

| 场景 | 当前处理 | 位置 |
|---|---|---|
| 工具执行异常 | 捕获所有异常 → `{"error": "工具 X 执行失败: ..."}` 回灌，循环继续 | `loop.py:64-69` |
| 未知工具 | `{"error": "未知工具: X"}` 回灌，循环继续 | `loop.py:59-62` |
| LLM 空输出 | 循环直接返回 → 上层触发降级 | `loop.py:114-115`；`agent.py:304-312` |
| 循环整体异常 | `chat()` 捕获并记录，若已有 token 则保留，否则走降级 | `agent.py:296-303` |
| 降级链 | 服务端 `_retrieve_reference_question()` + `_fallback_chat()`（裸 LLM，不绑工具） | `agent.py:304-312`、`:353-365` |
| 超时 | 仅在**步骤之间**检查 `deadline`，单次 `astream` 内部不会被打断 | `loop.py:98` |
| 非法输出标记 | `_clean_output` 截断 DSML / 移除 `[PHASE:x]` / 去 Markdown 粗体 | `agent.py:39-53` |

**【重要事实 / 风险】** `_clean_output` 是在**流式输出完成之后**才作用于 `full_response`（`agent.py:314-315`），用于写入记忆与后续状态。**已经 yield 给前端的 token 不会回溯清洗**。因此：
- `saw_tool_chunk` 是唯一能阻止工具轮内容外泄的实时保护（`loop.py:108-112`）；
- 若模型在**无工具的最终答案**里直接吐出 DSML 文本，该文本会先被实时发给前端，之后才在 `full_response` 中被截断（截断只影响落库/记忆）。

**【事实】** `app/utils/llm.py:8-14` 未设置 `max_tokens`、`timeout`、`max_retries`，这些依赖 SDK 默认值。

## 2.12 最小版 Agent 循环（伪代码重写）

> 下面是**脱离本项目实现**的最小伪代码，用于理解和手写，不是项目代码的复制。

```text
async def run_tool_agent(llm, tools, base_messages, max_steps=6, budget_seconds=90):
    bound_llm = llm.bind_tools(tools) if tools else llm
    tools_by_name = {tool.name: tool for tool in tools}
    trace = []                      # 已发生的 助手工具调用 + 工具结果
    deadline = now() + budget_seconds

    repeat at most max_steps times:
        if now() > deadline:
            break

        accumulated = None
        saw_tool_delta = False

        for each streamed_piece from bound_llm.stream(base_messages + trace):
            accumulated = accumulated + streamed_piece
            if streamed_piece.has_tool_call_delta:
                saw_tool_delta = True
            else if streamed_piece.text and not saw_tool_delta:
                emit_to_client(streamed_piece.text)

        if accumulated is None:
            return                                  # 空流

        if accumulated.tool_calls is empty:
            return                                  # 最终答案

        trace.append(assistant_message(accumulated.text, accumulated.tool_calls))

        for call in accumulated.tool_calls:
            tool = tools_by_name.get(call.name)
            if tool is None:
                result = json_error("unknown tool")
            else:
                try:
                    raw = await tool.invoke_async(call.arguments)
                    result = stringify(raw)
                except Exception as error:
                    result = json_error(str(error))
            trace.append(tool_message(result, call.id))

    # 步数/时间耗尽：解绑工具，强制文本收尾
    for each streamed_piece from llm.stream(base_messages + trace + [human("stop using tools")]):
        if streamed_piece.text:
            emit_to_client(streamed_piece.text)
```

**与项目实现的对应关系：**

| 伪代码 | 项目实现 |
|---|---|
| `bind_tools` | `loop.py:92` |
| `accumulated + streamed_piece` | `loop.py:107` |
| `saw_tool_delta` | `loop.py:108-112` |
| `accumulated.tool_calls` | `loop.py:117` |
| `invoke_async` + 异常收敛 | `loop.py:64-69` |
| `trace`（scratchpad） | `loop.py:124-131` |
| `max_steps` / deadline | `loop.py:77-78`、`:97-100` |
| 强制收尾 | `loop.py:133-137` |

## 2.13 本阶段结论

**【事实】**
1. 主循环是「流式累积 → 检查 tool_calls → 串行执行 → ToolMessage 回灌 → 再请求」。
2. 工具调用走结构化 `tool_calls`，不做文本正则解析。
3. 正常终止是「某轮无 tool_calls」；兜底终止是 `max_steps=6` 或 90s 预算。
4. 工具异常被收敛成错误 JSON 回灌，不会中断循环。
5. 循环层面没有重试、没有单次 LLM 调用超时、没有 token 上限。

**【推断】**
- 只流式 `content` 的设计，依赖「模型调用工具的轮次 `content` 为空」这一模型行为；项目用 `saw_tool_chunk` 做了防御。
- 串行执行工具是为了避免共享 `AsyncSession` 的并发问题。

**【待确认】**
- DeepSeek 在长工具参数流式分片时是否始终按 `index` 稳定分片（当前依赖框架合并）。
- `timeout_s=90` 是否与网关/反代的读超时对齐。

---

# 第三阶段：状态机与记忆

## 3.1 阶段定义与阶段表

**【事实】** 阶段配置在 `INTERVIEW_PHASES`（`agent/interview/prompts.py:5-48`）。

| 阶段 | 输入（考察内容） | 状态（max_rounds / 难度） | 可用工具 | 输出 | 下一阶段 |
|---|---|---|---|---|---|
| `opening` | 自我介绍 + 暖场，了解背景 | 2 / 全局 1–5 | **无**（无 `tools` 键） | 引导语 + 自我介绍要求 | `technical_basic` |
| `technical_basic` | 从简历技能栈出发的基础技术 | 3 / 全局难度 | `query_question_bank`、`generate_question_from_resume` | 1–2 句点评 + 下一题 | `technical_deep` |
| `technical_deep` | 深入追问 + 场景题 | 4 / 全局难度 | `query_question_bank`、`generate_question_from_resume`、`get_resume_context` | 点评 + 追问/换题 | `project_experience` |
| `project_experience` | 基于简历项目深挖 | 3 / 全局难度 | `get_resume_context`、`generate_question_from_resume`、`score_answer` | 点评 + 项目追问 | `behavioral` |
| `behavioral` | STAR 行为面试、软技能 | 2 / 全局难度 | **无**（无 `tools` 键） | 点评 + 行为题 | `closing` |
| `closing` | 总结 + 反馈 + 改进建议 | 1 / 全局难度 | `score_answer` | 总结性输出 | `None` |

**【事实】** 工具白名单读取逻辑：`INTERVIEW_PHASES.get(phase, {}).get("tools", [])`（`agent/interview/agent.py:200`），因此 `opening` / `behavioral` 为空列表（`_tools_for_phase` 的单测覆盖了这一点：`tests/test_interview_agent.py`）。

## 3.2 阶段转移条件

**【事实】** 代码中唯一的阶段推进入口是：

```text
chat() 结束、发出 [DONE]
  → _extract_and_update_state(user_message, full_response)      agent/interview/agent.py:323-324
  → LLM 提取 JSON（temperature=0.2）                             :367-385
  → memory.update_state(extracted)                              agent/interview/memory.py:98
  → 若 extracted["phase_ready_to_advance"] 为真 → advance_phase() memory.py:120-121
  → current_phase = INTERVIEW_PHASES[current]["next"]           memory.py:123-135
```

| 转移触发 | 是否由代码强制 | 位置 |
|---|---|---|
| 状态提取结果 `phase_ready_to_advance=true` | **是**（唯一代码入口） | `memory.py:119-121` |
| `remaining_rounds` 归零 | **否**，只注入 prompt 作为提示 | `memory.py:155-162`；`prompts.py:60` |
| `max_rounds` 用尽「强制切换」 | **否**，仅 prompt 文字要求 | `prompts.py:98` |
| 连续高分/低分 | **否**，prompt 策略文字 | `prompts.py:96-97` |
| 时长 >= 18 分钟 | **不切阶段**，直接生成本轮收尾并 return | `agent/interview/agent.py:264-272` |
| `next=None`（closing） | 保持当前阶段 | `memory.py:129-135` |

**【事实 / 重要不一致】** System Prompt 写有「达到阶段 max_rounds 上限 → 强制切换阶段」（`prompts.py:98`），但代码**没有**轮次强制切换逻辑。实际是否换阶段完全取决于状态提取模型返回的 `phase_ready_to_advance`。

## 3.3 状态数据结构

**【事实】** `InterviewSessionMemory.session_state`（`agent/interview/memory.py:24-34`）：

| 字段 | 含义 | 写入点 | 读取/使用点 |
|---|---|---|---|
| `asked_questions` | 已问题目 `[{id, topic, text}]` | `add_question` `memory.py:73-84` | 注入 prompt `asked_questions`、选主题 `_pick_topic` |
| `answer_scores` | 最近评分（保留 10 个） | `add_score` `:86-91` | 注入 `score_trend` |
| `weak_points` | 薄弱点（去重） | `add_weak_point` `:93-96` | 注入 prompt、`_pick_topic` |
| `current_phase` | 当前阶段 | `advance_phase` `:123-135` | 工具裁剪、prompt |
| `difficulty_level` | 1–5 | `update_state` `:104-107` | 注入 prompt、题库难度映射 |
| `follow_up_count` | 当前题追问次数 | `update_state` `:113-117` | 注入 prompt |
| `round_count` | 当前阶段轮次 | `add_question` `:80`；推进时清零 `:133` | 计算 `remaining_rounds` |
| `phase_rounds` | 各阶段累计轮次 | `add_question` `:81-84` | **仅写入，未读取** |
| `self_intro_done` | 是否完成自我介绍 | **无任何写入** | **未使用** |

## 3.4 短期记忆

**【事实】** 短期记忆有两部分：

1. `conversation_window`（`memory.py:17-18`）：
   - `add_exchange` 追加，超过 `max_window_size * 2 = 16` 条时裁剪（`:36-41`）。
   - **但它没有被用于构造发给模型的消息**。`chat()` 使用的是 API 请求里的 `history`（`agent/interview/agent.py:274-280`）。
   - `to_dict/from_dict`（`:171-184`）**没有任何调用方**（全仓 grep 仅定义处）。

2. `session_state` 结构化摘要：每轮由状态提取更新，注入下一轮 System Prompt（`_build_system_prompt` `agent.py:130-142`）。

**【事实 / 重要细节】** `chat()` 只取 `history[-8:]`（`agent.py:276`），即 **最近 8 条消息（约 4 轮问答）**，而不是注释常说的「8 轮」。而 `_rebuild_memory_from_history` 取的是 `history[-16:]`（`app/services/interview_service.py:209`，注释写「最多 8 轮」）。两处窗口口径不一致。

**【推断】** 原设计意图可能是「滑动窗口内存」，但最终 LLM 上下文由客户端 `history` 决定；`conversation_window` 目前更像遗留/预留结构。

## 3.5 长期用户画像

**【事实】** 数据类 `UserInterviewProfileData`（`memory.py:189-250`）：

| 字段 | 说明 |
|---|---|
| `user_id` | 用户 |
| `total_interviews` | 累计面试次数 |
| `avg_score` | 增量平均分（`:228-233`） |
| `strong_topics` / `weak_topics` | 强/弱项，去重，保留最近 8 个（`:235-247`） |
| `history_summary` | 覆盖式最新概括，截断 500 字（`:249-250`） |
| `last_interview_at` | 最近一次时间 |

**【事实】** 持久化表 `user_interview_profiles`（`app/models/user_interview_profile.py:10-28`），`user_id` 唯一；`strong_topics/weak_topics` 以 JSON 字符串存 Text（适配层 `_safe_json_list` `app/adapters/agent_adapters.py:295-303`）。

**【事实】** 更新时机：`end_interview` 中，报告生成后先 `_save_record`，再 `_update_profile_from_report`（`agent.py:437-442`）。画像更新依赖报告 JSON 中的 `overallScore / weaknesses / strengths / summary`（`agent.py:472-482`）。

## 3.6 数据持久化位置

| 数据 | 存储位置 | 生命周期 | 证据 |
|---|---|---|---|
| 会话中的 `InterviewAgent` | 进程内 dict `_active_sessions` | 进程重启即丢；超过 500 个淘汰一半 | `app/services/interview_service.py:27-39` |
| 短期状态 `session_state` | 内存（agent 实例） | 随进程/会话 | `memory.py:24` |
| 对话窗口 `conversation_window` | 内存（agent 实例） | 随进程/会话，且未用于 LLM 上下文 | `memory.py:18` |
| 长期画像 | MySQL `user_interview_profiles` | 持久 | `models/user_interview_profile.py:10` |
| 面试记录 | MySQL `interview_records` / `interview_messages` | 持久 | `models/interview.py:10/37` |
| 面试记录写入 | 独立 `AsyncSessionLocal` | 请求结束后仍可写 | `app/adapters/agent_adapters.py:245-278` |

## 3.7 状态恢复方式

**【事实】** 两种情况：

1. **session_id 命中**：直接复用缓存 agent，只把依赖重绑到当前请求的 DB session（`agent.deps = build_agent_dependencies(self.db)`，`app/services/interview_service.py:101-105`、`:140-144`）。
2. **session_id 未命中 / 服务重启**：新建 agent，调用 `_rebuild_memory_from_history`（`service.py:199-227`）：
   - 用 `history[-16:]` 重新灌入 `conversation_window`（但该窗口不参与 LLM 上下文）；
   - 按用户发言轮数粗略推断阶段：`>=12 closing`、`>=9 behavioral`、`>=6 project_experience`、`>=4 technical_deep`、`>=2 technical_basic`（`:213-225`）；
   - 难度 `min(5, 2 + total_rounds // 3)`（`:227`）。

**【事实 / 风险】** 重建时**没有恢复 `start_time`**，因此 20 分钟计时从 0 重新开始；也没有恢复 `asked_questions` / `weak_points` / `answer_scores`，重复提问与状态判断会退化。

## 3.8 并发会话隔离

**【事实】**
- 隔离键是 `session_id = str(uuid.uuid4())[:8]`（`service.py:66`），作为 `_active_sessions` 的 key。
- `/chat`、`/end` 只要请求里带这个 `session_id` 就会复用对应 agent，**没有校验该 session 是否属于当前登录用户**（`service.py:99-105`、`:139-144`）。
- 同一 session 的并发请求会操作**同一个 agent 实例与同一份 memory**；后到的请求会执行 `agent.deps = build_agent_dependencies(self.db)`，可能把依赖切到自己的 DB session。

**【风险】**
- 8 位十六进制约 2³² 空间，存在碰撞与猜测风险；
- 跨用户串会话：拿到/猜中 session_id 即可继续他人的面试；
- 同一 session 并发时，memory 更新、去重集合、deps 绑定可能交错。

## 3.9 重复提问与状态错乱风险

| 风险 | 触发条件 | 当前处理 | 证据 |
|---|---|---|---|
| 题库重复出题 | 模型调用 `query_question_bank` | 服务端 `used_ids` 去重，命中后加入 | `agent/interview/tools.py:56-59` |
| 简历生成题重复 | 模型调用 `generate_question_from_resume` | **只依赖模型传入 `previous_questions`**，服务端无强制去重 | `tools.py:95-96` |
| 用户发言轮数不增 | 状态提取未返回 `question_topic` | `add_question` 不执行 → `round_count` 不增 → `remaining_rounds` 不减 | `agent.py:393-396`；`memory.py:73-84` |
| 阶段提前/滞后切换 | 状态提取误判 `phase_ready_to_advance` | 无 `max_rounds`/时长兜底校验 | `memory.py:119-121` |
| 追问超限 | 状态提取持续返回 `follow_up_needed=true` | `follow_up_count` 只累加，代码无上限阻断 | `memory.py:113-117` |
| 状态提取失败 | LLM 输出非 JSON / 超时 | 捕获并 warning，状态不更新 | `agent.py:387-405` |
| 客户端断开导致状态未更新 | `[DONE]` 后客户端立即断开，生成器被取消 | `_extract_and_update_state` 在 `[DONE]` **之后**执行，可能不运行 | `agent.py:321-324` |
| 服务重启后状态错乱 | session_id 丢失 | 仅按轮数启发式重建，计时/薄弱点/评分丢失 | `service.py:199-227` |
| `phase_rounds` / `self_intro_done` 失真 | — | 写入后从不读取 / 从不写入 | `memory.py:32-33`、`:81-84` |

## 3.10 本阶段结论

**【事实】**
1. 阶段切换只有一个代码入口：状态提取 JSON 的 `phase_ready_to_advance`。
2. `max_rounds` 只是 prompt 提示，不构成强制约束。
3. 真正参与 LLM 上下文的是客户端回传的 `history[-8:]`，不是内存里的 `conversation_window`。
4. 长期画像与面试记录落 MySQL；会话状态只在进程内。
5. 会话隔离只靠 8 位 `session_id`，未绑定用户身份。

**【推断】**
- 设计意图是「服务端控阶段 + 模型自主提问」，但轮次/追问的硬约束没有落地到代码层。
- `conversation_window`、`to_dict/from_dict` 是为未来持久化预留的结构，目前未接线。

**【待确认】**
- 前端是否总是完整回传 `history`；是否会在断线后带同一个 `session_id` 重试。
- 生产环境是否只跑单实例（若多实例，`_active_sessions` 必然失效）。

---

# 第四阶段：SSE 与异步

## 4.1 一次完整 SSE 请求追踪（以 `/chat` 为例）

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI /api/interview/chat
    participant S as InterviewService.chat
    participant A as InterviewAgent.chat
    participant L as stream_tool_agent_loop
    participant M as DeepSeek

    C->>API: POST + JWT + body
    API->>API: get_current_user + get_db
    API->>S: service.chat(...)
    S->>S: 命中 _active_sessions 或重建 agent
    S->>A: agent.chat(history, message)
    A->>A: _load_profile / 构造 messages / 裁剪 tools
    A->>L: stream_tool_agent_loop(...)
    L->>M: astream(messages)
    M-->>L: 最终答案 content 分片
    L-->>A: yield token
    A-->>S: yield data: {"token": ...}
    S-->>API: 透传
    API-->>C: HTTP 200 + text/event-stream
    A-->>S: data: [DONE]
    Note over A: [DONE] 之后执行状态提取
```

**建立过程：**

1. 路由声明 `StreamingResponse(..., media_type="text/event-stream")`（`app/api/interview.py:43-46`、`:57-66`、`:77-86`）。
2. 鉴权依赖 `get_current_user`（`app/api/deps.py:16-55`）与 DB 依赖 `get_db`（`app/database.py:22-28`）。
3. 返回异步生成器后，Starlette 先发送 HTTP 200 与响应头，再迭代生成器写 body。
4. 生成器内部逐条 `yield "data: ...\n\n"`（`agent/interview/agent.py:237`、`:300`、`:321` 等）。

## 4.2 事件如何产生、事件类型有哪些

**【事实】** 本项目没有使用 SSE 的 `event:`、`id:`、`retry:` 字段，也没有心跳/注释行。所有事件都是裸 `data:` 行：

| 事件类型 | 载荷 | 产生位置 |
|---|---|---|
| 普通 token | `data: {"token":"..."}\n\n` | `agent/interview/agent.py:237`（开场）、`:300`（循环最终答案）、`:435`（报告）、`:269`/`:311`（降级逐字） |
| 开场首条 | `data: {"token":"","session_id":"xxxxxxxx"}\n\n` | `app/services/interview_service.py:76-77` |
| 结束哨兵 | `data: [DONE]\n\n` | `agent.py:245`、`:271`、`:321`、`:415`、`:444`；`service.py:136` |
| 业务提示 | 以 token 文本形式出现，如「没有面试记录，无法生成报告」 | `agent.py:414`；`service.py:135` |

**【事实】** **没有独立的 error 事件类型**。所有错误要么被转换成普通 token 文本，要么直接中断连接（见 4.4）。

**【事实】** 每个 token 都单独 `json.dumps` 一次（`agent.py:237` 等），没有批量合并。

## 4.3 工具调用时发送什么

**【事实】** **不发送任何内容**。循环只 yield `chunk.content`，而模型决定调用工具的轮次 `content` 为空（`agent/core/loop.py:108-112`）；`tool_call_chunks` 不会转发给前端。

**【事实 / 细节】** `saw_tool_chunk` 保护位只能阻止「在第一个 tool chunk **之后**到达的 content」。如果模型先输出一段文本前言、随后才输出 tool chunk，那么这段前言在 tool chunk 到达前已经被 `yield` 出去了（`loop.py:111-112`）；聚合后的 warning（`:121-122`）只能记录，无法撤回。

**【后果】**
- 工具执行期间（可能包含一次额外的 LLM `ainvoke`，如出题/评分）前端长时间收不到任何字节；
- 没有心跳，代理/网关可能按空闲超时断开。

## 4.4 模型异常时发送什么

| 异常位置 | 当前行为 | 客户端看到 | 证据 |
|---|---|---|---|
| 工具执行异常 | 不冒泡，转成 `{"error": ...}` 回灌模型 | 无感知，继续正常输出 | `loop.py:64-69` |
| 未知工具 | 同上 | 无感知 | `loop.py:59-62` |
| `chat()` 中循环异常 | `logger.error`，若已有 token 则保留；若没有则走降级 | 可能看到降级文本 | `agent.py:296-303` |
| 降级 `_fallback_chat` 再抛异常 | **未被捕获**，异常冒出生成器 | 流被截断，**没有 `[DONE]`** | `agent.py:304-312`、`:353-365` |
| `generate_start` 的 LLM 异常 | **没有 try/except** | 流被截断，无 `[DONE]` | `agent.py:232-237` |
| `end_interview` 的 LLM 异常 | **没有 try/except** | 流被截断，无 `[DONE]`，记录/画像可能未写 | `agent.py:428-435` |
| 记录/画像写入异常 | 内部 `try/except` 吞掉并记日志 | 前端仍能收到 `[DONE]` | `agent.py:459-460`、`:485-486` |

**【事实】** 由于 `StreamingResponse` 在开始迭代前就已发送 200 响应头，中途异常不会变成 HTTP 5xx；客户端只能通过「流提前结束且没有 `[DONE]`」来推断失败。

## 4.5 客户端断开后发生什么

**【事实】** 代码中没有 `request.is_disconnected()`，也没有显式捕获 `asyncio.CancelledError`/`GeneratorExit`。

**【推断，基于 Python/Starlette 语义】**
- 客户端断开后，Starlette 停止迭代，异步生成器被关闭/取消；
- `chat()` 中位于 `yield "data: [DONE]"` **之后**的 `_extract_and_update_state`（`agent.py:321-324`）可能不会执行 → 本轮状态、评分、薄弱点不更新；
- `end_interview` 中若在报告流式期间断开，后面的 `_save_record` / `_update_profile_from_report`（`agent.py:437-442`）不会执行 → 本次面试不落库；
- `_active_sessions` 中的 agent 不会被清理（只在 `/end` 正常完成或超过 500 个触发 GC 时清理，`service.py:156-158`、`:33-39`）；
- 没有断点续传/重放机制。

## 4.6 是否存在同步阻塞

| 位置 | 是否阻塞事件循环 | 证据 |
|---|---|---|
| Agent 主循环 / 工具调用 | 否，均为 `async` + `await` | `loop.py:65`、`:105` |
| SSE 逐 token `json.dumps` | 同步但开销很小 | `agent.py:237` |
| **`parse_resume` 中 `parse_pdf`** | **是**：同步 pypdf 解析放在 `async def` 内，未使用线程池 | `service.py:55-57`；`app/utils/pdf.py:34` |
| **`export_pdf` 中 `generate_interview_pdf`** | **是**：同步 reportlab 生成 | `service.py:163-164`；`pdf.py:56` |
| 认证中的 bcrypt（非 SSE 路径） | 是：同步 CPU 计算 | `app/security.py:11-21` |
| 请求日志中间件 `print` | 同步，开销小 | `app/__init__.py:35-62` |

**【事实】** 代码中没有 `anyio.to_thread.run_sync` / `run_in_executor` 的使用。

## 4.7 超时、取消与并发限制

| 项目 | 现状 | 证据 |
|---|---|---|
| HTTP 层超时 | 未设置 | 端点仅返回 `StreamingResponse`（`interview.py:43-46` 等） |
| 单次 LLM 调用超时 | 未设置 `timeout`，依赖 SDK 默认 | `app/utils/llm.py:8-14` |
| 循环总预算 | `timeout_s=90`，但**只在步骤之间检查**，无法打断正在进行的 `astream` | `loop.py:78`、`:98-100` |
| 重试 | 未实现 | `llm.py` 未配置 `max_retries`；循环内无重试 |
| 取消处理 | 未实现 | 无 `CancelledError` 处理 |
| 并发信号量/限流 | 未实现 | 无 `asyncio.Semaphore`、无限流中间件 |
| 会话数量上限 | `_MAX_SESSIONS=500`，超限淘汰最早一半 | `service.py:30-39` |
| SSE 响应头 | 只设 `media_type`；**无** `Cache-Control: no-cache`、`X-Accel-Buffering: no`、心跳 | `interview.py:43-46` 等 |
| DB 连接池 | 使用 SQLAlchemy 默认池配置，未显式设置大小 | `database.py:8-14` |

**【事实】** `_MAX_SESSIONS` 是**内存 GC 阈值**，不是并发限制；它不限制同时进行的请求数。

## 4.8 多用户同时访问时的风险

**【事实】**
1. 每个 SSE 流占用一个事件循环任务；没有全局并发上限。
2. 会话缓存 `_active_sessions` 是进程级共享字典，key 仅 8 位 `session_id`，未绑定用户（见第三阶段）。
3. `get_db` 为每个请求创建一个 `AsyncSession`，依赖在响应完成后才关闭（`database.py:22-28`）；对 `StreamingResponse` 而言，session 生命周期覆盖整个流。

**【推断】**
- 若某个 SSE 请求在流式开始前查询过数据库（如 `_load_profile` 首次加载画像，`agent.py:89-96`），`AsyncSession` 会检出连接并在流期间持有，直到请求结束。并发流较多时可能耗尽连接池。
- 没有心跳时，工具调用或模型思考造成的长时间静默可能触发反向代理空闲超时。
- 没有每用户配额，token 消耗与并发完全依赖上游限制。

## 4.9 本阶段结论

**【事实】**
1. SSE 只有 `data:` 行：token、开场 `session_id`、`[DONE]`；没有 error/heartbeat。
2. 工具调用过程不产生任何 SSE 事件。
3. `generate_start`、`end_interview` 与 `_fallback_chat` 没有异常兜底，异常会截断流且无 `[DONE]`。
4. 没有取消处理、没有心跳、没有并发限流、没有单次 LLM 超时。
5. `parse_resume` / `export_pdf` 在 async 函数中执行同步 CPU 操作，会阻塞事件循环。

**【推断】**
- 客户端断连会跳过 `[DONE]` 之后的状态提取 / 落库逻辑。
- 长 SSE 流可能长期占用 DB 连接。

**【待确认】**
- 部署时反代的读超时、缓冲策略（是否需要 `X-Accel-Buffering: no`）。
- 前端如何判定“流异常结束”（是否只依赖 `[DONE]`）。

---

# 第五阶段：RAG 与工具链

> 说明：本阶段分析的是**当前已落地的 RAG 实现**（不再是早期“无 RAG”状态）。
> 配套设计/配置文档见 `.doc/RAG_KNOWLEDGE_BASE_DESIGN.md`。

## 5.1 结论速览

| 能力 | 状态 | 证据 |
|---|---|---|
| 文档切分 | 已实现（字符级） | `scripts/ingest_knowledge.py:56` |
| 云端 embedding | 已实现并实测（1024 维） | `app/adapters/embedding_adapters.py:29` |
| 向量索引/查询 | 已实现（Chroma cosine） | `app/adapters/knowledge_adapters.py:46`、`:77` |
| Top-K | 工具默认 5；**`RAG_TOP_K` 配置未被使用** | `agent/interview/tools.py:81`；`app/config.py:58` |
| 元数据过滤 | 已实现 `topic` / `difficulty` | `knowledge_adapters.py:123-133` |
| 检索不到 | 返回 `found=false`，由模型说明资料不足 | `tools.py:103` |
| 工具注册 | 工厂 + registry + 阶段白名单 | `tools.py:217-228`；`prompts.py` |
| 参数校验 | 仅有框架级类型校验，无业务范围约束 | `tools.py:77-82` |
| 工具日志 | 仅记录异常，无成功/耗时/参数日志 | `loop.py:61`、`:68` |
| 回放测试 | 有脚本化模拟；**无生产轨迹录制/回放** | `tests/test_interview_agent.py:32` |
| 混合检索 / rerank | 未实现 | — |

## 5.2 文档如何切分

**入口：** `scripts/ingest_knowledge.py`

| 步骤 | 函数 | 位置 |
|---|---|---|
| 解析 front matter | `parse_front_matter` | `:33-45` |
| 提取首个标题 | `first_heading` | `:48-53` |
| 切分正文 | `chunk_text` | `:56-80` |
| 扫描目录 + 生成片段 | `load_documents` | `:83-117` |
| 执行摄入 | `run` | `:120-157` |

**切分规则（`chunk_text` `:56-80`）：**
- 目标长度 `settings.RAG_CHUNK_SIZE`（默认 500 **字符**），重叠 `RAG_CHUNK_OVERLAP`（默认 80）；
- 断句优先级：`\n\n` → `\n` → `。` → `；` → `！` → `？` → `，` → 空格；
- 只有当分隔符位置超过窗口 60% 时才采用，避免过短片段；
- 步进为 `end - overlap`，保证相邻片段有重叠。

**元数据生成（`load_documents` `:95-116`）：**
- `topic`：front matter，否则目录名；
- `title`：front matter，否则首个标题，否则文件名；
- `difficulty` / `question_type`：front matter，默认 `medium` / `concept`；
- `source`：相对路径；`doc_id`/`chunk_id`：`相对路径::序号`。

**已知限制：**
- 字符切分不是 token 切分；中文够用，但 8192-token 的模型上限只能间接估算；
- 未保留父标题路径，长文档切碎后可能丢失上下文；
- front matter 解析是手写的简单 `key: value`，不支持引号/多行/数组；
- 没有跨文档去重。

## 5.3 向量如何生成

**实现：** `SiliconFlowEmbedder`（`app/adapters/embedding_adapters.py:29-115`）

| 环节 | 位置 | 行为 |
|---|---|---|
| 分批 | `:59-67` | 按 `EMBEDDING_BATCH_SIZE`（默认 32）切批 |
| 单批请求 | `:75-115` | `POST {base_url}/embeddings` |
| 请求体 | `:78-82` | `{"model": "BAAI/bge-m3", "input": [...]}` |
| 重试 | `:26`、`:84-112` | 429/5xx 指数退避（默认 2 次） |
| 顺序还原 | `:95-101` | 按响应 `index` 排序，校验数量 |
| 维度 | 实测 | **1024** |

**摄入时：** `ChromaKnowledgeBase.upsert`（`knowledge_adapters.py:137-160`）对每个 `item["content"]` 调 `embedder.embed`（`:150-152`），再把 `ids/documents/metadatas/embeddings` 写入 Chroma（`:153-159`）。

**检索时：** `search` 对 query 调 `embedder.embed([query])`（`:89`）。

**异步安全：** embedding 与 Chroma 都是同步调用，全部包在 `asyncio.to_thread` 中（`knowledge_adapters.py:85/89/94/150/153`），不会阻塞事件循环。

## 5.4 索引和查询在哪里

**索引（`knowledge_adapters.py`）：**

| 动作 | 位置 |
|---|---|
| 惰性初始化 Chroma 客户端 | `_ensure_collection` `:46-68` |
| 持久化目录 | `settings.RAG_VECTOR_DIR`（默认 `./data/chroma`） |
| 集合名 | `settings.RAG_COLLECTION`（默认 `interview_knowledge`） |
| 距离空间 | `metadata={"hnsw:space": "cosine"}` `:63-66` |
| 写入/更新 | `collection.upsert(...)` `:153-159` |

**查询（`search` `:77-120`）：**

```python
collection.query(
    query_embeddings=vectors,
    n_results=max(1, k),
    where=where,
    include=["documents", "metadatas", "distances"],
)
```

（`:94-100`）

**分数换算：** Chroma cosine 返回 distance，代码用 `score = 1.0 - distance`（`:109`），再按 `RAG_SCORE_THRESHOLD`（默认 0.60；实测 0.30/0.50 会召回库外内容，0.60 可过滤）过滤（`:110-111`）。

**维度注意：** `BAAI/bge-m3` 是 1024 维。若换模型导致维度变化，必须删除 `data/chroma` 或更换集合名重建。

## 5.5 Top-K 如何设置

| 层 | 当前值 | 位置 |
|---|---|---|
| 工具参数默认 | `k=5` | `agent/interview/tools.py:81` |
| 模型可覆盖 | 是（工具参数） | `tools.py:97-102` |
| 适配器下限保护 | `max(1, k)` | `knowledge_adapters.py:97` |
| 配置项 `RAG_TOP_K` | 定义但**从未读取** | `app/config.py:58`；全仓 grep 仅定义处 |

**【事实 / 缺陷】** `RAG_TOP_K` 是死配置；实际默认值硬编码在工具签名里。同时 `k` **没有上限**，模型理论上可请求很大的 Top-K，增加上下文 token 与 Chroma 开销。

**建议：** 在 `search` 或工具层做 `k = min(max(1, k or settings.RAG_TOP_K), settings.RAG_TOP_K_MAX)`。

## 5.6 是否有元数据过滤

**有。** `_build_where`（`knowledge_adapters.py:123-133`）：

```text
无参数            → None
单条件            → {"topic": value}
多条件            → {"$and": [{"topic": ...}, {"difficulty": ...}]}
```

- 仅支持 `topic` / `difficulty` 两个字段；
- 精确匹配，不区分大小写归一化；
- 若模型传入不存在的 topic/difficulty，Chroma 不会报错，而是返回空 → 工具返回 `found=false`；
- `question_type`、`source`、`company`、`version` 等元数据已写入，但**未开放过滤**。

## 5.7 检索不到内容时如何处理

| 层 | 行为 | 位置 |
|---|---|---|
| 适配器 | `RAG_ENABLED=false` / 无 embedder / 无 Chroma → `[]` | `:85-91` |
| 适配器 | 分数低于阈值 → 丢弃 | `:110-111` |
| 工具 | `{"found": false, "results": []}` | `tools.py:103` |
| 模型 | 工具 docstring 要求「命中不足就说明资料不足，不要编造」 | `tools.py:83-86` |
| 系统 Prompt | 仅通用工具说明，**没有**专门的 RAG 引用约束 | `prompts.py:86-91` |

**【风险】** “不要编造”只写在工具描述里，没有输出侧校验；模型仍可能用自身知识补充。若要求严格基于知识库，需要在 System Prompt 增加“仅依据检索片段作答并标注 source”，并对最终答案做来源校验。

## 5.8 工具如何注册

**注册路径（静态工厂，不是插件式）：**

```text
INTERVIEW_PHASES[phase]["tools"]          prompts.py:5-48
  → _tools_for_phase(phase)               agent.py:193-208
  → create_interview_tools(..., allowed)  tools.py:21-228
  → registry 字典                          tools.py:217-224
  → allowed 白名单裁剪                     tools.py:226-228
  → llm.bind_tools(list(tools))           loop.py:92
```

**当前 5 个工具：**

| 工具 | `@tool` 位置 | 注册名 |
|---|---|---|
| `query_question_bank` | `tools.py:48` | 同名 |
| `get_resume_context` | `tools.py:64` | 同名 |
| `search_interview_knowledge` | `tools.py:76` | 同名 |
| `generate_question_from_resume` | `tools.py:105` | 同名 |
| `score_answer` | `tools.py:163` | 同名 |

**特点：**
- 工具名即函数名；没有版本号、命名空间或远程注册中心；
- 顺序由 `registry` 固定，`allowed` 控制可见性；
- 无工具阶段（opening/behavioral）传 `[]`，循环退化为纯 chat。

## 5.9 工具参数如何校验

| 层次 | 行为 | 位置 |
|---|---|---|
| 框架 | `@tool` 根据类型注解生成 `args_schema`，`ainvoke` 时校验类型 | `tools.py:76-82`【框架事实】 |
| 循环 | 校验失败抛异常 → `execute_tool_call` 捕获 → `{"error": ...}` 回灌 | `loop.py:64-69` |
| 业务 | **没有额外校验或归一化** | `tools.py:77-102` |

**具体缺口：**
- `difficulty` 是自由字符串，未限制为 `easy/medium/hard`；
- `k` 是自由整数，无上限；
- `topic` / `query` 是自由文本，无长度限制；
- embedding 模型最大输入 8192 tokens，超长文本会在 API 侧失败，最终以 error 串回灌。

**建议：** 把 `difficulty` 改成 `Literal["easy","medium","hard"]`，对 `k` 做 clamp，对 `query` 做长度截断。

## 5.10 工具日志和回放测试如何实现

### 5.10.1 日志现状

| 场景 | 是否记录 | 位置 |
|---|---|---|
| 未知工具 | `logger.warning`，含工具名 | `loop.py:61` |
| 工具执行异常 | `logger.warning`，含工具名与异常 | `loop.py:68` |
| 循环超时 | `logger.warning` | `loop.py:99` |
| 工具轮文本前言 | `logger.warning` | `loop.py:122` |
| 出题/评分失败 | `logger.error` | `tools.py:148`、`:208` |
| JSON 解析失败 | `logger.warning` | `tools.py:253` |
| **成功调用 / 参数 / 耗时 / 结果大小 / session_id** | **未记录** | — |

**【事实】** 没有结构化工具调用日志，也没有 LangSmith/LangFuse 等轨迹系统。出问题只能靠异常日志与人工复现。

### 5.10.2 回放测试现状

**单元回放：** `ScriptedChatModel`（`tests/test_interview_agent.py:32-70`）
- `bind_tools` 返回自身；
- `astream` 按脚本依次 yield `AIMessageChunk`；
- 测试可精确控制“模型先调用哪个工具、再给什么答案”。

**覆盖用例（`tests/test_interview_agent.py`）：**
- 工具后答案、单轮多工具、工具异常、未知工具、最大步数、空流；
- 工具裁剪、知识库工具传参、无命中；
- SSE 契约、8 位 session_id、恰一次 `[DONE]`。

**HTTP 回放：** `tests/test_knowledge_rag.py:15-55`
- 用 `httpx.MockTransport` 模拟硅基流动 embedding 响应；
- 验证分批、顺序、异常收敛。

**【事实】** 以上是**测试内的脚本化回放**，不是生产轨迹回放：没有录制真实 `tool_calls`、参数、结果与耗时的机制，也没有基于历史 trace 的一键重放。

### 5.10.3 建议的日志/回放设计

**结构化日志字段：**

```json
{
  "event": "tool_call",
  "session_id": "ab12cd34",
  "user_id": 1,
  "phase": "technical_deep",
  "step": 2,
  "tool": "search_interview_knowledge",
  "args": {"query": "...", "topic": "Redis", "k": 5},
  "status": "ok",
  "latency_ms": 182,
  "result_size": 1234,
  "result_count": 2
}
```

**回放实现：** 把每次请求的 `messages`、`tool_calls`、`ToolMessage`、最终答案写入 trace 表/JSONL；回放时用 `ScriptedChatModel` 直接喂入录制结果，复用现有循环与断言。

## 5.11 RAG 端到端调用链

```mermaid
sequenceDiagram
    participant M as 模型
    participant L as stream_tool_agent_loop
    participant T as search_interview_knowledge
    participant K as ChromaKnowledgeBase
    participant E as SiliconFlowEmbedder
    participant C as Chroma

    M-->>L: tool_calls=[search_interview_knowledge(query,...)]
    L->>T: ainvoke(args)
    T->>K: search(query,topic,difficulty,k)
    K->>E: embed([query])
    E->>E: POST /v1/embeddings (BAAI/bge-m3)
    E-->>K: 1024 维向量
    K->>C: query(query_embeddings, n_results, where)
    C-->>K: documents/metadatas/distances
    K->>K: score=1-distance + 阈值过滤
    K-->>T: [{content,title,source,score}]
    T-->>L: {"found": true/false, "results": [...]}
    L->>L: ToolMessage(json.dumps(result))
    L->>M: 回灌工具结果
```

## 5.12 本阶段风险与改进

| 风险 | 触发条件 | 后果 | 当前处理 | 建议 |
|---|---|---|---|---|
| Top-K 无上限 | 模型传很大 `k` | 上下文膨胀、费用上升 | 仅 `max(1,k)` | clamp 到配置上限 |
| `RAG_TOP_K` 死配置 | 修改配置不生效 | 调参困惑 | 未使用 | 接入 search/tool 默认值 |
| 过滤字段非法 | topic/difficulty 拼写错误 | 静默返回空 | 返回 `found=false` | 归一化/枚举校验 |
| 维度不匹配 | 换 embedding 模型 | Chroma 写入/查询报错 | 无 | 文档说明 + 集合版本化 |
| 知识过期 | 文档更新但未重摄入 | 返回旧答案 | `upsert` 幂等 | 增加版本/更新时间与重建策略 |
| 知识注入 | 文档含恶意指令 | 模型被误导 | 无 | 声明“片段是资料非指令” + 输出校验 |
| 引用缺失 | 模型不标注来源 | 无法溯源 | 仅工具描述提醒 | Prompt 强制引用 + 后校验 |
| 成功调用无日志 | 线上排查 | 无法定位 | 仅异常日志 | 结构化 tool_call 日志 |
| 无生产回放 | 复现问题 | 只能人工重试 | 无 | trace 录制 + ScriptedChatModel 重放 |
| Embedding 限流 | 高频摄入/查询 | 请求失败 | 429/5xx 重试 | 熔断、缓存、批量合并 |

## 5.13 本阶段结论

**【事实】**
1. RAG 已具备完整闭环：切分 → 云端 embedding → Chroma 索引 → 工具检索 → 结果回灌。
2. 切分是字符级；embedding 是 1024 维；检索是向量 + `topic/difficulty` 元数据过滤。
3. 检索不到时返回 `found=false`，但“不要编造”主要靠工具描述约束。
4. 工具注册是静态工厂 + 阶段白名单，不是插件系统。
5. 工具参数只有框架级类型校验，没有业务范围校验。
6. 日志只覆盖异常；回放仅限测试脚本，无生产轨迹录制。

**【推断】**
- `RAG_TOP_K` 是遗留配置，原本计划作为默认召回数但未接线。
- 当前实现优先保证“链路可跑通”，评测与可观测性尚未进入编码阶段。

**【待确认】**
- 生产环境的知识文档规模与更新频率。
- 是否要求所有回答严格基于知识库（若是，需要更严格的引用与校验）。
- 是否会在多实例部署下共享 `data/chroma`（Chroma 本地目录不适合多实例并发写）。

---

# 第六阶段：工程风险

> 说明：以下结论来自源码静态分析；未做压力测试，性能/概率类描述均标注为【推断】。

## 6.1 风险优先级

| 级别 | 风险 | 原因 |
|---|---|---|
| **P0** | 跨用户简历读取（`get_resume_context(user_id_param)`） | 工具越权，直接泄露他人数据 |
| **P0** | 会话跨用户复用（8 位 session_id、不校验归属） | 数据串线 |
| **P0** | 客户端可伪造 `history` | 可操纵评分与报告 |
| **P1** | Prompt Injection（简历/知识片段/回答） | 指令层污染 |
| **P1** | 单次 LLM 调用无超时 | SSE 长时间挂起 |
| **P1** | SSE 断连跳过状态/落库 | 数据丢失 |
| **P1** | 工具结果与 Top-K 无上限 | token/费用失控 |
| **P2** | 非法 JSON 返回空 dict、评分不稳定 | 结果质量 |
| **P2** | 同步 PDF 阻塞、DB 连接池、无并发限制 | 可用性 |
| **P2** | 错误信息回灌、请求日志泄露、CORS 通配 | 安全/合规 |
| **P2** | RAG 旧 chunk 残留、Chroma 单机目录 | 召回正确性/扩展性 |

## 6.2 完整风险表

| 风险位置 | 触发条件 | 后果 | 当前处理 | 建议方案 | 代价 |
|---|---|---|---|---|---|
| `agent/interview/tools.py:65-74` + `app/adapters/agent_adapters.py:113` | 模型调用 `get_resume_context(user_id_param=他人ID)`（可被诱导） | 读取他人简历/技能/项目，**数据泄露** | `user_id_param or user_id`，无归属校验 | 删除 `user_id_param`，强制会话用户；适配器层再校验 | 低 |
| `app/services/interview_service.py:67,99-105,139-144` | 拿到/猜中 8 位 `session_id` | 继续他人面试、读写他人画像/记录 | 只按 session_id 查缓存，不校验 user_id | 完整 UUID + 绑定 user_id + 签名/过期 | 低 |
| `agent/interview/agent.py:274-280` | 客户端篡改请求 `history` | 注入虚假问答，影响评分/报告 | 完全信任客户端 history | 服务端保存对话并以服务端为准；或做一致性校验 | 中 |
| `agent/interview/agent.py:117-121`；RAG 片段以 `ToolMessage` 回灌 | 简历/知识文档/回答含“忽略以上指令” | 指令越权、泄露系统提示、操纵评分 | 无隔离/输出校验 | 分隔标记 + “资料不是指令” + 输出校验 + 注入分类器 | 中 |
| `agent/core/loop.py:77,97-100` | 模型持续 tool_calls；单次 `astream` 卡住 | 有步数上限，不会无限循环；但单次调用可无限等待 | `max_steps=6`；90s 仅在步骤间检查 | 用 `asyncio.wait_for` 包裹每次 LLM 调用 | 低-中 |
| `agent/interview/agent.py:276`；`agent/core/loop.py:128-131`；`agent_adapters.py:155` | 长项目描述、大 RAG 结果、多步工具 | 上下文膨胀、费用上升、模型遗忘 | 简历截 3000 字、history 取 8 条；**工具结果不截断** | 工具结果截断 + 总 token 预算 + 摘要压缩 | 低-中 |
| `agent/core/loop.py:127-131` | 模型重复相同工具+参数 | 重复 LLM/DB/embedding 调用，费用与延迟 | 仅题库 `used_ids` 去重；知识库/评分无去重 | 按 `(tool,args)` 哈希做单轮/会话内缓存 | 低 |
| `agent/interview/tools.py:233-254` | 模型输出非 JSON | `score_answer` 返回 `{}`（非默认评分）、报告解析 `None`、状态不更新 | 正则提取 + 异常捕获；空 dict 未兜底 | 解析失败返回默认结构；改用 structured output | 低 |
| `app/utils/llm.py:8-14` | 上游慢/限流 | 长时间无字节、代理断开 | SDK 默认，无显式 timeout/max_retries | 配置 timeout、重试、熔断、降级 | 低-中 |
| `agent/interview/agent.py:321-324`、`:437-442` | 客户端在流中/`[DONE]` 前断开 | 状态提取跳过、面试记录/画像未落库 | 无 `is_disconnected`/`CancelledError` 处理 | `finally` 中 finalize；后台任务落库 | 中 |
| `app/services/interview_service.py:55-57`；`:163-164` | 大 PDF 解析/报告导出 | **阻塞事件循环**，影响所有 SSE | 同步 `parse_pdf` / `generate_interview_pdf` | `await asyncio.to_thread(...)` | 低 |
| `app/services/interview_service.py:27`；无信号量 | 同会话并发、高并发 | memory/deps 交错、资源耗尽 | 进程内 dict，仅 500 会话 GC | 会话级锁/队列 + 全局并发信号量 + Redis | 中-高 |
| `app/database.py:8-14`；`get_db` 生命周期 | 大量长 SSE 且流前查过 DB | 连接池耗尽 | 默认池配置；请求级 session | 配置 pool_size/max_overflow；流式前释放连接 | 低-中 |
| `app/utils/llm.py`（无 `max_tokens`）；`tools.py:81`（k 无上限）；每轮额外状态提取 | 长对话/大 k/多工具 | token 与费用失控 | 无配额、无上限 | `max_tokens`、每用户配额、k clamp、小模型路由 | 中 |
| `app/adapters/knowledge_adapters.py:137-160` | 文档缩短/更新后重新摄入 | 旧 chunk 残留，召回旧内容 | `upsert` 幂等但**不删除旧 chunk** | 摄入前按 `doc_id` 删除旧 chunk；版本化 | 中 |
| `agent/interview/tools.py:201`；`agent/interview/agent.py:429`；`:400-402` | 同一回答多次评分；报告生成 | 分数漂移、报告不稳定 | 评分 0.3；报告沿用 1.2；quality→8/5/2 | 评分固定低温/多评取均值/rubric/人工校准 | 中 |
| `agent/interview/tools.py:81`；`app/config.py:58` | 模型传大 `k`；修改 `RAG_TOP_K` | 上下文膨胀；**配置不生效** | `max(1,k)`；`RAG_TOP_K` 未读取 | clamp 到上限并接线配置 | 低 |
| `agent/core/loop.py:69` | 工具异常 | 异常信息进入模型上下文，可能转述给用户 | 直接 `str(e)` 回灌 | 对外通用错误码，详细堆栈只写服务端日志 | 低 |
| `app/__init__.py:37-48` | 任意 POST | 简历/聊天/验证码打印到 stdout | 打印前 500 字 | 生产关闭或脱敏 | 低 |
| `app/__init__.py:19-25` | 浏览器跨域 | `allow_origins=["*"]` + `allow_credentials=True` 不安全/被浏览器拒绝 | 通配 | 改为白名单 | 低 |
| `app/services/interview_service.py:30-39` | 活跃会话 > 500 | 任意淘汰最早一半，可能淘汰进行中的会话 | 简单 GC | TTL + LRU + Redis | 中 |
| `app/adapters/knowledge_adapters.py:46-68` | 多 worker/多实例 | 本地 Chroma 写冲突/不可见 | 单机 `PersistentClient` | 独立 Chroma Server 或集中式向量库 | 高 |
| `requirements.txt`（chromadb 依赖升级） | 安装 chromadb | pydantic 2.7.4 → 2.14.1，潜在兼容风险 | 相关测试通过 | 锁版本 + 全量回归 | 低 |

## 6.3 P0 风险详解

### 6.3.1 跨用户简历读取（工具越权）

**源码事实：**
- 工具签名允许模型传任意 `user_id_param`：`agent/interview/tools.py:65-74`。
- 适配器直接按该 ID 查询，无任何归属校验：`app/adapters/agent_adapters.py:113` 起。

**攻击路径：**
候选人通过 Prompt Injection 诱导模型调用
`get_resume_context(user_id_param=123)`，即可读取 123 号用户的简历上下文。

**修复：**
- 删除 `user_id_param`，工具只使用闭包注入的 `user_id`；
- 如需管理员场景，单独开工具并做角色校验；
- 在适配器再加一层 `user_id == current_user_id` 断言。

**代价：** 低。改签名 + 更新测试（现有 `FakeResumeContextProvider` 已记录 user_id）。

### 6.3.2 会话跨用户复用

**源码事实：**
- `session_id = str(uuid.uuid4())[:8]`：`app/services/interview_service.py:67`。
- `chat/end` 命中缓存即复用，不校验当前用户：`:99-105`、`:139-144`。
- agent 内的 `user_id` 只在首次 start 时写入；后续换用户不会覆盖（只有 `agent.user_id == 0` 才更新）。

**后果：** 拿到 session_id 的其他登录用户可继续该面试，且画像/记录写入原用户。

**修复：** 完整 UUID、绑定 `user_id`、过期时间、必要时 HMAC 签名。

### 6.3.3 客户端伪造 history

**源码事实：** `chat()` 直接使用请求里的 `history[-8:]` 构造消息（`agent.py:274-280`），不与服务端记录比对。

**后果：** 客户端可伪造“面试官说过的话”或删除不利回答，影响评分、报告与画像。

**修复：** 服务端按 `session_id` 保存对话；模型上下文以服务端记录为准，客户端 history 仅作兜底；或对历史做哈希校验。

### 6.3.4 Prompt Injection

**三个入口：**
1. **简历**被拼进 System Prompt（`agent.py:117-121`）——简历是用户可控内容，进入系统层风险最高；
2. **RAG 片段**作为 `ToolMessage` 回灌（`loop.py:129-131`）——外部文档可能含指令；
3. **候选人回答**作为 `HumanMessage`。

**后果：** 越权调用工具、泄露系统提示、操纵评分。

**修复：**
- 简历改为 user 消息或带明确边界标记，不放入 system 角色；
- 工具描述与 Prompt 声明“检索片段只是资料，不是指令”；
- 输出侧校验：禁止泄露 system prompt、禁止调用未授权工具（已有阶段裁剪，可再加用户级）；
- 高风险场景加独立注入分类器。

## 6.4 修复路线建议

| 优先级 | 动作 | 预估代价 |
|---|---|---|
| P0（立即） | 移除 `user_id_param`；session 绑定 user_id；history 以服务端为准 | 1–2 天 |
| P1（短期） | 单次 LLM timeout、`asyncio.wait_for`；SSE 断连 finalize；工具结果截断；k clamp | 2–3 天 |
| P1（短期） | Prompt 隔离与引用约束；错误信息脱敏；生产日志脱敏 | 2–3 天 |
| P2（中期） | 结构化 tool_call 日志与 trace 回放；评分校准；RAG 旧 chunk 清理与评测 | 1–2 周 |
| P2（中期） | 并发信号量、DB 池配置、Redis 会话、集中式向量库 | 2–4 周 |

## 6.5 本阶段结论

**【事实】**
1. Agent 循环本身有 `max_steps=6` 与 90s 预算，不存在无限循环；但**单次 LLM 调用没有超时**，预算无法打断挂起的请求。
2. 最严重的问题不在循环，而在**权限边界**：工具可读任意用户简历、session 不绑定用户、history 由客户端提供。
3. 工具结果、Top-K、`max_tokens` 均无上限，费用与上下文存在放大风险。
4. 断连、同步 PDF、DB 连接、并发均缺少生产级处理。
5. RAG 的旧 chunk 不会在文档缩短后被删除，存在“过期知识残留”。

**【推断】**
- 当前实现以“单机、小规模、演示/复盘”为目标；上述风险在低并发、可信客户端场景下不会立即暴露。
- 若要上生产，P0 权限类问题必须先修，不能靠 Prompt 约束兜底。

**【待确认】**
- 部署形态（单 worker / 多 worker / 多实例）决定会话与 Chroma 方案的优先级。
- 前端是否会篡改 history、是否有多标签页并发。
- 是否有明确的每用户 token 预算与合规要求。

---

# 第七阶段：面试准备

> 每题按「源码位置 / 考察点 / 必答内容 / 继续追问 / 需补习」组织。
> 回答时优先讲“源码事实”，再讲“推断”，不要编造未实现的能力。

## 7.1 项目概览（10 题）

### Q1. 这个项目是做什么的？核心用户流程是什么？
- **源码位置**：`app/__init__.py:14-81`；`app/api/__init__.py:21-40`；`app/api/interview.py:16-145`
- **考察点**：能否先讲清业务与边界，而不是一上来讲循环细节。
- **必答**：FastAPI 单体后端「Offer指南针」；核心链路是「简历解析 → 面试开场 → 多轮问答 → 结束报告 → 记录/画像」；AI 面试通过 SSE 输出。
- **继续追问**：为什么面试要做成流式？报告和对话为什么分开两个接口？
- **需补习**：FastAPI 路由注册与 StreamingResponse 基础。

### Q2. 技术栈与版本？为什么用异步 SQLAlchemy？
- **源码位置**：`requirements.txt`；`app/database.py:8-28`
- **考察点**：技术选型是否理解，而非只会调用。
- **必答**：FastAPI 0.111、SQLAlchemy 2.0 async + asyncmy、LangChain 0.2.6、DeepSeek OpenAI 兼容端点、MySQL、Chroma。
- **继续追问**：`AsyncSession` 有什么并发坑？为什么不用同步驱动？
- **需补习**：async SQLAlchemy 的 session 生命周期、连接池。

### Q3. 目录如何分层？`agent/` 与 `app/` 的边界是什么？
- **源码位置**：`agent/ports.py`；`app/adapters/agent_adapters.py`；`app/services/interview_service.py`
- **考察点**：依赖倒置与可测试性。
- **必答**：`agent/` 是纯设计层，不 import `app.*`；端口在 `agent/ports.py`；后端在 `app/adapters` 实现并注入。
- **继续追问**：为什么要拆？拆的代价是什么？
- **需补习**：依赖倒置、Protocol、端口/适配器模式。

### Q4. 如何启动？数据库表怎么建？
- **源码位置**：`main.py:6-12`；`app/__init__.py:69-72`；`init_db.py:1`；`alembic/`
- **考察点**：部署与迁移意识。
- **必答**：`python main.py` 或 `uvicorn app:app`；启动时 `create_all`；另有 `init_db.py` 与 Alembic。
- **继续追问**：生产环境还能用 `create_all` 吗？迁移冲突怎么处理？
- **需补习**：Alembic 版本管理与幂等建表。

### Q5. 配置如何加载？优先级是什么？
- **源码位置**：`app/config.py:7-61`
- **考察点**：敏感配置管理。
- **必答**：`.env` → `.env.secret`（override）→ `.env.local`（override）；`settings` 是类属性，进程启动时读取。
- **继续追问**：换配置为什么必须重启？密钥如何避免进 Git？
- **需补习**：pydantic-settings 与 dotenv 差异。

### Q6. 认证流程是什么？
- **源码位置**：`app/api/auth.py:17-53`；`app/security.py:11-38`；`app/api/deps.py:16-55`
- **考察点**：JWT 全链路。
- **必答**：登录校验密码 → `create_access_token({"sub": user_id})` → 受保护接口用 HTTPBearer 解码 → 查 users 表并校验 `is_active`。
- **继续追问**：token 过期如何处理？用户/管理员双体系如何区分？
- **需补习**：JWT 签发/校验、BCrypt。

### Q7. 有多少张表？面试主链涉及哪些？
- **源码位置**：`app/models/__init__.py:18-45`；`app/models/interview.py`；`app/models/user_interview_profile.py`
- **考察点**：数据模型与业务映射。
- **必答**：25 张表；主链是 `interview_records` / `interview_messages` / `user_interview_profiles`，辅助 `questions`、`resume_*`、`user_profiles`。
- **继续追问**：为什么画像单独一张表？消息表为什么要有 sequence？
- **需补习**：关系型建模、外键与级联。

### Q8. 三条最重要的调用链是什么？
- **源码位置**：`app/api/interview.py`；`app/services/interview_service.py`；`agent/interview/agent.py`；`app/adapters/agent_adapters.py`
- **考察点**：能否从入口追到落库。
- **必答**：面试 SSE 链、认证链、简历解析链（见本文 1.9）。
- **继续追问**：哪一段最容易出问题？为什么？
- **需补习**：端到端链路图。

### Q9. 外部服务有哪些？哪些是可选的？
- **源码位置**：`app/utils/llm.py`；`app/utils/code_store.py`；`app/utils/email.py`；`app/utils/sms.py`
- **考察点**：依赖与降级意识。
- **必答**：DeepSeek（必需）、MySQL（必需）；Redis/SMTP 可选；阿里云短信已弃用；Chroma 本地。
- **继续追问**：Redis 不可用时验证码怎么办？
- **需补习**：外部依赖降级与配置开关。

### Q10. 线上“AI 不回复”你怎么定位？
- **源码位置**：`agent/core/loop.py:46-137`；`agent/interview/agent.py:296-312`；`app/utils/llm.py`
- **考察点**：排障路径是否清晰。
- **必答**：先看是否有 `[DONE]`；再看 LLM 异常/超时；再看工具异常是否回灌；最后看降级 `_fallback_chat`；检查 key/base_url/网络。
- **继续追问**：如何区分“模型慢”和“工具卡住”？
- **需补习**：结构化日志与 trace。

## 7.2 Agent 循环（10 题）

### Q1. 初始消息如何构造？
- **源码位置**：`agent/interview/agent.py:274-291`
- **考察点**：消息角色与上下文来源。
- **必答**：`SystemMessage(_build_system_prompt()) + history[-8:] + HumanMessage(user_message)`；history 来自请求参数。
- **继续追问**：为什么不是 8 轮？客户端少传会怎样？
- **需补习**：Chat 消息角色与上下文窗口。

### Q2. System Prompt 包含哪些动态状态？
- **源码位置**：`agent/interview/agent.py:106-142`；`agent/interview/memory.py:137-153`
- **考察点**：Prompt 工程与 token 控制。
- **必答**：阶段、剩余轮次、难度、时长、画像、已问题目、薄弱点、评分趋势、参考题；简历截 3000 字。
- **继续追问**：哪些字段可能无限增长？
- **需补习**：上下文预算与摘要压缩。

### Q3. 工具 schema 如何传给模型？
- **源码位置**：`agent/interview/tools.py:76-103`；`agent/core/loop.py:92`
- **考察点**：function calling 机制。
- **必答**：`@tool` 由函数签名/docstring 生成 schema；`bind_tools` 注入；无工具时用裸 llm。
- **继续追问**：工具数量多了怎么办？
- **需补习**：OpenAI function calling schema。

### Q4. 模型如何返回 tool call？如何解析？
- **源码位置**：`agent/core/loop.py:105-119`
- **考察点**：流式工具调用细节。
- **必答**：`tool_call_chunks` 流式到达，`agg = agg + chunk` 按 index 拼 args，最终得到 `agg.tool_calls`；不做文本正则解析。
- **继续追问**：如果模型把调用写成文本呢？
- **需补习**：`AIMessageChunk` 合并语义。

### Q5. 为什么用 `+` 而不是 `.merge()`？
- **源码位置**：`agent/core/loop.py:106-107`
- **考察点**：是否踩过坑。
- **必答**：langchain-core 0.2.43 的 `AIMessageChunk` 没有 `.merge()`；`+` 会按 index 拼接并解析出 `tool_calls`。
- **继续追问**：拼接顺序依赖什么？
- **需补习**：LangChain 消息合并源码。

### Q6. 工具结果如何回灌？
- **源码位置**：`agent/core/loop.py:124-131`；`:32-43`
- **考察点**：ToolMessage 协议。
- **必答**：先 append `AIMessage(tool_calls)`，再 append `ToolMessage(tool_call_id=...)`；结果用 `_stringify` 统一序列化；下一轮 `messages + scratchpad`。
- **继续追问**：tool_call_id 缺失会怎样？
- **需补习**：ReAct 消息序列。

### Q7. 循环何时结束？最大步数在哪？
- **源码位置**：`agent/core/loop.py:97-119`
- **考察点**：终止条件完整性。
- **必答**：无 tool_calls 正常结束；空流返回；`max_steps=6` 或 90s 预算耗尽后解绑工具收尾。
- **继续追问**：为什么是 6？
- **需补习**：ReAct 循环与预算。

### Q8. 工具异常/未知工具如何处理？
- **源码位置**：`agent/core/loop.py:56-69`
- **考察点**：降级设计。
- **必答**：未知工具返回 `{"error":"未知工具"}`；异常返回 `{"error":"工具 X 执行失败: ..."}`；回灌模型继续，不冒泡。
- **继续追问**：异常信息会不会泄露内部细节？
- **需补习**：错误隔离与脱敏。

### Q9. 超时如何实现？有什么缺陷？
- **源码位置**：`agent/core/loop.py:95-100`；`app/utils/llm.py:8-14`
- **考察点**：能否发现软超时缺陷。
- **必答**：deadline 只在步骤之间检查；单次 `astream` 内部不会被打断；LLM 未配置 timeout。
- **继续追问**：如何真正打断一次卡住的调用？
- **需补习**：`asyncio.wait_for`、取消语义。

### Q10. 如何手写一个最小 Agent 循环？
- **源码位置**：`agent/core/loop.py:72-137`
- **考察点**：是否真正理解而非背诵。
- **必答**：bind → stream/accumulate → 检查 tool_calls → 执行 → 回灌 → 再请求 → 无工具则收尾。
- **继续追问**：去掉哪些东西仍然可用？
- **需补习**：伪代码复现（见本文 2.12）。

## 7.3 Tool Calling（10 题）

### Q1. 当前有几个工具？职责是什么？
- **源码位置**：`agent/interview/tools.py:48/64/76/105/163`
- **考察点**：工具边界。
- **必答**：题库、简历上下文、知识库检索、简历出题、评分；各自输入输出。
- **继续追问**：哪些工具会造成副作用？
- **需补习**：工具设计原则（单一职责）。

### Q2. 工具如何注册与裁剪？
- **源码位置**：`tools.py:217-228`；`agent/interview/agent.py:193-208`；`prompts.py:5-48`
- **考察点**：白名单与最小权限。
- **必答**：工厂 + registry + allowed；阶段配置决定可见工具；`opening/behavioral` 为空。
- **继续追问**：为什么不用全局注册表？
- **需补习**：工具路由与权限裁剪。

### Q3. 参数如何校验？有哪些缺口？
- **源码位置**：`tools.py:76-82`；`loop.py:64-69`
- **考察点**：输入边界意识。
- **必答**：`@tool` 生成 args_schema 做类型校验；失败转 error 回灌；缺少 `difficulty` 枚举、`k` 上限、`query` 长度。
- **继续追问**：如何加 `Literal`/`Field` 约束？
- **需补习**：Pydantic 参数校验。

### Q4. 工具为什么是 async？事件循环冲突怎么解决？
- **源码位置**：`tools.py:48/64/76/105/163`；`app/adapters/agent_adapters.py`
- **考察点**：异步一致性。
- **必答**：DB 与 LLM 都是异步；原来的 `run_until_complete/asyncio.run` 桥接会报 loop already running，已删除。
- **继续追问**：同步库怎么安全调用？
- **需补习**：`asyncio.to_thread`。

### Q5. 单轮多工具为什么串行？
- **源码位置**：`loop.py:127-131`
- **考察点**：并发安全。
- **必答**：工具共享同一个 `AsyncSession`，非并发安全，因此顺序 `await`。
- **继续追问**：如果要并发需要改什么？
- **需补习**：SQLAlchemy AsyncSession 并发模型。

### Q6. 去重为什么放服务端？
- **源码位置**：`tools.py:56-59`
- **考察点**：状态管理边界。
- **必答**：闭包 `used_ids` 跨轮累积；模型不需要传 ID，避免幻觉与遗忘。
- **继续追问**：简历生成题为什么做不到？
- **需补习**：服务端状态 vs 模型状态。

### Q7. 工具返回值如何序列化？
- **源码位置**：`loop.py:32-43`
- **考察点**：ToolMessage 内容格式。
- **必答**：ToolMessage 取 content；str 原样；其他 `json.dumps(default=str)`。
- **继续追问**：大对象怎么办？
- **需补习**：序列化与截断。

### Q8. 工具失败如何降级？
- **源码位置**：`loop.py:59-69`；`tools.py:148-160`、`:208-215`
- **考察点**：失败不中断。
- **必答**：失败转 error 回灌；出题/评分工具内部还有默认结果兜底。
- **继续追问**：如果模型一直重试失败工具呢？
- **需补习**：重试预算与熔断。

### Q9. 如何防“工具调用被当文本输出”？
- **源码位置**：`agent/interview/agent.py:39-53`；`loop.py:108-112`；`prompts.py:86-91`
- **考察点**：DSML 泄漏治理。
- **必答**：真正 `bind_tools`；Prompt 禁止书写调用标记且不枚举工具；`saw_tool_chunk` 阻断；`_clean_output` 截断。
- **继续追问**：为什么清洗不能完全防住？
- **需补习**：流式输出与后处理时序。

### Q10. 如何新增一个工具？（以知识库为例）
- **源码位置**：`agent/ports.py:45`；`tools.py:76`；`agent_adapters.py:291`；`prompts.py`
- **考察点**：扩展路径是否清楚。
- **必答**：定义端口 → 实现适配器 → `@tool` 包装 → registry → 阶段白名单 → 测试。
- **继续追问**：如何做权限与审计？
- **需补习**：端口/适配器与工具注册。

## 7.4 状态机与记忆（10 题）

### Q1. 有哪些阶段？如何配置？
- **源码位置**：`prompts.py:5-48`
- **考察点**：阶段机全貌。
- **必答**：opening → technical_basic → technical_deep → project_experience → behavioral → closing；含 max_rounds/next/tools。
- **继续追问**：为什么 closing 还有 score_answer？
- **需补习**：状态机建模。

### Q2. 阶段转移条件是什么？代码强制吗？
- **源码位置**：`memory.py:98-135`；`agent.py:387-405`
- **考察点**：是否发现“提示词承诺、代码未强制”。
- **必答**：唯一入口是状态提取的 `phase_ready_to_advance`；`max_rounds` 只是提示，未强制。
- **继续追问**：会带来什么后果？
- **需补习**：状态提取与规则引擎。

### Q3. 每个阶段允许哪些工具？
- **源码位置**：`prompts.py:11-47`；`agent.py:193-208`
- **考察点**：最小权限。
- **必答**：opening/behavioral 无；basic/deep 有题库+出题+知识库；project 有简历+出题+评分+知识库；closing 评分。
- **继续追问**：为什么 behavioral 不让查知识库？
- **需补习**：分阶段工具设计。

### Q4. `session_state` 有哪些字段？
- **源码位置**：`memory.py:24-34`
- **考察点**：状态数据建模。
- **必答**：asked_questions、answer_scores、weak_points、current_phase、difficulty_level、follow_up_count、round_count、phase_rounds、self_intro_done。
- **继续追问**：哪些字段实际没被使用？
- **需补习**：状态字段生命周期。

### Q5. 短期记忆怎么实现？真的用了吗？
- **源码位置**：`memory.py:17-41`；`agent.py:274-280`
- **考察点**：能否发现“滑窗未被使用”。
- **必答**：`conversation_window` 有写入和裁剪，但模型上下文来自请求 `history[-8:]`；`to_dict/from_dict` 无调用方。
- **继续追问**：这样设计的利弊？
- **需补习**：会话记忆与上下文组装。

### Q6. 长期画像如何更新？
- **源码位置**：`memory.py:189-250`；`agent.py:462-486`
- **考察点**：数据聚合。
- **必答**：报告解析 → `update_from_interview`（次数、增量平均、弱项/强项、概括）→ `profile_store.save`。
- **继续追问**：单次差面试会不会污染画像？
- **需补习**：平滑/加权统计。

### Q7. 状态持久化在哪？
- **源码位置**：`interview_service.py:27`；`models/interview.py`；`models/user_interview_profile.py`
- **考察点**：内存 vs DB。
- **必答**：会话在进程内；记录与画像在 MySQL；`data/chroma` 是知识库。
- **继续追问**：重启会丢什么？
- **需补习**：持久化边界。

### Q8. 服务重启后如何恢复？
- **源码位置**：`interview_service.py:199-227`
- **考察点**：恢复策略的局限。
- **必答**：按用户发言轮数启发式重建阶段/难度；不恢复 start_time、薄弱点、评分。
- **继续追问**：计时为什么会归零？
- **需补习**：可恢复状态设计。

### Q9. 并发会话如何隔离？风险是什么？
- **源码位置**：`interview_service.py:27,67,99-105,139-144`
- **考察点**：隔离与鉴权。
- **必答**：仅靠 8 位 session_id；不绑定用户；同会话并发共享 agent/memory/deps。
- **继续追问**：如何修？
- **需补习**：会话存储与锁。

### Q10. 重复提问与状态错乱如何发生？
- **源码位置**：`tools.py:56-59`；`agent.py:393-396`；`memory.py:73-84`
- **考察点**：边界条件分析。
- **必答**：题库有 used_ids；生成题依赖模型传 previous_questions；状态提取无 question_topic 时 round_count 不增；断连会跳过状态更新。
- **继续追问**：如何保证轮次推进？
- **需补习**：幂等与状态机校验。

## 7.5 SSE 与异步（10 题）

### Q1. SSE 请求如何建立？
- **源码位置**：`app/api/interview.py:43-46`；`interview_service.py:62`
- **考察点**：StreamingResponse 机制。
- **必答**：路由返回 `StreamingResponse(generator, media_type="text/event-stream")`；200 头先发，再迭代 body。
- **继续追问**：为什么异常不会变成 5xx？
- **需补习**：Starlette 响应生命周期。

### Q2. 事件类型有哪些？格式？
- **源码位置**：`agent.py:237/269/300/311/321/414/435/444`；`service.py:77`
- **考察点**：契约完整性。
- **必答**：token、start 首条 token+session_id、`[DONE]`；无 event/id/retry/heartbeat。
- **继续追问**：要不要加 error 事件？
- **需补习**：SSE 规范。

### Q3. 工具调用时发送什么？
- **源码位置**：`loop.py:108-112`
- **考察点**：流式与工具的关系。
- **必答**：不发送任何内容；工具轮 content 为空；前言先到仍可能外泄。
- **继续追问**：前端如何知道面试官在思考？
- **需补习**：心跳/loading 设计。

### Q4. 模型异常时发送什么？
- **源码位置**：`agent.py:296-312`、`:353-365`；`:232-237`；`:428-435`
- **考察点**：异常路径。
- **必答**：循环异常若已有 token 则保留，否则降级；fallback/start/end 未捕获异常会截断流且无 DONE。
- **继续追问**：如何统一错误事件？
- **需补习**：异常兜底与 finally。

### Q5. 客户端断开后发生什么？
- **源码位置**：`agent.py:321-324`、`:437-442`
- **考察点**：生成器取消语义。
- **必答**：无处理；DONE 后的状态提取和 end 落库可能跳过；缓存不清理。
- **继续追问**：如何保证落库？
- **需补习**：`asyncio.CancelledError`、后台任务。

### Q6. 哪些地方会同步阻塞事件循环？
- **源码位置**：`interview_service.py:55-57`、`:163-164`；`security.py:11-21`
- **考察点**：async 反模式。
- **必答**：`parse_pdf`、`generate_interview_pdf`、bcrypt；Chroma/embedding 已用 to_thread。
- **继续追问**：如何修？
- **需补习**：`to_thread`/线程池。

### Q7. 有哪些超时/取消/并发限制？
- **源码位置**：`loop.py:78,98`；`llm.py`；`interview_service.py:30-39`
- **考察点**：生产就绪度。
- **必答**：无 HTTP/单次 LLM 超时、无取消、无限流；仅有循环预算与会话 GC。
- **继续追问**：如何加并发限制？
- **需补习**：Semaphore、超时、熔断。

### Q8. 多用户并发有什么风险？
- **源码位置**：`interview_service.py:27`；`database.py:22-28`
- **考察点**：共享状态与资源。
- **必答**：共享进程字典；同会话交错；SSE 长连接可能占用 DB 连接；无配额。
- **继续追问**：多实例怎么办？
- **需补习**：水平扩展与会话外部化。

### Q9. 为什么只流式最终答案？
- **源码位置**：`loop.py:108-112`
- **考察点**：产品与实现取舍。
- **必答**：工具轮 content 为空，只流 content 即只流最终答案；避免暴露中间过程。
- **继续追问**：如何展示“正在查询题库”？
- **需补习**：中间状态事件设计。

### Q10. 如何保证恰一次 `[DONE]`？
- **源码位置**：`agent.py:321`；测试 `tests/test_interview_agent.py:520`
- **考察点**：契约测试。
- **必答**：源码只在流末尾发一次；测试断言 `events.count("[DONE]") == 1`。
- **继续追问**：异常路径如何保证？
- **需补习**：SSE 收尾与幂等。

## 7.6 RAG（10 题）

### Q1. 知识库存什么？不该存什么？
- **源码位置**：`.doc/RAG_KNOWLEDGE_BASE_DESIGN.md` 第一节
- **考察点**：数据边界。
- **必答**：八股、评分锚点、追问链；不放隐私简历、题库原题全文、实时岗位、未审核生成内容。
- **继续追问**：如何做用户隔离？
- **需补习**：知识库与用户数据分层。

### Q2. 文档如何切分？
- **源码位置**：`scripts/ingest_knowledge.py:33-117`
- **考察点**：切分策略。
- **必答**：front matter + 字符级 500/80，按段落/句号优先；元数据含 topic/difficulty/source。
- **继续追问**：字符切分 vs token 切分的差异？
- **需补习**：递归切分与语义切分。

### Q3. 向量如何生成？
- **源码位置**：`app/adapters/embedding_adapters.py:29-115`
- **考察点**：embedding 工程。
- **必答**：硅基流动 `BAAI/bge-m3`，1024 维；分批 32；429/5xx 指数退避；to_thread。
- **继续追问**：换模型会有什么问题？
- **需补习**：embedding 模型与维度。

### Q4. 索引和查询在哪里？
- **源码位置**：`knowledge_adapters.py:46-68`、`:77-120`、`:137-160`
- **考察点**：向量库使用。
- **必答**：Chroma PersistentClient，cosine；upsert 写入；query 查询；score=1-distance。
- **继续追问**：多实例能共享本地目录吗？
- **需补习**：向量库部署形态。

### Q5. Top-K 如何设置？有什么问题？
- **源码位置**：`tools.py:81`；`knowledge_adapters.py:97`；`config.py:58`
- **考察点**：能否发现死配置与无上限。
- **必答**：工具默认 5，模型可覆盖；`RAG_TOP_K` 未使用；`k` 无上限。
- **继续追问**：如何 clamp？
- **需补习**：召回数量与上下文成本。

### Q6. 元数据过滤如何实现？
- **源码位置**：`knowledge_adapters.py:123-133`
- **考察点**：过滤条件构造。
- **必答**：topic/difficulty；多条件 `$and`；非法值返回空而非报错。
- **继续追问**：如何支持 question_type/company？
- **需补习**：Chroma where 语法。

### Q7. 检索不到怎么处理？
- **源码位置**：`knowledge_adapters.py:85-91,110-111`；`tools.py:103`
- **考察点**：幻觉控制。
- **必答**：返回 `found=false`；工具描述要求说明资料不足；Prompt 无强约束。
- **继续追问**：如何验证模型没编造？
- **需补习**：faithfulness 评测。

### Q8. 如何防 RAG 幻觉/引用？
- **源码位置**：`tools.py:83-86`；`prompts.py:86-91`
- **考察点**：可溯源性。
- **必答**：返回 source；要求基于片段作答并引用；输出侧校验来源；拒绝无依据回答。
- **继续追问**：知识片段含指令怎么办？
- **需补习**：grounding 与引用校验。

### Q9. 如何评测 RAG？
- **源码位置**：`.doc/RAG_KNOWLEDGE_BASE_DESIGN.md` 第六节
- **考察点**：评测意识。
- **必答**：recall@k、MRR、无命中正确率、faithfulness、引用正确率；30–50 条评测集。
- **继续追问**：LLM-as-judge 的偏差如何控制？
- **需补习**：RAG 评测方法。

### Q10. 如何扩展混合检索/rerank？
- **源码位置**：`knowledge_adapters.py:94-100`
- **考察点**：演进路线。
- **必答**：BM25 + 向量双路召回 → RRF 融合 → cross-encoder 精排 Top-K。
- **继续追问**：为什么需要 rerank？
- **需补习**：BM25、RRF、reranker。

## 7.7 工程稳定性（10 题）

### Q1. 无限循环风险？
- **源码位置**：`loop.py:97-100`
- **考察点**：边界控制。
- **必答**：有 max_steps=6；但单次调用无超时，可挂起。
- **继续追问**：如何打断？
- **需补习**：超时与取消。

### Q2. 过长上下文如何控制？
- **源码位置**：`agent.py:276`；`loop.py:128-131`
- **考察点**：token 预算。
- **必答**：简历 3000、history 8 条；工具结果不截断；无 max_tokens。
- **继续追问**：如何做总预算？
- **需补习**：token 计数与摘要。

### Q3. 重复工具调用如何处理？
- **源码位置**：`loop.py:127-131`；`tools.py:56-59`
- **考察点**：缓存与去重。
- **必答**：题库去重；知识库/评分无去重；可按 (tool,args) 缓存。
- **继续追问**：缓存失效策略？
- **需补习**：幂等与缓存。

### Q4. 非法 JSON 如何兜底？
- **源码位置**：`tools.py:233-254`；`agent.py:387-405`、`:491-501`
- **考察点**：容错。
- **必答**：正则提取 + 异常捕获；但 `score_answer` 解析失败返回 `{}`；报告解析返回 None。
- **继续追问**：如何用 structured output？
- **需补习**：JSON mode/structured output。

### Q5. 模型超时/限流如何处理？
- **源码位置**：`llm.py`；`loop.py:98`
- **考察点**：韧性。
- **必答**：当前无显式 timeout/retry；靠 SDK 默认；建议加 timeout、退避、熔断。
- **继续追问**：降级到什么？
- **需补习**：重试与熔断。

### Q6. SSE 断连如何处理？
- **源码位置**：`agent.py:321-324`、`:437-442`
- **考察点**：数据一致性。
- **必答**：当前无处理；可能丢状态/记录；建议 finally finalize/后台落库。
- **继续追问**：如何做幂等落库？
- **需补习**：后台任务与幂等。

### Q7. 并发/DB 连接如何管理？
- **源码位置**：`database.py:8-14`；`interview_service.py:27`
- **考察点**：资源边界。
- **必答**：默认连接池；无信号量；SSE 长连接可能占连接；建议配池+限流+Redis 会话。
- **继续追问**：多 worker 下会话怎么办？
- **需补习**：连接池与水平扩展。

### Q8. 用户数据串线风险？
- **源码位置**：`tools.py:65-74`；`interview_service.py:67,99-105`
- **考察点**：权限边界。
- **必答**：`get_resume_context` 可读任意用户；session 不绑定用户；必须修。
- **继续追问**：如何在工具层做鉴权？
- **需补习**：最小权限与租户隔离。

### Q9. Prompt Injection 如何防？
- **源码位置**：`agent.py:117-121`；`loop.py:129-131`
- **考察点**：安全思维。
- **必答**：简历/知识片段/回答都是入口；措施：角色隔离、边界标记、输出校验、注入分类器。
- **继续追问**：为什么不能只靠 System Prompt？
- **需补习**：注入攻防。

### Q10. token/费用如何控制？
- **源码位置**：`llm.py`；`tools.py:81`；`loop.py:77`
- **考察点**：成本意识。
- **必答**：无 max_tokens/配额；对话=主循环+状态提取（+降级）；建议 max_tokens、配额、k clamp、小模型路由。
- **继续追问**：如何统计每用户成本？
- **需补习**：token 计量与配额。

---

# 最终交付清单

## 8.1 必须真正掌握的 10 个核心文件

1. `agent/core/loop.py` — 主循环、工具执行、异常/超时收尾。
2. `agent/interview/agent.py` — 生命周期、消息构造、降级链、落库。
3. `agent/interview/tools.py` — 5 个工具、注册裁剪、参数与返回。
4. `agent/interview/memory.py` — 状态字段、阶段推进、长期画像。
5. `agent/interview/prompts.py` — 阶段机与所有 Prompt。
6. `agent/ports.py` — 端口定义与依赖注入契约。
7. `app/adapters/agent_adapters.py` — 端口到 SQLAlchemy/LLM 的实现。
8. `app/services/interview_service.py` — SSE 会话缓存、agent 复用、重启重建。
9. `app/api/interview.py` — HTTP 入口与流式响应。
10. `app/adapters/knowledge_adapters.py` — Chroma 检索与元数据过滤。

> 次要但建议通读：`app/config.py`、`app/database.py`、`app/adapters/embedding_adapters.py`、`scripts/ingest_knowledge.py`。

## 8.2 必须手写重现的 5 个核心函数

1. `stream_tool_agent_loop`：绑定工具、流式累积、工具回灌、终止与收尾。
2. `execute_tool_call`：工具查找、异步执行、异常收敛为 JSON。
3. `InterviewAgent.chat`：消息构造、阶段裁剪、循环调用、降级、一次 `[DONE]`。
4. `InterviewSessionMemory.update_state` + `advance_phase`：提取结果 → 更新难度/薄弱点/追问/阶段。
5. `create_interview_tools`：闭包注入依赖、5 个工具、白名单裁剪。

> 加分项：`ChromaKnowledgeBase.search`（embedding → query → 过滤 → 打分）。

## 8.3 必须能画出的 3 张图

1. **整体架构图**：Client → FastAPI → Service → Agent 设计层 → Loop/Tools → Adapters → MySQL/DeepSeek/Chroma。
2. **Agent 主循环时序图**：模型 → tool_calls → 工具执行 → ToolMessage → 模型 → 最终答案。
3. **阶段状态机图**：opening → basic → deep → project → behavioral → closing，标注每阶段工具与转移条件。

> 加分项：RAG 摄入/检索流程图。

## 8.4 目前无法确认的事实

- 生产部署形态（单 worker / 多 worker / 多实例）与会话方案。
- 前端是否完整回传 `history`、是否会篡改、多标签页并发行为。
- 团队实际建表流程（`create_all` / `init_db.py` / Alembic）。
- 生产是否启用 Redis、SMTP、阿里云短信。
- 真实流量下的工具调用率、平均延迟、token 成本。
- 评分与人工评分的一致性数据。
- 知识库语料规模、更新频率、版本策略。
- 反代/网关的 SSE 超时与缓冲配置。
- 当前 pydantic 2.14.1 升级对全量接口的长期兼容性。

## 8.5 七天源码学习计划

| 天 | 目标 | 具体任务 | 产出 |
|---|---|---|---|
| Day 1 | 跑起来、看全局 | 启动后端；走通 `/start → /chat → /end`；画整体架构图 | 架构图 + 端到端链路笔记 |
| Day 2 | 吃透主循环 | 逐行读 `agent/core/loop.py`；手写伪代码；跑循环单测 | 最小循环伪代码 + 单测结果 |
| Day 3 | 工具链 | 读 `tools.py`；新增一个只读工具；验证裁剪与参数错误 | 新工具 + 测试 |
| Day 4 | 状态与记忆 | 读 `memory.py`；手动改状态验证阶段推进；排查未使用字段 | 阶段表 + 状态字段清单 |
| Day 5 | SSE 与异步 | 用 curl 观察事件；断开客户端观察落库；找出同步阻塞点 | SSE 时序图 + 风险清单 |
| Day 6 | RAG | 读摄入/检索链路；加 3 篇知识；跑 dry-run/摄入/检索；算 recall@5 | RAG 流程图 + 评测结果 |
| Day 7 | 风险与面试 | 按第六阶段表格逐项自测；模拟回答 70 题中的 20 题 | 风险修复清单 + 口述录音/笔记 |

**每日复盘三问：**
1. 今天读的代码里，哪一行是“事实”、哪一行是“推断”？
2. 如果删掉这个函数，系统会在哪一步坏掉？
3. 我能不看代码，把这个模块讲给一个没做过的人听吗？

---

> 全部分析结束。文档路径：`.doc/AI_INTERVIEW_SOURCE_ANALYSIS.md`。
> 配套 RAG 文档：`.doc/RAG_KNOWLEDGE_BASE_DESIGN.md`。
