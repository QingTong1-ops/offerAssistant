# AI 面试官 Tool-Calling Agent 设计与面试问答参考

> 本文档既描述实现，也整理成"面试答辩"可直接使用的问答口径。所有代码细节以仓库实际实现为准。

---

## 一、整体架构

### 1.1 一句话定义

本项目的 AI 面试官是一个**由服务端阶段状态机驱动的、带工具调用能力的对话 Agent**：

```
Agent = LLM + Tools + Memory(阶段状态机) + Loop(显式 tool-calling 循环)
```

- **LLM**：DeepSeek `deepseek-v4-flash`，经 OpenAI 兼容端点接入（`app/utils/llm.py`）。
- **Tools**：4 个封闭职责的工具（题库检索 / 简历上下文 / 简历出题 / 答案评分）。
- **Memory**：短期滑动窗口 + 结构化会话状态（`agent/interview/memory.py`）+ 跨面试长期画像（`UserInterviewProfile` 表）。
- **Loop**：`agent/core/loop.py` 中的显式流式循环，负责"模型 → 工具 → 回灌 → 模型"的 ReAct 推进。

### 1.2 模块分层

| 文件 | 职责 |
|---|---|
| `agent/ports.py` | 依赖倒置端口：LLM/题库/简历/画像/记录的 Protocol + `AgentDependencies` |
| `agent/interview/prompts.py` | System Prompt 模板 + `INTERVIEW_PHASES` 阶段状态机 + 子任务 Prompt |
| `agent/interview/memory.py` | 短期会话记忆（滑动窗口/时长/状态摘要）+ 长期画像数据类 |
| `agent/interview/tools.py` | 4 个 async LangChain Tool（依赖由端口注入，不碰 DB） |
| `agent/core/loop.py` | **通用** 流式 tool-calling 循环（不依赖业务状态，可单测） |
| `agent/interview/agent.py` | 编排层：生命周期（开场/对话/结束）、阶段裁剪工具、SSE 输出 |
| `app/adapters/agent_adapters.py` | 后端适配层：用 SQLAlchemy / LLM 实现 `agent/ports.py` 的各端口 |
| `app/services/interview_service.py` | 进程内会话缓存（`_active_sessions`）、装配依赖、API 层适配 |
| `app/api/interview.py` | FastAPI 路由（SSE `StreamingResponse`） |

### 1.3 代码分层：agent 设计层 vs 后端适配层

重构后按"**设计层 / 适配层**"物理拆开：`agent/` 不导入任何 `app.*`，便于单独阅读复盘与单测。

```text
offerAssistant/
├── agent/                         # ① 设计层（纯逻辑）
│   ├── ports.py                   #   端口定义（依赖倒置）
│   ├── core/loop.py               #   通用 tool-calling 循环
│   └── interview/
│       ├── prompts.py             #   提示词 + 阶段状态机
│       ├── memory.py              #   记忆与画像数据类
│       ├── tools.py               #   工具（依赖注入）
│       └── agent.py               #   面试编排（依赖注入）
├── app/
│   ├── adapters/agent_adapters.py # ② 适配层（后端实现端口）
│   ├── services/interview_service.py
│   └── ...
└── tests/test_interview_agent.py  # 注入 fake 依赖，纯内存测试
```

依赖方向：`app.adapters` → `agent.ports` ← `agent.interview`。即 **agent 不知道数据库存在**；
缓存会话切换请求级 DB session 时，只需整体替换 `agent.deps`（`AgentDependencies`），
memory 与题目去重集合等会话状态保持不变。

### 1.4 与旧实现的差异（为什么改造）

### 1.3 与旧实现的差异（为什么改造）

改造前：`chat()/generate_start()/end_interview()` 全部是**裸 LLM `astream`**；`_get_executor()`（`create_tool_calling_agent` + `AgentExecutor`）从未被调用，是死代码，4 个工具在运行时根本不执行。为掩盖"能调工具"的假象，一度把工具"写进提示词"，反而诱导模型把工具调用当文本吐给前端（`<||DSML||...>` 泄漏）。

改造后：真正接入 `bind_tools` + `astream` 的 tool-calling 循环，模型自主调用工具；对外 SSE 契约与前端零改动。

---

## 二、规划（Planning）：决定"问什么 / 是否追问 / 是否换阶段"

规划采用 **服务端阶段状态机 + 模型自主工具选择** 的双层结构：

### 2.1 服务端控阶段（宏观规划）

`INTERVIEW_PHASES` 定义 6 个阶段：

```
opening → technical_basic → technical_deep → project_experience → behavioral → closing
```

每个阶段带有 `description`、`max_rounds`、`next`，以及（可选的）`tools` 白名单：

| 阶段 | tools |
|---|---|
| opening | （无键 → 空） |
| technical_basic | `query_question_bank`, `generate_question_from_resume` |
| technical_deep | `query_question_bank`, `generate_question_from_resume`, `get_resume_context` |
| project_experience | `get_resume_context`, `generate_question_from_resume`, `score_answer` |
| behavioral | （无键 → 空） |
| closing | `score_answer` |

每轮请求，服务端读取当前 `phase`，用 `_tools_for_phase()` 裁剪本轮可用工具集，再把阶段信息（阶段名、描述、剩余轮次、难度、时长状态、已问题目、薄弱点、得分趋势）注入 System Prompt。**阶段推进**由状态提取子任务（`STATE_EXTRACTION_PROMPT`）输出的 `phase_ready_to_advance` 驱动 `memory.advance_phase()`。

> 关键点：`_tools_for_phase` 中 `allowed` 必须**显式默认 `[]`**。若无 `tools` 键的阶段默认成 `None`，工具工厂会把它解释为"返回全部工具"，导致开场阶段意外获得评分/出题能力。

### 2.2 模型自主（微观规划）

在服务端给定的工具集合内，**由模型决定**：用不用工具、用哪个、是否多步、问什么、是否追问。服务端不预先检索题目，而是把"是否查题库/是否基于简历出题"的决策权交给模型。

追问策略写在 System Prompt 中（回答模糊→追问细节，每道题最多 2 次；连续 3 轮低分→降难度；连续 3 轮高分→升难度/提前换阶段）。

### 2.3 面试常被追问

- **"为什么不让模型决定阶段切换？"** 阶段切换涉及时长、轮次、难度等全局约束，交给模型不稳定；用状态机把"不可控的全局节奏"和"可控的局部提问"解耦，工程上更鲁棒。
- **"为什么每个阶段工具不同？"** 最小权限原则：开场/行为面不需要题库与评分，缩小工具集既能降低误调用，也能减少 prompt 中工具 schema 的 token 开销。

---

## 三、工具调用（Tool Calling）

### 3.1 四个工具的职责与签名（均 async）

| 工具 | 签名 | 返回 |
|---|---|---|
| `query_question_bank` | `(topic: str, difficulty: int)` | 命中题库题 dict（含 `title/category/difficulty/answer`），未命中 `None` |
| `get_resume_context` | `(user_id_param: int | None = None)` | `{skills, projects, years_of_experience, target_position}` |
| `generate_question_from_resume` | `(resume_context, topic, difficulty, question_type="scenario", previous_questions=None)` | `{question, key_points, scoring_guide, follow_up_hints, source}` |
| `score_answer` | `(question, expected_points=None, scoring_guide=None, candidate_answer="")` | `{score, hit_points, missed_points, feedback, suggested_follow_up}` |

设计要点：

1. **去重下沉到服务端**：`query_question_bank` **不接受** `exclude_ids` 入参。模型不传 ID，去重由工具闭包持有的 `used_ids` 集合完成；命中后 `used_ids.add(id)`。这样既避免模型幻觉出不存在的 ID，也避免把内部状态暴露给模型。
2. **全异步**：删除了旧的 `run_until_complete` / `asyncio.run` 桥接——在已运行的事件循环里这么做会引发 "event loop already running" 冲突。DB 直接 `await`，工具内部的 LLM 调用由 `llm.invoke` 改为 `await llm.ainvoke`。
3. **降级内建**：出题或评分失败时工具自身返回兜底结果（`source: llm_generated_fallback` / 默认评分），不向上抛。
4. **按 `allowed` 裁剪**：`create_interview_tools(db, user_id, used_question_ids, allowed)`，`allowed=None` 全量、`[]` 空集、指定名单按白名单顺序返回。

### 3.2 `bind_tools` 如何工作

`create_interview_tools` 产出的 `BaseTool` 列表交给 `llm.bind_tools(tools)`。DeepSeek 的 OpenAI 兼容端点会把工具 schema 转成 function-calling 参数，模型据此返回**结构化 `tool_calls`**，而非文本。

### 3.3 如何避免"工具被当成文本输出"

三层防御：

1. **框架注入 + 提示词引导**：System Prompt 新增"工具使用（框架已注入）"段落，明确"通过工具调用接口调用，**不要以文本书写函数名/参数 JSON/调用标记**，工具过程不展示给候选人"。该段落**不枚举工具名与签名**，避免再次诱发模型照抄文本。
2. **结构化绑定**：`bind_tools` 让工具调用走 `tool_call_chunks` 通道，模型调用工具时该轮 `content` 为空。
3. **输出清洗兜底**：`_clean_output` 保留 DSML 标记正则截断（`_DSML_MARKER_PATTERN`），若模型仍偶发吐文本标记，则截断该标记及其后续内容。同时循环内 `saw_tool_chunk` 保护位阻止"前言+工具调用"混合轮外泄，并记 warning。

### 3.4 面试常被追问

- **"工具和直接 function call 有什么区别？"** 工具是 LangChain `@tool` 包装的函数，带 name/description/args_schema，供模型做后置选择；本质仍是 function call，只是框架统一了 schema 生成与结果回灌格式（`ToolMessage`）。
- **"工具会并发调用吗？"** 单轮多个 `tool_calls` 目前是**顺序 `await`** 执行（`for tc in tool_calls`）。若并发需注意 DB session 非线程/协程安全——同一 `AsyncSession` 不可并发复用，故顺序执行是安全的选择。

---

## 四、循环（Loop）

### 4.1 单轮消息序列

一次 `chat()` 内部的完整循环（以"先查题库、再给答案"为例）：

```
[System, *history, Human]                         ← 输入
  → AIMessage(content="", tool_calls=[query_question_bank(...)])   （第 1 次 astream，content 为空）
  → ToolMessage(content=<题目 JSON>, tool_call_id=...)             （服务端执行工具）
  → AIMessage(content="点评…下一个问题…")                          （第 2 次 astream，仅此处 content 外流）
```

累积出的 `scratchpad` 结构为 `[AIMessage(tool_calls), ToolMessage, ...]`，与原始 `messages` 拼接后作为下一轮输入。

### 4.2 `AIMessageChunk` 的合并（关键实现细节）

流式分片必须用 `+` 合并，**不能用 `.merge()`**——langchain-core 0.2.43 的 `AIMessageChunk` 没有 `merge()` 方法。`+` 会按 `index` 拼接 args 字符串并自动解析出结构化 `tool_calls`：

```python
agg = chunk if agg is None else agg + chunk
```

实测：`{"topic":` + `"Redis"}` → `{'topic': 'Redis'}`。

### 4.3 终止条件

- 某轮累积结果 `agg.tool_calls` 为空 → 该轮即最终答案，`return`；
- `agg is None`（空流）→ `return`；
- 达到 `max_steps`（默认 6）或 `timeout_s`（默认 90s）→ 落到收尾分支。

### 4.4 步数 / 超时耗尽

耗尽后**解绑工具**（改用裸 `llm`，不带 tools）+ 追加 HumanMessage 提示"不要再调用任何工具，直接给文本答案"，再 `astream` 一次收尾，保证始终有输出。

### 4.5 异常降级链

```
工具异常        → execute_tool_call 捕获 → {"error": ...} 回灌 → 循环继续
未知工具        → execute_tool_call 返回 {"error":"未知工具: ..."} → 循环继续
循环整轮异常    → chat() try/except → 若 full_response 为空 → 走 _fallback_chat
_fallback_chat  → 服务端预取参考题注入 prompt + 裸 LLM ainvoke（不绑工具）
```

即任一层失败都不会导致"前端收到空回复"。

---

## 五、流式与对外契约

### 5.1 为什么"只流式最终答案"

模型决定调用工具的轮次，`content` 为空（工具调用只走 `tool_call_chunks`）。因此"只 yield `chunk.content`"天然等价于"只流式最终答案"，不需要额外状态判断。工具调用的中间过程对前端完全不可见。

### 5.2 SSE 契约（保持不变，前端零改动）

```
data: {"token": "…"}\n\n     ← 逐 token
data: [DONE]\n\n             ← 流结束（每流恰一次）
```

`/start` 流首条额外携带 session：

```
data: {"token": "", "session_id": "ab12cd34"}\n\n   ← 8 位 session_id
```

### 5.3 本轮修复的契约缺陷

1. **双 `[DONE]`**：原 `chat()` 在状态提取前后各发一次 `[DONE]`，前端会收到两个结束事件。改为每流仅一次，`_extract_and_update_state` 移到 `[DONE]` 之后异步执行。
2. **`end_interview` 落库竞态**：原实现先 `[DONE]` 再 `_save_record` / `_update_profile_from_report`，前端收到 DONE 跳转时记录可能尚未写入。改为**先落库再发 `[DONE]`**。
3. **缓存 agent 的 db session**：`_active_sessions` 缓存的 agent 持有的是 `/start` 请求的 session，该请求结束后 session 已关闭。改为在 `chat()` / `end_interview()` 命中缓存时执行 `agent.db = self.db`，重绑到当前请求的活动 session。

---

## 六、测试

### 6.1 单元测试（`tests/test_interview_agent.py`）

核心是 `ScriptedChatModel`：脚本化 fake，`bind_tools` 返回自身、`astream` 按脚本逐段 yield `AIMessageChunk`、`ainvoke` 返回占位文本；配合记录调用的 fake 工具。不触网、不需真实 LLM。

覆盖用例：

| 用例 | 验证点 |
|---|---|
| 直接最终答案 | 无工具等价纯 chat，不调用 `bind_tools` |
| 工具后答案 | 工具被执行一次，仅最终答案外流；第 2 轮消息含 `ToolMessage` |
| 单轮多工具 | 一条 AI 消息内多个 `tool_call_chunks`，全部执行 |
| 工具异常 | 收敛为 error 串回灌，循环继续 |
| 未知工具 | 返回"未知工具"错误，不中断 |
| 最大步数 | 解绑工具 + 追加收尾提示，仍产出文本 |
| 空流 | 不输出任何 token |
| 工具裁剪 | `None` 全量 / `[]` 空 / 白名单按序 |
| `_tools_for_phase` | opening/behavioral 裁剪为空（防"默认全部"回归） |
| SSE 契约 | 行格式、token 事件键受控、恰一次 `[DONE]`、`/start` 首条 8 位 session_id |

### 6.2 集成测试

真实 LLM 的端到端用例以 `@pytest.mark.skip` 标注，避免 CI 依赖外部服务。手动验证时去掉 skip 即可。

### 6.3 状态隔离

autouse fixture 在用例前后清理 `app.services.interview_service._active_sessions`，防止进程内会话缓存串味（这是本模块最容易踩的测试污染点）。

### 6.4 面试常被追问

- **"怎么保证 SSE 只发一次 DONE？"** 断言 `events.count("[DONE]") == 1` 且位于尾部；同时修掉了源码中的双 DONE。
- **"工具真的被调了吗，还是被 mock 掩盖了？"** fake 工具会往 `record` 列表写入调用参数，测试断言 `record == [{"text": "hi"}]`，即真实走了 `tool.ainvoke`。

---

## 七、可能被追问的深水区

### 7.1 并发与 session 生命周期

- `_active_sessions` 是**进程内**字典（重启即丢），带 `_MAX_SESSIONS=500` 的 GC 兜底，前端持 `history` 可在丢失时重建。
- 多请求并发命中同一 session 时，`agent.db` 会被后到的请求改写。当前业务下同一用户串行问答，风险可接受；若要严格隔离，应改为把 `db` 作为 `chat()` 参数传入而非存于 agent 实例。
- 工具顺序 `await` 而非 `asyncio.gather`，正是为了不复用同一 `AsyncSession` 并发访问（其非并发安全）。

### 7.2 去重为什么放服务端

把 `used_ids` 交给闭包而非模型，保证去重状态**跨轮次、跨工具调用**可靠累积，且不依赖模型是否记得传 ID。代价是工具集需与本场面试的 `_used_question_ids` 共享同一集合引用（`create_interview_tools` 接收外部集合）。

### 7.3 为什么不用 LangGraph / AgentExecutor

- `AgentExecutor` 的流式是"中间步骤事件流"，要得到"只输出最终答案"的对外契约需要额外过滤，且其 `invoke` 语义与本项目的 `AsyncGenerator` SSE 契约不契合。
- LangGraph 能力更强（可持久化图状态、human-in-the-loop、checkpoint），但引入新依赖与更高抽象成本；本场景循环结构简单（6 步上限、无分支图），显式循环 60 行即可覆盖，**可读性与可测性更优**。
- 结论：当前规模下"显式循环"是更小的复杂度；若未来需要中断恢复、多 Agent 协作、可视化轨迹，再迁 LangGraph，届时 `agent_loop.py` 的输入输出契约可保持不变，替换成本可控。

### 7.4 可观测性

- 工具异常/未知工具以 `logger.warning` 记录；
- 工具轮出现文本前言以 warning 记录并阻断外泄；
- 循环超时以 warning 记录并转入收尾。
- 建议后续补充：每轮 `tool_calls` 名称与耗时的结构化日志/埋点，用于评估"题库调用率"（对应风险项：若调用率过低，需调提示词）。

### 7.5 已知风险与回退

| 风险 | 缓解 |
|---|---|
| 模型偶发不产生 `tool_calls` | 降级路径（裸 LLM + 预取参考题）保证始终有输出 |
| 工具轮"前言 + 调用"混合 | `saw_tool_chunk` 阻断外泄 + warning |
| 题库调用率过低 | 调提示词或恢复服务端预取 |
| 改造引入回归 | 改动集中在 `agent/*`，`git revert` 即可；前端无需回退 |

---

## 八、验证清单

1. 单元测试：`python -m pytest tests/test_interview_agent.py -v`（无需真实 LLM）。
2. 导入自检：`python -c "import app; from agent.interview.agent import InterviewAgent"`（确认无残留死代码导入）。
3. 真实链路（重启后端，`DEBUG=false` 不热重载）：
   - `POST /api/interview/start` → 首条含 8 位 session_id，结尾一次 `[DONE]`；
   - `POST /api/interview/chat`（进入 `technical_basic`）→ 日志中可见工具被调用，前端仅收到最终 token，无 DSML 文本，每流仅一次 `[DONE]`；
   - 前端走通"开始 → 多轮问答 → 结束面试"，报告生成、记录落库正常。
4. 回归：`python -m pytest tests/test_interview.py -v`（API 层既有用例；注意其中依赖 auth `_fallback_store` 的用例为环境相关既有问题）。
