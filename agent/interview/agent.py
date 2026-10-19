"""Interview Agent 核心：面试生命周期编排（纯设计层）

本模块不导入任何 `app.*`：所有外部依赖（LLM、题库、简历、画像、记录）
通过 `AgentDependencies` 注入，见 `agent/ports.py`。
"""

import asyncio
import json
import logging
import re as _re
from datetime import datetime
from typing import AsyncGenerator

from langchain.schema import AIMessage, HumanMessage, SystemMessage

from agent.core.loop import stream_tool_agent_loop
from agent.interview.memory import InterviewSessionMemory, UserInterviewProfileData
from agent.interview.prompts import (
    INTERVIEW_PHASES,
    OPENING_PROMPT,
    REPORT_PROMPT,
    STATE_EXTRACTION_PROMPT,
    SYSTEM_PROMPT_TEMPLATE,
)
from agent.interview.tools import create_interview_tools
from agent.ports import AgentDependencies

logger = logging.getLogger(__name__)

# ── 输出清洗 ────────────────────────────────────────────────────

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

    依赖全部通过 `deps` 注入；缓存会话切换请求级 DB session 时，
    只需替换 `agent.deps`，会话内 memory / 去重状态不受影响。
    """

    def __init__(
        self,
        deps: AgentDependencies,
        user_id: int,
        resume_text: str = "",
    ):
        self.deps = deps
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

        loaded = await self.deps.profile_store.load(self.user_id)
        self._profile = loaded or UserInterviewProfileData(user_id=self.user_id)
        return self._profile

    async def _save_profile(self) -> None:
        """持久化长期画像"""
        if not self._profile:
            return
        await self.deps.profile_store.save(self._profile)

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

        检索失败或无匹配时返回空字符串（不阻断面试）。
        """
        ctx = self.memory.get_context()
        if ctx["current_phase"] not in self._BANK_PHASES:
            return ""

        try:
            question = await self.deps.question_bank.fetch(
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
            llm_factory=self.deps.llm_factory,
            question_bank=self.deps.question_bank,
            resume_context_provider=self.deps.resume_context_provider,
            knowledge_base=self.deps.knowledge_base,
            user_id=self.user_id,
            used_question_ids=self._used_question_ids,
            allowed=allowed,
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
        llm = self.deps.llm_factory(streaming=True)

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
        llm = self.deps.llm_factory(streaming=True)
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

        llm = self.deps.llm_factory(streaming=False)
        llm.temperature = 0.7
        response = await llm.ainvoke(prompt)
        return response.content if hasattr(response, "content") else str(response)

    async def _fallback_chat(
        self, chat_history: list, user_message: str, reference: str = ""
    ) -> str:
        """降级策略：不绑定工具，服务端预取参考题注入 prompt 后直接调 LLM"""
        llm = self.deps.llm_factory(streaming=False)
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
            llm = self.deps.llm_factory(streaming=False)
            llm.temperature = 0.2
            response = await llm.ainvoke(prompt)
            content = response.content if hasattr(response, "content") else str(response)

            # 解析 JSON
            match = _re.search(r"\{[\s\S]*\}", content)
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
        llm = self.deps.llm_factory(streaming=True)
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
        """将面试记录和消息持久化（具体存储实现由端口注入）"""
        try:
            await self.deps.record_store.save_record(
                user_id=self.user_id,
                resume_text=self.resume_text,
                resume_file_name=resume_file_name,
                history=history,
                report_data=_parse_report_json(report_str),
                report_text=report_str,
            )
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
