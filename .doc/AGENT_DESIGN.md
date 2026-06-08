# AI 面试官 Agent 设计方案

> 版本：v1.0  
> 日期：2026-06-08  
> 状态：设计阶段

---

## 1. 背景与动机

### 1.1 现状

项目已对接 DeepSeek LLM（通过 LangChain），AI 面试功能当前为简单的单轮问答模式。模型 API 本身已经过面试相关数据的投喂训练，且项目规模较小，不具备搭建专门知识库（如 Java 专业知识库）的成本。

### 1.2 为什么选面试模块做 Agent

| 功能 | 记忆需求 | 规划需求 | 工具调用需求 | 适合度 |
|------|---------|---------|-------------|--------|
| AI 模拟面试 | **强**（多轮对话、追问） | **强**（流程编排） | **强**（题库/评分/简历联动） | ★★★★★ |
| 简历优化 | 弱（单次请求） | 弱 | 弱 | ★★ |
| 职业诊断 | 中 | 弱 | 中 | ★★★ |
| 学习路径生成 | 弱 | 中 | 弱 | ★★ |

AI 模拟面试天然需要：**多轮流程编排 + 动态决策 + 多个数据模块串联**，这是 Agent 架构发挥价值的理想场景。

---

## 2. 整体架构

```
┌─────────────────────────────────────────────────┐
│              Interview Agent                      │
├─────────────────────────────────────────────────┤
│  System Prompt（角色 + 面试规则 + 输出格式约束）    │
├──────────┬──────────────┬───────────────────────┤
│  Memory  │   Planner    │       Tools           │
│          │              │                       │
│ - 短期   │ - 面试阶段   │ - query_question_bank │
│   (对话  │   状态机     │ - generate_question   │
│    历史) │ - 追问决策   │   _from_resume        │
│ - 长期   │ - 难度调节   │ - score_answer        │
│   (用户  │              │ - get_resume_context  │
│    画像) │              │                       │
└──────────┴──────────────┴───────────────────────┘
         │                │
         ▼                ▼
┌─────────────────┐  ┌─────────────────┐
│  已有数据模块     │  │  LangChain       │
│  - question     │  │  AgentExecutor   │
│  - resume       │  │  (tool_calling)  │
│  - mock_answer  │  │                  │
└─────────────────┘  └─────────────────┘
```

---

## 3. 记忆设计（Memory）

### 3.1 短期记忆 — 单次面试会话

不引入外部向量数据库。使用 **滑动窗口对话历史 + 结构化状态摘要** 控制 token 消耗。

```python
class InterviewSessionMemory:
    """单次面试中的短期记忆"""
    
    # 滑动窗口：保留最近 K 轮完整对话
    conversation_window: list   # 最近 6-8 轮 QA，旧轮次自动丢弃
    
    # 结构化摘要（每轮更新，注入下一轮 system prompt）
    session_state: dict = {
        "asked_questions": [],       # 已问题目 ID + 关键词（去重防重复）
        "answer_scores": [],         # 每题评分 [0-10]
        "weak_points": [],           # 识别到的薄弱点
        "current_phase": "opening",  # 当前阶段
        "difficulty_level": 3,       # 动态难度 1-5
        "follow_up_count": 0,        # 当前题追问次数
    }
```

**更新机制**：每轮对话结束后，用一次轻量 LLM 调用做结构化提取——从回答中提取关键词、判断掌握程度，更新 `session_state`。然后将 state 注入下一轮的 system prompt。

### 3.2 长期记忆 — 用户面试画像

存入已有数据库，跨面试复用。面试开始时加载，让 Agent 了解用户水平和薄弱项，个性化出题。

```python
class UserInterviewProfile:
    """用户跨面试的长期画像"""
    user_id: int
    total_interviews: int
    avg_score: float
    strong_topics: list[str]       # ["Spring IoC", "MySQL 索引优化"]
    weak_topics: list[str]         # ["分布式事务", "JVM 调优"]
    history_summary: str           # 最近 3 次面试的 LLM 生成概括
    last_interview_at: datetime
```

**存储方案**：新建一张 `user_interview_profile` 表，或扩展已有的 user 相关表，每次面试结束后由 `generate_summary` 工具更新。

---

## 4. 规划设计（Planner）

### 4.1 面试阶段状态机

不依赖独立 Planner LLM 调用，而是在 system prompt 中嵌入状态机规则，由模型自主决定阶段转换。

```python
INTERVIEW_PHASES = {
    "opening": {
        "description": "自我介绍 + 暖场",
        "max_rounds": 2,
        "next": "technical_basic"
    },
    "technical_basic": {
        "description": "基础技术问题（从简历技能栈出发）",
        "max_rounds": 3,
        "next": "technical_deep",
        "tools": ["query_question_bank", "generate_question_from_resume"]
    },
    "technical_deep": {
        "description": "深入追问 + 场景题",
        "max_rounds": 4,
        "next": "project_experience",
        "tools": ["query_question_bank", "generate_question_from_resume", "get_resume_context"]
    },
    "project_experience": {
        "description": "项目经验深挖（完全基于简历）",
        "max_rounds": 3,
        "next": "behavioral",
        "tools": ["get_resume_context", "generate_question_from_resume", "score_answer"]
    },
    "behavioral": {
        "description": "行为面试题（STAR 追问）",
        "max_rounds": 2,
        "next": "closing"
    },
    "closing": {
        "description": "总结 + 反馈 + 改进建议",
        "max_rounds": 1,
        "next": None,
        "tools": ["score_answer"]
    }
}
```

### 4.2 阶段内决策规则

在 system prompt 中约束模型的决策行为：

- **追问**：候选人回答模糊或不完整 → 追问细节（同一题最多追问 2 次）
- **切换**：回答完全正确 → 进入下一题或下一阶段
- **降级**：回答完全错误 → 给出提示后换题，连续 3 轮低分降低难度
- **升级**：连续 3 轮高分 → 提升难度或提前进入下一阶段
- **兜底**：达到阶段 `max_rounds` 上限 → 强制切换

---

## 5. 工具调用设计（Tools）

### 5.1 提问策略：简历驱动 + 题库兜底 + 模型生成

核心思路——题库覆盖率无法保证，所以 Agent 的主要题源是 **模型自身知识 + 候选人简历上下文**，题库仅作为辅助。

```
提问决策树：

简历中有 "Spring Cloud + Kafka 实现分布式事务"
    │
    ▼
┌─────────────────────────────────────────┐
│  1. query_question_bank(topic, diff)     │
│     → 命中：直接用，来源标记 verified      │
│     → 未命中 / 质量不足 → 走第 2 步        │
└─────────────────────────────────────────┘
    │ (未命中)
    ▼
┌─────────────────────────────────────────┐
│  2. generate_question_from_resume(...)   │
│     → 输入：简历技术栈 + 项目描述           │
│     → 输出：题目 + 答案要点 + 评分标准      │
│     → 可选：存入题库（待人工审核后入库）     │
└─────────────────────────────────────────┘
```

### 5.2 工具列表

```python
from langchain.tools import tool

@tool
def query_question_bank(
    topic: str,
    difficulty: int,
    exclude_ids: list[int]
) -> dict | None:
    """从题库查询匹配的面试题。
    
    Args:
        topic: 技术方向，如 "Java并发", "Redis"
        difficulty: 难度 1-5
        exclude_ids: 已问过的题目 ID，避免重复
        
    Returns:
        命中时返回题目详情，未命中返回 None，
        调用方收到 None 后应降级到 generate_question_from_resume
    """
    # 已有模块：app/services/question_service.py
    pass


@tool
def generate_question_from_resume(
    resume_context: str,
    topic: str,
    difficulty: int,
    question_type: str,           # "basic" | "scenario" | "deep_dive"
    previous_questions: list[str]
) -> dict:
    """基于简历内容，由 LLM 即时生成个性化面试题。
    
    这是 Agent 的核心工具——不依赖预置题库，
    而是利用模型自身的面试知识 + 候选人简历上下文出题。
    
    Args:
        resume_context: 简历中提取的项目/技能描述
        topic: 要考察的技术点
        difficulty: 难度 1-5
        question_type: 题型（基础 / 场景 / 深挖）
        previous_questions: 已问过的问题文本，避免语义重复
        
    Returns:
        {
            "question": "你在项目中使用 Kafka 做消息削峰，如果消费者积压严重你会怎么处理？",
            "key_points": ["消费扩容", "分区增加", "限流源头", "死信队列"],
            "scoring_guide": {
                "0-3": "不了解基本概念",
                "4-6": "能说出扩容思路",
                "7-9": "能给出完整方案",
                "10": "能结合实际场景给出有深度的解答"
            },
            "follow_up_hints": ["如果 Kafka 本身成为瓶颈怎么办？"],
            "source": "llm_generated"   # 标记来源，便于后续入库
        }
    """
    # 调用 LLM（可用比主对话更便宜的模型），
    # 通过 asyncio.to_thread 包装，避免阻塞事件循环
    pass


@tool
def score_answer(
    question: str,
    expected_points: list[str],
    scoring_guide: dict,
    candidate_answer: str
) -> dict:
    """评估候选人回答质量。
    
    Returns:
        {
            "score": 7,
            "hit_points": ["消费扩容", "分区增加"],
            "missed_points": ["限流源头", "死信队列"],
            "feedback": "对扩容思路理解到位，但对源头限流和异常处理考虑不足",
            "suggested_follow_up": "如果上游服务无法限流，还有什么方案？"
        }
    """
    # 轻量 LLM 调用做评分，与主对话解耦
    pass


@tool
def get_resume_context(user_id: int) -> dict:
    """获取用户完整简历上下文。
    
    Returns:
        {
            "skills": ["Java", "Spring Boot", "Kafka", "MySQL", ...],
            "projects": [
                {
                    "name": "订单系统",
                    "description": "...",
                    "tech_stack": ["Spring Cloud", "Kafka", "Redis"],
                    "highlights": ["处理日均百万订单", "消息削峰"]
                }
            ],
            "years_of_experience": 3,
            "target_position": "Java 高级开发"
        }
    """
    # 已有模块：app/services/resume_service.py
    pass
```

### 5.3 题目生成的 Prompt 模板

```python
QUESTION_GEN_PROMPT = """你是一位资深技术面试出题官。根据候选人简历生成个性化面试题。

## 输入
- 简历项目：{project_description}
- 技术栈：{tech_stack}
- 考察维度：{question_type}   # basic | scenario | deep_dive
- 难度：{difficulty}/5
- 已问题目（避免重复）：{asked_questions}

## 出题原则
1. 必须与简历中的实际项目场景强关联，不能问纯概念题
2. 优先出"在这个项目中你遇到了什么/怎么解决的"延伸追问
3. 场景题要求候选人提出解决方案，而非背诵知识点
4. 难度与候选人经验年限匹配

## 输出格式（严格 JSON）
{
    "question": "题目文本",
    "key_points": ["要点1", "要点2", ...],
    "scoring_guide": {
        "0-3": "描述",
        "4-6": "描述",
        "7-9": "描述",
        "10": "描述"
    },
    "follow_up_hints": ["追问方向1", ...],
    "source": "llm_generated"
}
"""
```

---

## 6. Agent 实现（LangChain）

### 6.1 核心代码

```python
from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

# 组装工具
tools = [
    query_question_bank,
    generate_question_from_resume,
    score_answer,
    get_resume_context,
]

# 核心 Prompt：角色 + 规划 + 记忆注入，融合在一个模板中
prompt = ChatPromptTemplate.from_messages([
    ("system", """你是一位资深技术面试官，由 AI 驱动。

## 面试规则
- 当前阶段：{current_phase}（{phase_description}）
- 本阶段剩余轮次：{remaining_rounds}
- 当前难度：{difficulty_level}/5
- 阶段转换：质量稳定或达到轮次上限时，输出 [NEXT_PHASE]

## 候选人画像
{user_profile}

## 本次面试状态
- 已问题目：{asked_questions}
- 薄弱点：{weak_points}
- 得分趋势：{score_trend}

## 工具使用策略
1. 提问前先调用 query_question_bank 查题库
2. 题库无匹配时，调用 generate_question_from_resume 即时生成
3. 项目经验阶段，先调用 get_resume_context 获取完整简历
4. 每轮回答后，调用 score_answer 评估质量

## 追问策略
- 回答模糊/不完整 → 追问细节（最多 2 次）
- 回答完全正确 → 调用 score_answer 确认后换题
- 回答完全错误 → 给提示后换题，连续低分降难度

## 输出格式
1. 对上一个回答的简短反馈（1-2 句）
2. 下一个问题或追问
3. 内部标记（不展示给用户）：[SCORE:X] [PHASE:current]
"""),
    MessagesPlaceholder(variable_name="chat_history"),
    ("human", "{input}"),
    MessagesPlaceholder(variable_name="agent_scratchpad"),
])

agent = create_tool_calling_agent(llm, tools, prompt)
executor = AgentExecutor(
    agent=agent,
    tools=tools,
    verbose=True,
    max_iterations=8,              # 防止无限循环
    handle_parsing_errors=True,
)
```

### 6.2 调用流程

```python
async def run_interview_session(
    user_id: int,
    user_input: str,
    session_memory: InterviewSessionMemory
) -> dict:
    """单轮面试对话"""
    
    # 1. 加载长期画像
    profile = await load_user_profile(user_id)
    
    # 2. 组装本轮输入参数
    state = session_memory.session_state
    
    result = await asyncio.to_thread(
        executor.invoke,
        {
            "input": user_input,
            "chat_history": session_memory.conversation_window,
            "current_phase": state["current_phase"],
            "phase_description": INTERVIEW_PHASES[state["current_phase"]]["description"],
            "remaining_rounds": INTERVIEW_PHASES[state["current_phase"]]["max_rounds"] - state.get("round_count", 0),
            "difficulty_level": state["difficulty_level"],
            "asked_questions": state["asked_questions"],
            "weak_points": state["weak_points"],
            "score_trend": state["answer_scores"][-5:],
            "user_profile": profile.history_summary,
        }
    )
    
    # 3. 更新短期记忆
    await update_session_memory(session_memory, result)
    
    return result["output"]
```

---

## 7. 与现有代码的集成点

```
app/services/mock_interview_service.py   ← 改造为 Agent 入口（新增 InterviewAgent 类）
app/services/resume_service.py           ← get_resume_context 工具复用（已有）
app/models/mock_answer.py                ← 面试记录持久化（已有）
app/models/question.py                   ← query_question_bank 数据源（已有）
app/models/resume.py                     ← 简历数据源（已有）
app/schemas/interview.py                 ← 新增 Agent 相关 schema（可选）
```

### 7.1 需要新增的内容

| 组件 | 说明 |
|------|------|
| `app/agents/` | 新建目录，放 Agent 相关代码 |
| `app/agents/interview_agent.py` | Agent 定义、工具注册、executor 创建 |
| `app/agents/interview_tools.py` | 4 个工具的实现 |
| `app/agents/interview_memory.py` | 短期/长期记忆管理 |
| `app/agents/interview_prompts.py` | 各阶段 prompt 模板 |
| `app/models/user_interview_profile.py` | 长期画像 ORM 模型（可选，也可复用已有表） |
| 数据库迁移 | `user_interview_profile` 表（可选） |

---

## 8. 关键设计决策

| 决策 | 选择 | 原因 |
|------|------|------|
| 向量知识库 | **不引入** | 模型已有面试知识；题目生成靠 LLM 即时输出，不需 RAG |
| 题源策略 | **简历驱动 + LLM 生成为主，题库为辅** | 题库覆盖率天然不足，模型知识边界 = 题目边界 |
| 记忆方案 | 滑动窗口 + 结构化摘要 | 控制 token 消耗，保留关键信息 |
| 规划方式 | Prompt 内状态机 | 比独立 Planner 调用省成本，DeepSeek 对指令遵从度足够 |
| 工具数量 | 4 个 | 少而精，每个对应已有数据表或明确 LLM 调用场景 |
| 评分 | 工具内独立 LLM 调用 | 与主对话解耦，可用更短 prompt 或更便宜的模型 |
| Agent 框架 | LangChain AgentExecutor | 项目已引入 LangChain，无需新增依赖 |

---

## 9. 面试数据闭环

```
面试记录（mock_answer）
    │
    ▼
┌──────────────────────┐
│  分析薄弱点            │
│  → update profile     │
└──────────────────────┘
    │
    ▼
┌──────────────────────┐
│  LLM 生成的题目        │
│  → 标记 source:       │
│    llm_generated      │
│  → 可选：人工审核      │
│  → 审核通过后入库      │
└──────────────────────┘
    │
    ▼
┌──────────────────────┐
│  题库逐步积累          │
│  → query_question     │
│    _bank 命中率提升    │
└──────────────────────┘
```

随着面试次数增加：
1. 用户画像越来越精准，个性化程度提升
2. LLM 生成的高质量题目经审核入库，题库覆盖率逐步提升
3. 历史面试数据可用于分析常见薄弱点，辅助学习路径推荐

---

## 10. 实施建议

1. **第一阶段**：实现 4 个工具 + Agent 核心骨架，替换现有简单问答逻辑
2. **第二阶段**：接入长期画像存储，实现跨面试个性化
3. **第三阶段**：实现题目入库审核流程，形成题库闭环
4. **第四阶段**（可选）：引入面试评估报告自动生成，联动学习路径模块

### 风险与缓解

| 风险 | 缓解措施 |
|------|---------|
| LLM 生成题目质量不稳定 | 严格的 prompt 约束 + JSON 格式强制 + 题目入库人工审核 |
| 多轮对话 token 膨胀 | 滑动窗口截断 + 结构化摘要替代完整历史 |
| Agent 循环/幻觉 | `max_iterations=8` 上限 + `handle_parsing_errors` |
| 单次面试 LLM 调用次数过多 | 评分用更短 prompt；题库命中率高时减少 generation 调用 |
