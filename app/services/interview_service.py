"""AI面试服务：简历解析、Agent 驱动流式对话、报告生成、历史记录管理

v2.0 — 升级为 Agent 架构：
- 使用显式 tool-calling 循环实现多阶段面试
- 集成 4 个工具：题库查询 / 简历出题 / 答案评分 / 简历上下文
- 短期记忆（滑动窗口）+ 长期画像（UserInterviewProfile 表）
- 保持与 v1.0 完全兼容的 API 接口
"""

import json
import logging
import uuid
from typing import AsyncGenerator

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agent.interview.agent import InterviewAgent
from app.adapters.agent_adapters import build_agent_dependencies
from app.models.interview import InterviewRecord
from app.utils.pdf import parse_pdf, generate_interview_pdf

logger = logging.getLogger(__name__)

# ── 面试会话存储（同进程内，重启丢失，配合前端 history 兜底） ───

# key: session_id, value: InterviewAgent 实例
_active_sessions: dict[str, "InterviewAgent"] = {}

# 最大活跃会话数（防止内存泄漏）
_MAX_SESSIONS = 500


def _gc_sessions():
    """清理最旧的会话（超过上限时保留最新的一半）"""
    if len(_active_sessions) > _MAX_SESSIONS:
        # 保留最新的一半
        to_remove = list(_active_sessions.keys())[:_MAX_SESSIONS // 2]
        for key in to_remove:
            del _active_sessions[key]


class InterviewService:
    """AI面试核心业务逻辑 — Agent 架构版

    API 层每次请求创建新实例（无状态），但通过 session_id 关联到
    进程内的 InterviewAgent 实例，保持面试会话连续性。
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    # ── 简历解析 ──────────────────────────────────────────────────

    async def parse_resume(self, file_content: bytes) -> dict:
        """解析PDF简历，返回文本内容和页数"""
        resume_text, page_count = parse_pdf(file_content)
        return {"resume_text": resume_text, "page_count": page_count}

    # ── 面试开场（Agent 模式）─────────────────────────────────────

    async def generate_start(self, resume_text: str, user_id: int = 0) -> AsyncGenerator[str, None]:
        """根据简历生成面试官开场白（SSE流式 + Agent）

        返回的 SSE 流首条消息包含 session_id，用于后续 chat/end 关联。
        """
        session_id = str(uuid.uuid4())[:8]
        _gc_sessions()

        agent = InterviewAgent(
            deps=build_agent_dependencies(self.db),
            user_id=user_id,
            resume_text=resume_text,
        )

        # 先发送 session_id
        yield f"data: {json.dumps({'token': '', 'session_id': session_id}, ensure_ascii=False)}\n\n"

        # 存储 agent 引用
        _active_sessions[session_id] = agent

        # 流式生成开场白
        async for chunk in agent.generate_start():
            yield chunk

    # ── 面试对话（Agent 模式）─────────────────────────────────────

    async def chat(
        self,
        resume_text: str,
        history: list,
        user_message: str,
        user_id: int = 0,
        session_id: str | None = None,
    ) -> AsyncGenerator[str, None]:
        """流式回复面试官的下一个问题（SSE流式 + Agent）"""
        agent = None

        # 尝试从活跃会话获取 agent
        if session_id and session_id in _active_sessions:
            agent = _active_sessions[session_id]
            # 重绑到当前请求的活动 session（start 请求的 session 已随请求结束被关闭）
            agent.deps = build_agent_dependencies(self.db)
            # 更新 user_id（从占位值更新为实际值）
            if agent.user_id == 0 and user_id > 0:
                agent.user_id = user_id
        else:
            # 重建 agent（无历史记忆，从 history 重建）
            agent = InterviewAgent(
                deps=build_agent_dependencies(self.db),
                user_id=user_id,
                resume_text=resume_text,
            )
            # 从 history 重建记忆
            _rebuild_memory_from_history(agent, history)
            if session_id:
                _gc_sessions()
                _active_sessions[session_id] = agent

        async for chunk in agent.chat(history, user_message):
            yield chunk

    # ── 结束面试（Agent 模式）─────────────────────────────────────

    async def end_interview(
        self,
        resume_text: str,
        history: list,
        user_id: int,
        resume_file_name: str = None,
        session_id: str | None = None,
    ) -> AsyncGenerator[str, None]:
        """结束面试，生成结构化评估报告（SSE流式 + Agent），并持久化到数据库"""
        if not history:
            yield f"data: {json.dumps({'token': '没有面试记录，无法生成报告'}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
            return

        agent = None
        if session_id and session_id in _active_sessions:
            agent = _active_sessions[session_id]
            # 重绑到当前请求的活动 session
            agent.deps = build_agent_dependencies(self.db)
            if agent.user_id == 0 and user_id > 0:
                agent.user_id = user_id
        else:
            agent = InterviewAgent(
                deps=build_agent_dependencies(self.db),
                user_id=user_id,
                resume_text=resume_text,
            )
            _rebuild_memory_from_history(agent, history)

        async for chunk in agent.end_interview(history, resume_file_name):
            yield chunk

        # 清理会话
        if session_id and session_id in _active_sessions:
            del _active_sessions[session_id]

    # ── PDF 导出 ──────────────────────────────────────────────────

    async def export_pdf(self, report_data: dict):
        """导出面试报告为PDF"""
        return generate_interview_pdf(report_data)

    # ── 面试历史管理 ──────────────────────────────────────────────

    async def list_records(self, user_id: int) -> list[InterviewRecord]:
        """查询用户的所有面试记录"""
        result = await self.db.execute(
            select(InterviewRecord)
            .where(InterviewRecord.user_id == user_id)
            .order_by(InterviewRecord.created_at.desc())
        )
        return list(result.scalars().all())

    async def get_record(self, user_id: int, record_id: int) -> InterviewRecord | None:
        """查询单次面试详情（含对话消息）"""
        result = await self.db.execute(
            select(InterviewRecord).where(
                InterviewRecord.id == record_id,
                InterviewRecord.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def delete_record(self, user_id: int, record_id: int) -> bool:
        """删除面试记录"""
        record = await self.get_record(user_id, record_id)
        if not record:
            return False
        await self.db.delete(record)
        await self.db.commit()
        return True


# ── 辅助函数 ────────────────────────────────────────────────────

def _rebuild_memory_from_history(agent: InterviewAgent, history: list) -> None:
    """从历史对话重建 Agent 的短期记忆

    当 session_id 不可用时（如服务重启或前端未传 session_id），
    从 history 重建记忆，尽可能恢复面试状态。
    """
    if not history:
        return

    # 按角色分类填充 memory
    for msg in history[-16:]:  # 最多 8 轮
        role = "user" if msg.role == "user" else "assistant"
        agent.memory.add_exchange(role, msg.content)

    # 推断当前阶段：根据对话轮数粗略估计
    total_rounds = sum(1 for m in history if m.role == "user")
    if total_rounds >= 12:
        agent.memory.session_state["current_phase"] = "closing"
    elif total_rounds >= 9:
        agent.memory.session_state["current_phase"] = "behavioral"
    elif total_rounds >= 6:
        agent.memory.session_state["current_phase"] = "project_experience"
    elif total_rounds >= 4:
        agent.memory.session_state["current_phase"] = "technical_deep"
    elif total_rounds >= 2:
        agent.memory.session_state["current_phase"] = "technical_basic"

    agent.memory.session_state["round_count"] = total_rounds
    agent.memory.session_state["difficulty_level"] = min(5, 2 + total_rounds // 3)
