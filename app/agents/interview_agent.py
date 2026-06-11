"""Interview Agent 核心：Agent 定义、Executor 创建、面试流程编排"""

import asyncio
import json
import logging
from datetime import datetime
from typing import AsyncGenerator

from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain.schema import HumanMessage, SystemMessage, AIMessage
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.agents.interview_memory import InterviewSessionMemory, UserInterviewProfileData
from app.agents.interview_prompts import (
    INTERVIEW_PHASES,
    SYSTEM_PROMPT_TEMPLATE,
    OPENING_PROMPT,
    STATE_EXTRACTION_PROMPT,
    REPORT_PROMPT,
)
from app.agents.interview_tools import create_interview_tools
from app.models.user_interview_profile import UserInterviewProfile
from app.utils.llm import get_llm

logger = logging.getLogger(__name__)

# ── 输出清洗 ────────────────────────────────────────────────────

import re as _re

_PHASE_TAG_PATTERN = _re.compile(r"\s*\[PHASE:\w+\]\s*$", _re.MULTILINE)
_MARKDOWN_BOLD_PATTERN = _re.compile(r"\*\*(.+?)\*\*")


def _clean_output(text: str) -> str:
    """清洗 Agent 输出：移除 [PHASE:xxx] 标记、转换 Markdown 加粗为纯文本"""
    # 移除行末的 [PHASE:xxx]
    text = _PHASE_TAG_PATTERN.sub("", text)
    # 移除行中的 [PHASE:xxx]
    text = text.replace("[PHASE:opening]", "").replace("[PHASE:technical_basic]", "")
    text = text.replace("[PHASE:technical_deep]", "").replace("[PHASE:project_experience]", "")
    text = text.replace("[PHASE:behavioral]", "").replace("[PHASE:closing]", "")
    # 转换 **text** → text
    text = _MARKDOWN_BOLD_PATTERN.sub(r"\1", text)
    return text.strip()


class InterviewAgent:
    """AI 面试官 Agent — 使用 LangChain AgentExecutor 实现多轮面试

    职责：
    - 管理面试生命周期（开场 → 多轮对话 → 结束报告）
    - 协调 Memory / Planner (Prompt) / Tools 三大组件
    - 保持与现有 API 层兼容的流式输出接口
    """

    def __init__(
        self,
        db: AsyncSession,
        user_id: int,
        resume_text: str = "",
    ):
        self.db = db
        self.user_id = user_id
        self.resume_text = resume_text

        # 短期记忆
        self.memory = InterviewSessionMemory()

        # 长期画像（懒加载）
        self._profile: UserInterviewProfileData | None = None

        # Agent 执行器（懒初始化）
        self._executor: AgentExecutor | None = None
        self._tools: list = []

    # ── 长期画像加载 ──────────────────────────────────────────────

    async def _load_profile(self) -> UserInterviewProfileData:
        """加载或创建用户长期面试画像"""
        if self._profile is not None:
            return self._profile

        result = await self.db.execute(
            select(UserInterviewProfile).where(
                UserInterviewProfile.user_id == self.user_id
            )
        )
        orm_profile = result.scalar_one_or_none()

        if orm_profile:
            self._profile = UserInterviewProfileData(
                user_id=orm_profile.user_id,
                total_interviews=orm_profile.total_interviews,
                avg_score=orm_profile.avg_score or 0.0,
                strong_topics=_safe_json_list(orm_profile.strong_topics),
                weak_topics=_safe_json_list(orm_profile.weak_topics),
                history_summary=orm_profile.history_summary or "",
                last_interview_at=orm_profile.last_interview_at,
            )
        else:
            self._profile = UserInterviewProfileData(user_id=self.user_id)

        return self._profile

    async def _save_profile(self) -> None:
        """持久化长期画像到数据库"""
        if not self._profile:
            return

        result = await self.db.execute(
            select(UserInterviewProfile).where(
                UserInterviewProfile.user_id == self.user_id
            )
        )
        orm_profile = result.scalar_one_or_none()

        if orm_profile:
            orm_profile.total_interviews = self._profile.total_interviews
            orm_profile.avg_score = self._profile.avg_score
            orm_profile.strong_topics = json.dumps(self._profile.strong_topics, ensure_ascii=False)
            orm_profile.weak_topics = json.dumps(self._profile.weak_topics, ensure_ascii=False)
            orm_profile.history_summary = self._profile.history_summary
            orm_profile.last_interview_at = self._profile.last_interview_at
        else:
            orm_profile = UserInterviewProfile(
                user_id=self.user_id,
                total_interviews=self._profile.total_interviews,
                avg_score=self._profile.avg_score,
                strong_topics=json.dumps(self._profile.strong_topics, ensure_ascii=False),
                weak_topics=json.dumps(self._profile.weak_topics, ensure_ascii=False),
                history_summary=self._profile.history_summary,
                last_interview_at=self._profile.last_interview_at,
            )
            self.db.add(orm_profile)

        await self.db.commit()

    # ── System Prompt 构建 ────────────────────────────────────────

    def _build_system_prompt(self) -> str:
        """根据当前记忆状态构建完整 system prompt"""
        ctx = self.memory.get_context()
        phase = ctx["current_phase"]

        # 简历内容处理
        resume_section = ""
        if self.resume_text:
            resume_section = f"""候选人简历内容如下，请基于简历进行有针对性的面试：
---
{self.resume_text[:3000]}
---
"""
        else:
            resume_section = "候选人未提供简历，请进行通用技术面试。"

        # 用户画像
        profile_text = "（画像加载中...）"
        if self._profile:
            profile_text = self._profile.format_for_prompt()

        return SYSTEM_PROMPT_TEMPLATE.format(
            resume_section=resume_section,
            phase_name=phase,
            phase_description=self.memory.phase_description(),
            remaining_rounds=ctx["remaining_rounds"],
            difficulty_level=ctx["difficulty_level"],
            time_status=ctx["time_status"],
            user_profile=profile_text,
            asked_questions=ctx["asked_questions"],
            weak_points=ctx["weak_points"],
            score_trend=ctx["score_trend"],
        )

    # ── Agent Executor ────────────────────────────────────────────

    def _get_executor(self) -> AgentExecutor:
        """获取或创建 AgentExecutor（懒初始化）

        System prompt 使用 {system_prompt} 变量，每次 invoke 时动态注入。
        这样可以在每轮对话中根据最新记忆状态更新 system prompt。
        """
        if self._executor is not None:
            # 每次调用都重建 prompt（因为 system prompt 依赖动态状态）
            # 但 tools 和 llm 可复用
            pass

        tools = create_interview_tools(self.db, self.user_id)
        self._tools = tools

        # 使用变量占位，每次 invoke 时传入实际 system prompt
        prompt = ChatPromptTemplate.from_messages([
            ("system", "{system_prompt}"),
            MessagesPlaceholder(variable_name="chat_history"),
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ])

        llm = get_llm(streaming=False)
        llm.temperature = 0.9

        agent = create_tool_calling_agent(llm, tools, prompt)
        self._executor = AgentExecutor(
            agent=agent,
            tools=tools,
            verbose=True,
            max_iterations=8,
            handle_parsing_errors=True,
            return_intermediate_steps=False,
        )

        return self._executor

    # ── 流式开场 ──────────────────────────────────────────────────

    async def generate_start(self) -> AsyncGenerator[str, None]:
        """生成面试官开场白（SSE 流式）

        使用独立 LLM 调用生成开场白（不走 Agent，开场不需要工具），
        同时加载长期画像为后续对话做准备。
        """
        # 记录面试开始时间
        self.memory.start_time = datetime.now()

        # 加载长期画像
        await self._load_profile()

        system_prompt = self._build_system_prompt()
        llm = get_llm(streaming=True)

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=OPENING_PROMPT),
        ]

        full_response = ""
        async for chunk in llm.astream(messages):
            token = chunk.content
            if token:
                full_response += token
                yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"

        # 清洗后存入记忆
        full_response = _clean_output(full_response)

        # 记录开场白到记忆
        self.memory.add_exchange("assistant", full_response)

        yield "data: [DONE]\n\n"

    # ── 流式对话 ──────────────────────────────────────────────────

    async def chat(
        self, history: list, user_message: str
    ) -> AsyncGenerator[str, None]:
        """单轮面试对话（SSE 真流式）

        直接使用 LLM astream 做逐 token 流式输出，前端实时收到每个 token。
        """
        # 确保画像已加载
        await self._load_profile()

        # 记录用户消息
        self.memory.add_exchange("user", user_message)

        # ── 时长检查：超时则生成收尾消息，不再提问 ──
        if self.memory.is_time_up():
            closing_msg = await self._generate_time_up_closing(user_message, history)
            closing_msg = _clean_output(closing_msg)
            self.memory.add_exchange("assistant", closing_msg)
            for char in closing_msg:
                yield f"data: {json.dumps({'token': char}, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0)
            yield "data: [DONE]\n\n"
            return

        # 构建对话历史
        chat_history = []
        for msg in history[-8:]:
            if msg.role == "user":
                chat_history.append(HumanMessage(content=msg.content))
            else:
                chat_history.append(AIMessage(content=msg.content))

        # 构建消息列表：system + history + 当前用户消息
        messages = [
            SystemMessage(content=self._build_system_prompt()),
            *chat_history,
            HumanMessage(content=user_message),
        ]

        # 真流式输出
        full_response = ""
        llm = get_llm(streaming=True)
        try:
            async for chunk in llm.astream(messages):
                token = chunk.content
                if token:
                    full_response += token
                    yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
        except Exception as e:
            logger.error(f"LLM 流式调用失败: {e}")
            if not full_response:
                fallback = await self._fallback_chat(chat_history, user_message)
                full_response = fallback
                for char in full_response:
                    yield f"data: {json.dumps({'token': char}, ensure_ascii=False)}\n\n"
                    await asyncio.sleep(0)

        # 清洗输出
        full_response = _clean_output(full_response)

        # 记录 assistant 消息到记忆
        self.memory.add_exchange("assistant", full_response)

        yield "data: [DONE]\n\n"

        # 异步提取状态（不阻塞响应）
        await self._extract_and_update_state(user_message, full_response)

        yield "data: [DONE]\n\n"

    async def _generate_time_up_closing(self, user_message: str, history: list) -> str:
        """面试时间到，生成收尾消息（不调用 Agent，轻量 LLM 调用）"""
        # 简单评价最后一条回答
        recent_q = ""
        for msg in reversed(history[-4:]):
            if msg.role == "assistant":
                recent_q = msg.content[-200:]
                break

        prompt = f"""你是一位技术面试官。本次 20 分钟面试时间已到，请在候选人回答完最后一个问题后，做简短收尾。

候选人最后的回答：{user_message[:500]}
上一道题（供参考）：{recent_q}

请生成一段收尾语（80-120字）：
1. 对候选人最后的回答给予1-2句简短肯定和鼓励
2. 说明 20 分钟面试时间已到
3. 建议候选人点击"结束面试"按钮获取完整评估报告
4. 语气专业、友善、鼓励

只输出收尾语本身，不要加任何标记。"""

        llm = get_llm(streaming=False)
        llm.temperature = 0.7
        response = await llm.ainvoke(prompt)
        return response.content if hasattr(response, "content") else str(response)

    async def _fallback_chat(self, chat_history: list, user_message: str) -> str:
        """降级策略：不使用 Agent，直接调 LLM"""
        llm = get_llm(streaming=False)
        system_prompt = self._build_system_prompt()
        messages = [SystemMessage(content=system_prompt)] + chat_history
        response = await llm.ainvoke(messages)
        return response.content if hasattr(response, "content") else str(response)

    async def _extract_and_update_state(
        self, user_message: str, assistant_message: str
    ) -> None:
        """从本轮对话中提取结构化信息，更新记忆状态"""
        ctx = self.memory.get_context()

        prompt = STATE_EXTRACTION_PROMPT.format(
            interviewer_msg=assistant_message[:500],
            candidate_msg=user_message[:1000],
            current_phase=ctx["current_phase"],
            difficulty_level=ctx["difficulty_level"],
            weak_points=ctx["weak_points"],
        )

        try:
            llm = get_llm(streaming=False)
            llm.temperature = 0.2
            response = await llm.ainvoke(prompt)
            content = response.content if hasattr(response, "content") else str(response)

            # 解析 JSON
            import re
            match = re.search(r"\{[\s\S]*\}", content)
            if match:
                extracted = json.loads(match.group(0))
                self.memory.update_state(extracted)

                # 如果提取到了题目主题，记录到已问列表
                topic = extracted.get("question_topic", "")
                if topic:
                    self.memory.add_question(topic, assistant_message[:100])

                # 如果有质量评分
                quality = extracted.get("quality_level", "")
                score_map = {"high": 8, "medium": 5, "low": 2}
                if quality in score_map:
                    self.memory.add_score(score_map[quality])

        except Exception as e:
            logger.warning(f"状态提取失败: {e}")

    # ── 结束面试 ──────────────────────────────────────────────────

    async def end_interview(
        self, history: list, resume_file_name: str | None = None
    ) -> AsyncGenerator[str, None]:
        """结束面试，生成结构化评估报告（SSE 流式），持久化记录并更新画像"""
        if not history:
            yield f"data: {json.dumps({'token': '没有面试记录，无法生成报告'}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
            return

        # 构建对话文本
        conversation = "\n".join(
            [f"{'候选人' if m.role == 'user' else '面试官'}: {m.content}" for m in history]
        )

        report_prompt = REPORT_PROMPT.format(
            resume_text=self.resume_text[:1500] if self.resume_text else "（未提供简历）",
            conversation=conversation,
        )

        full_report = ""
        llm = get_llm(streaming=True)
        messages = [HumanMessage(content=report_prompt)]
        async for chunk in llm.astream(messages):
            token = chunk.content
            if token:
                full_report += token
                yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

        # 持久化面试记录
        await self._save_record(history, full_report, resume_file_name)

        # 更新长期画像
        await self._update_profile_from_report(full_report)

    async def _save_record(
        self, history: list, report_str: str, resume_file_name: str | None
    ) -> None:
        """将面试记录和消息持久化到数据库（使用独立 session 避免请求生命周期问题）"""
        from app.models.interview import InterviewMessage, InterviewRecord
        from app.database import AsyncSessionLocal

        try:
            report_data = _parse_report_json(report_str)

            async with AsyncSessionLocal() as session:
                record = InterviewRecord(
                    user_id=self.user_id,
                    resume_file_name=resume_file_name,
                    resume_text=self.resume_text[:5000] if self.resume_text else None,
                    duration_seconds=None,
                    overall_score=report_data.get("overallScore"),
                    rating=report_data.get("rating"),
                    tech_depth=report_data.get("techDepth"),
                    logic=report_data.get("logic"),
                    breadth=report_data.get("breadth"),
                    adaptability=report_data.get("adaptability"),
                    granularity=report_data.get("granularity"),
                    report_json=json.dumps(report_data, ensure_ascii=False) if report_data else report_str,
                )
                session.add(record)
                await session.flush()

                for seq, msg in enumerate(history):
                    message = InterviewMessage(
                        record_id=record.id,
                        sequence=seq,
                        role="candidate" if msg.role == "user" else "interviewer",
                        content=msg.content[:2000],
                    )
                    session.add(message)

                await session.commit()
        except Exception:
            logger.exception("面试记录持久化失败")

    async def _update_profile_from_report(self, report_str: str) -> None:
        """从面试报告中提取信息，更新长期用户画像"""
        try:
            report_data = _parse_report_json(report_str)
            if not report_data:
                return

            # 确保画像已加载
            profile = await self._load_profile()

            score = report_data.get("overallScore", 0)
            weaknesses = report_data.get("weaknesses", [])
            strengths = report_data.get("strengths", [])
            summary = report_data.get("summary", "")

            profile.update_from_interview(
                score=score,
                weak_points=weaknesses,
                strong_points=strengths,
                summary=summary,
            )

            await self._save_profile()
        except Exception:
            logger.exception("用户画像更新失败")


# ── 辅助函数 ────────────────────────────────────────────────────

def _parse_report_json(report_str: str) -> dict | None:
    """从报告文本中解析 JSON"""
    try:
        content = report_str.strip().lstrip("```json").rstrip("```").strip()
        brace_start = content.find("{")
        brace_end = content.rfind("}")
        if brace_start >= 0 and brace_end > brace_start:
            return json.loads(content[brace_start:brace_end + 1])
    except (json.JSONDecodeError, Exception):
        pass
    return None


def _safe_json_list(raw: str | None) -> list[str]:
    """安全解析 JSON 列表字符串"""
    if not raw:
        return []
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []
