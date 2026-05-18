"""AI面试服务：简历解析、流式对话、报告生成、历史记录管理"""

import json
from typing import AsyncGenerator

from langchain.schema import AIMessage, HumanMessage, SystemMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview import InterviewMessage, InterviewRecord
from app.utils.llm import get_llm
from app.utils.pdf import parse_pdf, generate_interview_pdf


class InterviewService:
    """AI面试核心业务逻辑"""

    def __init__(self, db: AsyncSession):
        self.db = db

    # ── 简历解析 ──────────────────────────────────────────────

    async def parse_resume(self, file_content: bytes) -> dict:
        """解析PDF简历，返回文本内容和页数"""
        resume_text, page_count = parse_pdf(file_content)
        return {"resume_text": resume_text, "page_count": page_count}

    # ── 系统提示词生成 ───────────────────────────────────────

    async def _build_system_prompt(self, resume_text: str) -> str:
        """根据简历内容构建面试系统提示词"""
        resume_section = f"""
候选人简历内容如下，请基于简历进行有针对性的面试：
---
{resume_text[:3000]}
---
""" if resume_text else "候选人未提供简历，请进行通用技术面试。"

        return f"""你是一位资深的技术面试官，来自国内一线大厂，拥有10年以上的面试经验。
你的面试风格：专业、严谨但不失亲和，善于通过追问发现候选人的真实技术深度。
每次面试都要像真实面试一样，提出多样化、有深度的问题，不要重复相同的问题。

{resume_section}

面试规则：
1. 每次只提一个问题，问题要有深度和针对性
2. 从候选人的项目经历、技术栈、具体技能等多个角度切入，不要每次都从同一个角度提问
3. 问题角度要多样化：可以从项目细节、技术选型、解决方案、性能优化、故障排查、架构设计等不同维度提问
4. 对候选人的回答给出简短点评（1-2句），然后顺势提出下一个问题
5. 问题难度要有变化，有时深入追问，有时切换到新话题
6. 涵盖技术广度和深度，包括项目实践、系统设计、基础知识、底层原理等
7. 不要透露评分，保持面试官的客观专业态度
8. 使用中文进行面试，语言要自然、流畅、口语化
9. 回答要简洁明了，直接进入主题
10. 每次面试都要提出不同的问题组合，体现多样性
11. 避免重复使用相同的问题开场白或相似的提问模式
12. 可以从不同角度切入：比如先问项目背景，再问技术细节；或者先问解决方案，再问优化思路"""

    # ── 流式面试对话 ─────────────────────────────────────────

    async def generate_start(self, resume_text: str) -> AsyncGenerator[str, None]:
        """根据简历生成面试官开场白（SSE流式）"""
        system_prompt = await self._build_system_prompt(resume_text)
        llm = get_llm(streaming=True)
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content="请开始面试。你的开场白要自然随意，然后直接提出第一个面试问题。"
                                 "问题要体现多样性和针对性，结合候选人的简历内容来设计。"),
        ]
        async for chunk in llm.astream(messages):
            token = chunk.content
            if token:
                yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    async def chat(
        self, resume_text: str, history: list, user_message: str
    ) -> AsyncGenerator[str, None]:
        """流式回复面试官的下一个问题（SSE流式）"""
        system_prompt = await self._build_system_prompt(resume_text)
        llm = get_llm(streaming=True)

        lc_messages = [SystemMessage(content=system_prompt)]
        for msg in history:
            if msg.role == "user":
                lc_messages.append(HumanMessage(content=msg.content))
            else:
                lc_messages.append(AIMessage(content=msg.content))
        lc_messages.append(HumanMessage(content=user_message))

        async for chunk in llm.astream(lc_messages):
            token = chunk.content
            if token:
                yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    # ── 面试报告生成 ─────────────────────────────────────────

    async def end_interview(
        self, resume_text: str, history: list, user_id: int, resume_file_name: str = None
    ) -> AsyncGenerator[str, None]:
        """结束面试，生成结构化评估报告（SSE流式），并持久化到数据库"""
        if not history:
            yield f"data: {json.dumps({'token': '没有面试记录，无法生成报告'}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
            return

        conversation = "\n".join(
            [f"{'候选人' if m.role == 'user' else '面试官'}: {m.content}" for m in history]
        )

        report_prompt = f"""你是一位专业的技术面试评估专家。请根据以下面试对话，生成一份详细的面试评估报告。

候选人简历摘要：
{resume_text[:1500] if resume_text else '（未提供简历）'}

面试对话记录：
{conversation}

请以 JSON 格式输出评估报告，格式如下（只输出 JSON，不要额外解释）：
{{
  "overallScore": <0-100的综合得分，数字>,
  "rating": "<优秀/良好/待提升>",
  "techDepth": <技术深度 0-10，数字>,
  "logic": <表达逻辑 0-10，数字>,
  "breadth": <知识广度 0-10，数字>,
  "adaptability": <应变能力 0-10，数字>,
  "granularity": <细节颗粒度 0-10，数字>,
  "summary": "<100字以内的综合评价>",
  "strengths": ["<优势1>", "<优势2>", "<优势3>"],
  "weaknesses": ["<待提升点1>", "<待提升点2>"],
  "suggestions": ["<改进建议1>", "<改进建议2>"],
  "keywords": [
    {{"text": "<关键词>", "hit": true}},
    {{"text": "<关键词>", "hit": false}}
  ],
  "questionCount": <问题数量，数字>
}}"""

        full_report = ""
        llm = get_llm(streaming=True)
        messages = [HumanMessage(content=report_prompt)]
        async for chunk in llm.astream(messages):
            token = chunk.content
            if token:
                full_report += token
                yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

        # 持久化面试记录到数据库
        await self._save_record(user_id, resume_text, resume_file_name, history, full_report)

    async def _save_record(self, user_id: int, resume_text: str, resume_file_name: str | None, history: list, report_str: str):
        """将面试记录和消息持久化到数据库"""
        try:
            report_data = {}
            json_match = report_str.strip().lstrip("```json").rstrip("```").strip()
            # 尝试从完整输出中提取 JSON
            match = None
            brace_start = json_match.find("{")
            brace_end = json_match.rfind("}")
            if brace_start >= 0 and brace_end > brace_start:
                try:
                    report_data = json.loads(json_match[brace_start:brace_end + 1])
                except json.JSONDecodeError:
                    pass

            # 统计消息中的问题数量（面试官的消息 = 问题）
            interviewer_questions = sum(1 for m in history if m.role == "assistant")

            record = InterviewRecord(
                user_id=user_id,
                resume_file_name=resume_file_name,
                resume_text=resume_text[:5000] if resume_text else None,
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
            self.db.add(record)
            await self.db.flush()  # 获取 record.id

            # 保存对话消息
            for seq, msg in enumerate(history):
                message = InterviewMessage(
                    record_id=record.id,
                    sequence=seq,
                    role="candidate" if msg.role == "user" else "interviewer",
                    content=msg.content[:2000],
                )
                self.db.add(message)

            await self.db.commit()
        except Exception:
            await self.db.rollback()

    # ── PDF 导出 ─────────────────────────────────────────────

    async def export_pdf(self, report_data: dict):
        """导出面试报告为PDF"""
        from io import BytesIO

        return generate_interview_pdf(report_data)

    # ── 面试历史管理 ─────────────────────────────────────────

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
