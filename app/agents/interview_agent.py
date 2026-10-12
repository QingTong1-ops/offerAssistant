"""Interview Agent 核心：Agent 定义、Executor 创建、面试流程编排"""

import asyncio
import json
import logging
from datetime import datetime
from typing import AsyncGenerator

from langchain.schema import HumanMessage, SystemMessage, AIMessage
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.agents.agent_loop import stream_tool_agent_loop
from app.agents.interview_memory import InterviewSessionMemory, UserInterviewProfileData
from app.agents.interview_prompts import (
    INTERVIEW_PHASES,
    SYSTEM_PROMPT_TEMPLATE,
    OPENING_PROMPT,
    STATE_EXTRACTION_PROMPT,
    REPORT_PROMPT,
)
from app.agents.interview_tools import create_interview_tools, fetch_question_from_bank
from app.models.user_interview_profile import UserInterviewProfile
from app.utils.llm import get_llm

logger = logging.getLogger(__name__)

# ── 输出清洗 ────────────────────────────────────────────────────

import re as _re

_PHASE_TAG_PATTERN = _re.compile(r"\s*\[PHASE:\w+\]\s*$", _re.MULTILINE)
_MARKDOWN_BOLD_PATTERN = _re.compile(r"\*\*(.+?)\*\*")
# 兜底：模型偶发把工具调用标记当文本输出。兼容半角/全角竖线与尖括号，
# 一旦命中 DSML 标记即截断该标记及其后续全部内容
_DSML_MARKER_PATTERN = _re.compile(r"[<＜]\s*/?\s*[|｜¦]*\s*DSML", _re.IGNORECASE)


def _clean_output(text: str) -> str:
    """清洗 Agent 输出：移除 [PHASE:xxx] 标记、工具调用残留，转换 Markdown 加粗为纯文本"""
    # 移除行末的 [PHASE:xxx]
    text = _PHASE_TAG_PATTERN.sub("", text)
    # 移除行中的 [PHASE:xxx]
    text = text.replace("[PHASE:opening]", "").replace("[PHASE:technical_basic]", "")
    text = text.replace("[PHASE:technical_deep]", "").replace("[PHASE:project_experience]", "")
    text = text.replace("[PHASE:behavioral]", "").replace("[PHASE:closing]", "")
    # 兜底：截断模型误输出的工具调用标记（及其后内容）
    marker = _DSML_MARKER_PATTERN.search(text)
    if marker:
        text = text[:marker.start()]
    # 转换 **text** → text
    text = _MARKDOWN_BOLD_PATTERN.sub(r"\1", text)
    return text.strip()


class InterviewAgent:
    """AI 面试官 Agent — 基于显式 tool-calling 循环实现多轮面试

    职责：
    - 管理面试生命周期（开场 → 多轮对话 → 结束报告）
    - 协调 Memory / Planner (Prompt) / Tools 三大组件
    - 按阶段裁剪可用工具，交由其自主调用，同时保持流式输出接口不变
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

        # 本轮已从题库取用的题目 ID（用于去重）
        self._used_question_ids: set[int] = set()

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

    def _build_system_prompt(self, reference_question: str = "") -> str:
        """根据当前记忆状态构建完整 system prompt

        reference_question: 服务端预先从题库取出的参考题目文本（无则留空）
        """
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
            reference_question=reference_question or "（本题由你根据简历与阶段自行出题）",
        )

    # ── 题库参考题（服务端检索后注入 prompt） ──────────────────────

    # 会用到题库的技术考察阶段；开场/行为面/收尾不检索
    _BANK_PHASES = ("technical_basic", "technical_deep", "project_experience")

    def _pick_topic(self) -> str:
        """为题库检索挑选一个考察主题"""
        weak_points = self.memory.session_state.get("weak_points") or []
        if weak_points:
            return weak_points[0]
        asked = self.memory.session_state.get("asked_questions") or []
        if asked and asked[-1].get("topic"):
            return asked[-1]["topic"]
        return "后端"

    async def _retrieve_reference_question(self) -> str:
        """按当前阶段/难度从题库检索一道参考题，返回注入 prompt 的文本。

        直接在 async 上下文 await，避免同步工具桥接引发的事件循环冲突。
        检索失败或无匹配时返回空字符串（不阻断面试）。
        """
        ctx = self.memory.get_context()
        if ctx["current_phase"] not in self._BANK_PHASES:
            return ""

        try:
            question = await fetch_question_from_bank(
                self.db,
                self._pick_topic(),
                ctx["difficulty_level"],
                list(self._used_question_ids),
            )
        except Exception as e:
            logger.warning(f"题库检索失败: {e}")
            return ""

        if not question:
            return ""

        self._used_question_ids.add(question["id"])

        lines = [f"题库题目：{question['title']}"]
        if question.get("category"):
            lines.append(f"考察点：{question['category']}")
        if question.get("answer"):
            lines.append(f"参考要点：{question['answer'][:300]}")
        lines.append("请围绕本题展开，并结合候选人的回答自然追问；若不适合当前对话可灵活调整。")
        return "\n".join(lines)

    # ── 阶段工具裁剪 ──────────────────────────────────────────────

    def _tools_for_phase(self, phase: str) -> list:
        """按当前阶段裁剪本轮可用工具集。

        必须显式默认 `[]`：INTERVIEW_PHASES 中无 `tools` 键的阶段
        （opening / behavioral）应视为"无工具"，若默认 None 会被工具工厂
        解释为"返回全部工具"。
        """
        allowed = INTERVIEW_PHASES.get(phase, {}).get("tools", [])
        return create_interview_tools(
            self.db,
            self.user_id,
            self._used_question_ids,
            allowed,
        )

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

        使用显式 tool-calling 循环：模型可自主调用题库/简历/出题/评分工具，
        工具过程不对外输出，仅最终答案逐 token 流向前端。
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

        # 按当前阶段裁剪工具集（无工具阶段返回空列表 → 等价纯 chat）
        phase = self.memory.get_context()["current_phase"]
        tools = self._tools_for_phase(phase)

        # 构建消息列表：system + history + 当前用户消息
        messages = [
            SystemMessage(content=self._build_system_prompt()),
            *chat_history,
            HumanMessage(content=user_message),
        ]

        # tool-calling 循环：模型自主调用工具，仅最终答案向下流式输出
        full_response = ""
        llm = get_llm(streaming=True)
        try:
            async for token in stream_tool_agent_loop(llm, tools, messages):
                if token:
                    full_response += token
                    yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
        except Exception as e:
            logger.error(f"tool-calling 循环失败: {e}")

        # 降级：循环无产出时，服务端预取参考题 + 裸 LLM 兜底
        if not full_response:
            reference_question = await self._retrieve_reference_question()
            full_response = await self._fallback_chat(
                chat_history, user_message, reference_question
            )
            for char in full_response:
                yield f"data: {json.dumps({'token': char}, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0)

        # 清洗输出
        full_response = _clean_output(full_response)

        # 记录 assistant 消息到记忆
        self.memory.add_exchange("assistant", full_response)

        # 每流仅一次 [DONE]
        yield "data: [DONE]\n\n"

        # 异步提取状态（不阻塞响应）
        await self._extract_and_update_state(user_message, full_response)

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

    async def _fallback_chat(
        self, chat_history: list, user_message: str, reference: str = ""
    ) -> str:
        """降级策略：不绑定工具，服务端预取参考题注入 prompt 后直接调 LLM"""
        llm = get_llm(streaming=False)
        system_prompt = self._build_system_prompt(reference)
        messages = [
            SystemMessage(content=system_prompt),
            *chat_history,
            HumanMessage(content=user_message),
        ]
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

        # 先落库再发 [DONE]，避免前端收到 DONE 时记录尚未写入的竞态
        # 持久化面试记录
        await self._save_record(history, full_report, resume_file_name)

        # 更新长期画像
        await self._update_profile_from_report(full_report)

        yield "data: [DONE]\n\n"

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
