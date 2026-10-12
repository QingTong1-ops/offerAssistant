# Offer指南针（Offer Compass）— 后端项目介绍与面试准备手册

> 面向：简历展示 & 面试准备
> 说明：本文档基于对仓库全部代码、Git 历史、技术设计文档的深入分析整理而成。用于帮助把该项目讲清楚、讲出亮点、经得起追问。

---

## 一、项目一句话概述

**Offer指南针是一款面向应届校招生的 AI 求职辅助平台**，后端提供「求职门槛透明化 → 五维自诊 → AI 差距分析 → 个性化学习路径 → 题库训练 → 面试答题训练 → AI 模拟面试 → 简历优化 → 数据看板」的完整求职闭环，并配套社区交流与用户反馈系统、独立管理后台。

- **项目性质**：4 人协作的课程/毕设级全栈项目（本文档聚焦后端）
- **后端代码规模**：约 1.2 万行 Python（85 个文件），单测约 5400 行、277 个用例
- **Git 提交**：98 个 commit，使用 Gerrit 代码评审流程（`refs/for/` 推送 + Change-Id 追踪）
- **运行环境**：Python 3.12 + MySQL 8.0 + DeepSeek LLM

---

## 二、技术栈

| 层次 | 技术 | 用途说明 |
|------|------|---------|
| Web 框架 | **FastAPI 0.111（async）** | 高性能异步框架，自动生成 OpenAPI 文档，原生支持 SSE |
| ORM | **SQLAlchemy 2.0（async） + asyncmy** | 异步 ORM，`async_sessionmaker` 会话管理，关系加载用 `selectinload` |
| 数据库迁移 | **Alembic** | 迁移脚本 + `init_db.py` 幂等建表 |
| 数据库 | MySQL 8.0 | 主存储（25 张表） |
| 认证 | **python-jose（JWT HS256）+ bcrypt** | 用户/管理员双体系无状态 JWT |
| LLM 框架 | **LangChain + DeepSeek API** | 封装全部 AI 调用，支持流式/非流式 |
| Agent | **LangChain `create_tool_calling_agent`** | 面试官 Agent 的工具调用架构 |
| 验证码 | **Redis（异步）优先 + 内存兜底** | 5 分钟有效、一次性消费 |
| 邮件 | **aiosmtplib（SMTP/STARTTLS）** | HTML 验证码邮件 |
| PDF | **pypdf（解析） + reportlab（导出）** | 简历解析、面试报告/简历导出 |
| 测试 | **pytest + pytest-asyncio + httpx ASGITransport** | 异步 API 集成测试，连真实 MySQL |
| 部署/进程 | **uvicorn** | 启动入口 |

> 依赖亮点：`redis[hiredis]`、`langchain-openai`、`alibabacloud_dysmsapi20170525`（短信，后续弃用改邮件）。

---

## 三、系统架构与分层设计

### 3.1 分层架构（核心纪律）

```
main.py                    启动入口，只调 uvicorn.run()
   ↓
app/api/*.py              路由层：参数提取 → 调 service → 返回响应（不写业务逻辑）
   ↓
app/services/*.py         业务层：所有领域逻辑（构造器接收 AsyncSession）
   ↓
app/models/*.py           ORM 数据层（只定义表结构，不写业务方法）
app/schemas/*.py          Pydantic v2 请求/响应 Schema
app/agents/*.py           面试 Agent 层（prompt / 记忆 / 工具 / 编排）
app/utils/*.py            工具层（LLM 工厂、PDF、脱敏、验证码、邮件）
app/config.py / database.py / security.py   配置 / DB 连接 / 认证安全
```

- **路由层不写业务逻辑**，Service 层不接触 HTTP，Model 层不写业务方法
- 业务异常统一抛 `ServiceException(code, message)`，路由层捕获转为 `ApiResponse`
- 认证通过 `Depends(get_current_user)` / `Depends(get_current_admin)` 依赖注入
- 数据库会话通过 `Depends(get_db)` 注入，每请求一个 async session

### 3.2 统一响应协议

```json
{ "code": 0, "message": "ok", "data": {...} }          // 成功
{ "code": 40001, "message": "手机号已注册", "data": null } // 业务错误
```

错误码分区：`400xx` 参数错误 / `401xx` 认证错误 / `403xx` 权限 / `404xx` 资源不存在 / `500xx` 服务端。

### 3.3 路由注册

`app/api/__init__.py` 汇总 18 个 router，`create_app()` 统一挂载 `/api` 前缀，并注册 CORS、静态文件、请求日志中间件、启动自动建表。

---

## 四、数据库设计（核心表）

```
users ──1:N── user_profiles          用户 + 档案（学历/学校/目标岗位等）
users ──1:N── diagnosis_records ──1:N── diagnosis_details   自诊报告与五维明细
users ──1:N── learning_paths ──1:N── path_tasks            学习路径与周任务
learning_resources（独立资源库）
users ──1:N── user_answers / wrong_questions               答题记录 + 错题本
questions（独立题库，管理员维护）
users ──1:N── interview_records ──1:N── interview_messages 面试记录与对话
users ──1:N── user_interview_profiles                      跨面试长期画像（新增）
interview_frameworks（STAR/DPPS 框架）
users ──1:N── resume_drafts ──1:N── resume_sections        简历草稿与段落（含 STAR 字段）
users ──1:N── posts ──1:N── comments / post_likes          社区帖子/嵌套评论/点赞
users ──1:N── feedbacks                                    用户反馈
growth_metrics                                            能力成长指标
job_requirements                                         岗位门槛库
admins                                                   管理员
```

关键设计点：
- **简历段落表**内置 `star_s/star_t/star_a/star_r` 四个字段，支撑 STAR 引导与润色
- **InterviewRecord** 冗余了五维评分字段（tech_depth/logic/breadth/adaptability/granularity）+ `report_json` 全量 JSON，历史查询零解析开销
- 帖子/评论/题目/门槛库均为**软删除**（`is_deleted` / `is_active`），便于审计与恢复
- 评论表自关联 `parent_id` 支持无限级嵌套回复

---

## 五、业务模块详解

### 5.1 认证模块（/api/auth）

- 端点：`register` / `login` / `login-by-code` / `send-code` / `refresh`
- 注册走**邮箱验证码**（bcrypt 加密存储），支持手机号/邮箱双账号登录
- **验证码 Redis 优先 + 内存兜底**：`app/utils/code_store.py`，`setex` 5 分钟过期，校验后即删（一次性消费）；无 Redis 时降级到进程内 dict，保证开发/演示环境可用
- 邮箱格式/手机号格式正则校验、重复注册拦截、账号禁用拦截

### 5.2 用户模块（/api/user）

- 个人档案 CRUD、**脱敏接口**（手机号 `138****5678`、邮箱 `a***@b.com`、姓名 `张*`）
- 头像上传（按用户 ID 存储、每用户单文件）+ 静态文件服务
- **绑定/换绑手机号、邮箱**：验证码均发至邮箱，防止被滥用

### 5.3 岗位门槛库（/api/job-requirements）

- 管理员维护的校招门槛数据（方向 × 企业梯度 × 岗位 × 学历/技能/经验/加分项）
- 提供筛选（direction/tier）、详情、Admin CRUD
- 配套爬虫脚本：`seed_job_requirements.py`（牛客/招聘官网/内置 30+ 条兜底）、`scrape_jobs.py`（BOSS 直聘 API）

### 5.4 自诊模块（/api/diagnosis）⭐

- **五维自评模型**：计算机基础 / 编程能力 / 项目经验 / 系统架构 / 软技能，各子维度 1-10 分自评
- **加权综合得分**：维度权重（编程 0.30 / 项目 0.25 / 架构 0.20 / 基础 0.15 / 软技能 0.10），`min(user/target, 1) × weight` 求和，未填维度按目标分一半补缺
- **目标分基准**：按企业梯度取默认（大厂 7-8、中厂 5-7、小厂 3-5），并与门槛库数据匹配
- **AI 深度差距分析**：组装用户画像 + 岗位门槛 + 自评数据 → LLM 返回 gap_analysis / improvement_plan / suggested_weeks / 可改变与不可改变项
- **认知校准**：用户确认阅读报告后在 `report_json` 打标
- **健壮性**：AI 调用失败时 `_fallback_analysis()` 用规则生成改进计划与周数估算，保证功能不挂

### 5.5 路径规划（/api/learning-paths）⭐

- 基于诊断报告 **AI 生成主路径 + 2~3 条备选路径**（降级求职 / 考研深造 / 考编国企 / 自由职业）
- 每条路径自动拆分为**周任务**（3-5 个/周，LLM 输出强 JSON 约束）
- **路径覆盖策略**：生成新路径时自动停用同类型旧路径（`is_active=False`），避免重复累积
- 任务完成标记、路径软删除、AI 个性化学习资源推荐（按薄弱维度选资源，免费优先）
- AI 失败时返回 4 周标准路径兜底，资源推荐失败降级为关键词匹配

### 5.6 题库练习（/api/questions）

- 多条件筛选 + 关键词搜索 + 分页；支持「只看未做过的题」
- **自动批改**：选择题精确比对；**实操题走 LLM 智能评分**（对比参考答案判定正确性与比例给分）
- **错题本**：答错自动入错题本，记录总尝试次数；重做答对标记 `is_mastered`（掌握）
- Admin CRUD + 软删除

### 5.7 面试答题训练（/api/mock-answer）

- 答题框架（STAR / DPPS 等）管理，框架步骤存 JSON
- **AI 评估框架完整度**：0-100 分 + 缺失环节 + 优化建议 + 优化后完整回答示例
- AI 按框架出题；评估记录持久化，提供历史列表与**表达完整度成长曲线**（按天聚合平均分）

### 5.8 AI 面试（/api/interview）⭐⭐ 项目最大亮点，见第六节

### 5.9 简历优化（/api/resume）⭐

- 简历草稿管理（多版本 V1.0/V2.0...），段落 CRUD（`section_id=0` 即新建段落，方便前端动态添加）
- **AI 润色**：按强动词开头 + 量化成果 + 技术深度的原则重写，若用户已填 STAR 信息则整合为连贯描述
- **AI 风险检测**：识别数据夸大 / 职责夸大 / 技术不实 / 逻辑矛盾 / 敏感信息，输出 `high/medium/low` 级风险项与修改建议，检测结果回写段落
- **PDF 导出**：reportlab + SimHei 中文字体，STAR 字段优先渲染
- 草稿删除支持级联删除段落

### 5.10 数据看板（/api/dashboard）

- **成长曲线**：GrowthMetric 按类型聚合近 N 天数据点
- **训练统计**：总题数 / 答对去重数 / 本周完成数 / 完成率 / 模拟面试次数 / 简历完成状态
- **路径进度**：计算当前所在周（按周任务整周完成推进）

### 5.11 管理后台（/api/admin）

- 管理员独立 JWT（`role` 声明），`get_current_admin` 鉴权
- 用户统计（总数 / 今日活跃 / 本周新增）、用户列表（分页 + 关键词搜索）、平台总览面板、学期批量更新

### 5.12 社区系统（/api/community）⭐

- 帖子分类管理、发帖（标题/正文/多图 JSON）、编辑、软删除
- **热度排序算法**：`(点赞×2 + 评论数) / (发布小时数 + 2)^1.5`，置顶优先
- **嵌套评论**：`parent_id` 自关联，平铺返回、前端重建树；评论数原子自增
- **点赞 toggle**：唯一约束防重复，like_count 同步增减
- 帖子列表/详情自动带当前用户 `is_liked` 状态；管理员可置顶/精华/强制删除（记录原因）

### 5.13 反馈系统（/api/feedback）

- 用户提交反馈（bug/feature/experience/other），可附图、App 版本、设备信息
- 状态机：pending → reviewing → resolved/declined/duplicate
- 管理员回复（自动改状态）、统计面板（各状态/类型数量）

---

## 六、AI 面试 Agent 架构深度解析 ⭐⭐⭐

这是本项目最具技术深度的部分，也是简历和面试中最值得展开的亮点。

### 6.1 整体设计

```
InterviewService（会话管理）
   └─ InterviewAgent（Agent 核心编排）
        ├─ InterviewSessionMemory（短期记忆：滑动窗口 + 结构化状态）
        ├─ INTERVIEW_PHASES（阶段状态机）
        ├─ SYSTEM_PROMPT_TEMPLATE（每轮动态构建 system prompt）
        ├─ 4 个 LangChain Tools
        └─ UserInterviewProfile（长期画像，跨面试复用）
```

面试流程：`generate_start（开场）→ chat（多轮对话）→ end_interview（报告）`，全部 **SSE 逐 token 流式**返回，前端实时渲染。

### 6.2 面试阶段状态机

```
opening(自我介绍) → technical_basic(基础技术) → technical_deep(深度追问)
  → project_experience(项目深挖) → behavioral(行为面 STAR) → closing(收尾)
```

每阶段配置 `max_rounds`（2/3/4/3/2/1）、`next`、可用工具。轮次用尽或质量稳定自动切换阶段。

### 6.3 短期记忆（InterviewSessionMemory）

- **滑动窗口**：保留最近 8 轮完整对话（`max_window_size*2` 条消息），控制 token 消耗，不引入向量库
- **结构化状态摘要**（每轮由 LLM 异步抽取后更新，注入下一轮 system prompt）：
  - `asked_questions` 已问题目（防重复）
  - `weak_points` 已识别薄弱点（去重累积）
  - `difficulty_level` 动态难度 1-5（高/低分自适应升降）
  - `answer_scores` 最近 10 次评分、`score_trend` 得分趋势
  - `current_phase` / 各阶段轮次计数 / 追问次数
- **时长控制**：记录面试开始时间，≥18 分钟触发收尾不再提问（20 分钟总时长设计）

### 6.4 长期画像（UserInterviewProfile）

- 跨面试持久化：累计面试次数、平均得分、**优势/薄弱领域**（LLM 从报告提取）、历史概括、最近面试时间
- 每次结束面试后 `update_from_interview()` 增量更新（滚动平均、合并去重、截断前 8 项）
- 下一场面试开场即加载画像注入 system prompt，实现**「面试官记住你上次的弱项」**的个性化体验

### 6.5 四个 Agent 工具（LangChain tool-calling）

| 工具 | 作用 | 亮点 |
|------|------|------|
| `query_question_bank` | 从题库查匹配面试题 | 方向/难度映射（1-5→easy/medium/hard）+ 逐层降级（精确 category → 模糊匹配 → 首条兜底） |
| `generate_question_from_resume` | 基于简历 LLM 即时出题 | 强 JSON 约束出题（question/key_points/scoring_guide/follow_up_hints），失败降级返回基础题 |
| `get_resume_context` | 读取用户完整简历上下文 | 解析最新草稿段落，自动提取技能栈、项目亮点（量化词）、经验年限 |
| `score_answer` | 评估回答质量 | 命中/遗漏要点 + 反馈 + 追问建议，失败降级默认 5 分 |

Agent 通过 `create_tool_calling_agent` + `AgentExecutor` 编排，`max_iterations=8`，`handle_parsing_errors=True`。

### 6.6 动态 Prompt 构建

每轮对话都根据**最新记忆状态**重新构建 system prompt（阶段、剩余轮次、难度、时长状态、已问题目、薄弱点、得分趋势、简历摘要、长期画像），而非静态模板 —— 这是让面试「有记忆、有节奏」的关键。

### 6.7 状态抽取与报告生成

- **每轮异步抽取**：本轮结束后用低温 LLM 从对话中提取 `question_topic / quality_level / new_weak_points / difficulty_adjustment / follow_up_needed / phase_ready_to_advance`，不阻塞响应
- **结束报告**：把完整对话交给 LLM，产出结构化 JSON：`overallScore(0-100) / rating / techDepth / logic / breadth / adaptability / granularity / summary / strengths / weaknesses / suggestions / keywords(hit) / questionCount`
- 报告 JSON 经正则健壮解析（剥 markdown 代码块、取首个 `{...}`），持久化到 `interview_records`，五维评分拆列存储
- 报告同步回写长期画像，形成「面试 → 画像 → 个性化 → 再面试」的闭环

### 6.8 会话管理与健壮性

- `_active_sessions` 进程内字典保存 Agent 实例，超 500 个触发 GC 保留最新一半
- `session_id` 首条 SSE 返回，后续请求回传以保持会话连续性
- **服务重启/丢会话兜底**：从 history 重建记忆（按对话轮数推断当前阶段），保证体验不断
- **LLM 全链路降级**：流式失败 → 轻量收尾/普通对话兜底；报告失败不影响历史保存

---

## 七、技术亮点与难点（简历 STAR 素材）

### 可提炼的技术亮点

1. **LangChain Agent 驱动的多阶段 AI 面试官**
   - 用 tool-calling Agent 实现「面试官可调工具」：题库查询、简历出题、答案评分、简历上下文
   - 双重记忆（短期滑动窗口 + 长期用户画像），实现跨场次的个性化追问
   - 动态难度调节（1-5）、阶段状态机、20 分钟时长自动收尾

2. **全链路 SSE 真流式输出**
   - `llm.astream()` 逐 token 推送 `data: {"token": "..."}\n\n`，`data: [DONE]` 收尾，前端实时渲染打字机效果

3. **分层解耦 + 统一响应协议**
   - 严格 api/service/model/schema 四层分离，统一 `ApiResponse{code,message,data}` 与错误码分区，18 个 router 一键注册

4. **AI 调用的大规模降级策略**
   - 诊断、路径生成、资源推荐、题目生成、评分、报告生成全部有规则兜底，保证核心功能在 LLM 抖动时仍可用（可用性设计意识）

5. **异步全栈**
   - SQLAlchemy 2.0 async + asyncmy + FastAPI async 全链路，SSE 异步生成器；重 IO 的 LLM 调用用 `asyncio.to_thread` 包裹

6. **验证码基础设施**
   - Redis 优先 + 内存兜底的双实现，支持多进程部署与自动过期

7. **数据隐私与安全**
   - bcrypt 密码哈希、JWT 无状态认证、用户/管理员双体系、手机号/邮箱/姓名脱敏接口、.env.secret 敏感配置隔离

8. **工程化**
   - 277 个 pytest 用例（异步 ASGITransport 连真实 MySQL 集成测试）
   - Gerrit 代码评审 + Change-Id 追踪、种子数据脚本、Postman 全接口集合

### 典型难点与解决思路（面试讲「踩坑」）

| 难点 | 解决思路 |
|------|---------|
| LLM 返回 JSON 不稳定 | 正则剥 markdown 代码块 + 取首个 `{...}` 健壮解析，解析失败用降级数据 |
| AI 面试「问重复题、没深度」 | 引入 `asked_questions` 去重 + 每轮状态抽取 + 动态难度调整 |
| 面试长对话 token 爆炸 | 滑动窗口只保留最近 8 轮，历史靠结构化摘要压缩传递 |
| 会话中断/服务重启丢状态 | session_id + `_rebuild_memory_from_history` 从历史重建阶段 |
| 异步下 SQLAlchemy 惰性加载异常（MissingGreenlet） | 响应前用 `selectinload` 预加载关系 / 先 `model_dump` 快照再 commit |
| 删除面试记录外键级联异常 | 加 `cascade delete-orphan`（见 git 历史 8b74452） |
| 注册手机号验证码校验失败 | 统一验证码以邮箱为 key 存储校验（见 fix/register-phone-code 分支） |
| 实操作题无法机器判分 | 引入 LLM 智能评分（对比参考答案按比例给分） |

---

## 八、简历措辞示例（可复制修改）

> 以下是可直接进简历 STAR 的写法，按你实际负责的模块挑选组合。

### 示例 1：简历「项目经历」写法（后端）

**Offer指南针 · AI 求职辅助平台后端**（FastAPI + SQLAlchemy 2.0 + MySQL + LangChain/DeepSeek）
- 负责 4 人团队后端核心开发，搭建 FastAPI 异步分层架构（api/service/model/schema 四层），实现 18 个路由下的 60+ 个 RESTful 端点与统一响应协议，覆盖认证/自诊/路径规划/题库/面试/简历/社区/反馈/管理后台等 13 大业务模块。
- **设计并实现基于 LangChain Agent 的多阶段 AI 面试官**：通过 tool-calling Agent 集成题库查询、简历出题、答案评分、简历上下文 4 个工具；以「短期滑动窗口 + 长期用户画像」双重记忆驱动动态难度与个性化追问，配合 SSE 逐 token 流式输出，实现 20 分钟真实感模拟面试与结构化评估报告。
- 构建五维自诊与 AI 差距分析引擎：按维度权重（编程 0.30/项目 0.25/架构 0.20…）加权计算综合匹配度，结合岗位门槛库与 LLM 生成改进计划，AI 失败时规则兜底保证可用。
- 全链路 AI 降级与健壮性：LLM JSON 输出健壮解析、会话中断记忆重建、Redis+内存双实现验证码；编写 277 个 pytest 异步集成测试，覆盖 11 个模块。
- 走 Gerrit 代码评审 + Change-Id 流程，98 个 commit 渐进式交付。

### 示例 2：面试 1 分钟自我介绍（项目部分）

> 我参与开发了一个面向校招生的 AI 求职辅助平台「Offer指南针」，后端基于 FastAPI 和异步 SQLAlchemy，接入 DeepSeek 大模型。我主要负责 XXX 模块（按自己负责的填）。其中最有挑战也最自豪的是 AI 模拟面试模块：我用 LangChain 的 Agent 框架实现了一个多阶段、会调工具的 AI 面试官——它能从题库找题、能根据你的简历出题、能给你的回答评分，并通过短期记忆和跨场次的用户画像做到动态难度和个性化追问。整个面试过程是 SSE 流式的，用户能实时看到面试官逐字输出。为了保证稳定，我给所有 AI 调用都做了规则降级，还写了 277 个单测。这个项目让我在异步编程、Prompt 工程、Agent 设计和工程化方面都有了不少实践。

### 示例 3：技术关键词提炼（用于简历技能栏）

`FastAPI` `SQLAlchemy 2.0 异步` `MySQL` `LangChain` `DeepSeek` `Agent` `SSE 流式` `JWT` `bcrypt` `Redis` `pytest` `pydantic v2` `RESTful API` `Gerrit 代码评审`

---

## 九、面试高频问题与答题参考

### Q1：这个项目你最大的技术挑战是什么？
**答题方向**：AI 面试 Agent 的记忆与个性化。难点在于三件事——(1) 面试要像真人一样记住问过什么、不重复、随水平调整难度；(2) 长对话不能爆 token；(3) 中断后状态要能恢复。解决方案：短期用滑动窗口 + 每轮 LLM 结构化状态抽取（问题/弱项/难度/轮次）压缩进下一轮 system prompt；长期落一张 `user_interview_profiles` 表做跨场次画像；会话挂掉用 history 反推阶段重建。**（建议配合讲一个具体代码位置）**

### Q2：为什么用 Agent 而不用普通 Chain / 多段 Prompt？
**答题方向**：普通链式调用无法在「面试官」这个场景里动态决策（这轮该出题还是评分？题库没有就现出？）。Agent 让模型自己 decide 调哪个工具、调几次，面试官的行为更接近真实。同时给出反面认知：Agent 更贵更慢、更不可控，所以开场白、状态抽取、报告这些**不需要工具的分支我刻意走轻量直连 LLM**，只有需要外部能力的对话轮才走 Agent —— 体现成本与可控性权衡。

### Q3：LLM 输出 JSON 不稳定怎么办？
**答题方向**：三层保险。(1) Prompt 强约束「只输出 JSON」+ 给示例 schema；(2) 代码层健壮解析——剥掉 ```json 代码块、正则取首个 `{...}`；(3) 解析失败降级到默认数据/规则兜底，且**把失败信息打日志**便于观测。可补充：实操题评分用 `removeprefix("```json")` 处理。

### Q4：SSE 流式是怎么实现的？
**答题方向**：FastAPI 返回 `StreamingResponse(media_type="text/event-stream")`，内部用 `async for chunk in llm.astream(messages)` 逐 token `yield f"data: {json.dumps({'token': ...})}\n\n"`，结束发 `data: [DONE]\n\n`。关键点：async 生成器、不能阻塞事件循环、前端用 EventSource/fetch 流式读。

### Q5：异步 ORM 有遇到过坑吗？
**答题方向**：有。AsyncSession 默认惰性加载在事件循环里访问会抛 `MissingGreenlet`。解决：查询时显式 `selectinload`/`joinedload` 预加载关系；在 `commit()` 之前先把 ORM 字段 `model_dump` 成快照再返回（社区 get_post_detail 就是这写法）。顺带讲外键级联删除：删除面试记录要配 `cascade="all, delete-orphan"`。

### Q6：怎么保证 AI 挂了功能还能用？
**答题方向**：核心 AI 能力全部有「规则兜底」：诊断 → `_fallback_analysis` 按差距自动生成建议与周数；路径 → 4 周标准路径；出题 → 基础模板题；评分 → 默认分；报告 → 保存原文。把 LLM 当作「尽力而为的增强层」，保证演示不挂。

### Q7：数据库表设计上有哪些考虑？
**答题方向**：可以从「软删除」「冗余评分列」「简历段落带 STAR 字段」「评论自关联支持嵌套」「点赞唯一约束」几个点展开，讲清楚每个设计解决了什么问题。

### Q8：项目里怎么协作/怎么保证代码质量？
**答题方向**：Gerrit 评审流（refs/for 推送、Change-Id、+2 合入）、四人分模块并行、277 个集成测试、Postman 全接口集合、种子数据脚本、环境配置拆分（.env/.env.secret/.env.local）。

### Q9：如果让你重构，最想改什么？
**答题方向**（诚实 + 有思考）：
- 面试会话目前存进程内内存，多实例部署会断，应迁 Redis/数据库
- 大量 LLM 调用是同步 `invoke` 包 `asyncio.to_thread`，可统一异步化
- Agent 每次对话重建 system prompt 但 executor 懒缓存，可进一步做 Prompt 缓存
- MockAnswer 历史接入持久化查询（设计文档标注的 P2 剩余项）
- 头像/静态资源本地存储，生产应换对象存储

### Q10：介绍下项目里某个模块的数据流
（选一个你最熟的模块，把「前端调用 → 路由 → service → AI/DB → 响应」完整讲一遍，例如 AI 面试一轮对话的完整链路。）

---

## 十、项目演进历程（Git 历史时间线）

```
初始：项目初始化 → 技术架构设计文档 → 四人分工方案
基础：18 张表建模 + 种子脚本 → 后端框架重构 → AI 面试模块迁移 → 55 个 API 的 Postman 集合
认证/用户：注册/登录/验证码/Token 刷新 + 单测 → 个人中心 → 头像上传（按用户ID存储）
核心业务：自诊 + 门槛库 → 路径规划(AI) → 题库(AI 实操评分) → 答题训练
AI 面试 v1：简历解析 + SSE 流式对话 + 报告生成 + PDF 导出 → 修复三项关键缺陷
AI 面试 v2：Agent 架构升级（工具 + 双重记忆 + 阶段状态机）→ 时长控制 + 自我介绍流程
简历优化：STAR 引导 + AI 润色 + 风险检测 + 草稿 CRUD → 草稿删除级联
看板/后台：数据看板 + 管理后台 + 4 模块单测（63 用例）
社区/反馈：完整业务逻辑 + 管理端 + 发帖/反馈次数限制移除
收尾：五大模块问题修复 → 面试题生成/个人发帖/反馈删除 → 学习路径/社区/反馈测试更新
当前分支：fix/register-phone-code（注册手机号验证码校验修复）
```

---

## 十一、项目结构速览（面试画图参考）

```
backend/offerAssistant/
├── main.py / init_db.py / alembic.ini        # 启动 & 迁移 & 建表
├── scripts/                                  # 门槛库种子/爬虫
├── tests/                                    # 277 个异步集成测试
└── app/
    ├── config.py / database.py / security.py # 配置 / 异步引擎 / JWT+bcrypt
    ├── api/                                  # 18 个 router（含 admin 变体）+ deps
    ├── agents/                               # interview_agent / memory / prompts / tools
    ├── services/                             # 13 个业务 Service
    ├── models/                               # 13 个 ORM Model 文件（25 张表）
    ├── schemas/                              # 13 个 Pydantic Schema
    └── utils/                                # llm / pdf / mask / code_store / email / sms
```

---

## 十二、写在最后（简历调整建议）

1. **按「负责模块」裁剪**：本文档覆盖全部模块，简历上只保留你**亲手实现**的部分，并准备 2-3 个「我能讲深」的模块（推荐：AI 面试 Agent、自诊引擎、任一 AI 降级链路）。
2. **量化优先**：把「做了面试模块」改成「设计并实现 4 工具 6 阶段 Agent 面试官，支持 20 分钟 SSE 流式面试与结构化报告」。
3. **突出工程化**：277 测试用例 / 18 个路由 / 98 commits / Gerrit 评审，这些都是面试官看重但与 AI 无关的「基本功」证据。
4. **准备 Demo**：面试时能现场跑起服务演示 AI 面试流程，效果远好于纯口述。
5. **对技术方向诚实**：遇到追问可参考「Q9 重构方向」坦诚回答项目已知短板，体现工程判断力。
