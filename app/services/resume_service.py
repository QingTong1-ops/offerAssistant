"""简历优化服务：STAR 引导拆解、AI 润色、夸大/虚假检测（AI 驱动）"""

import asyncio
import json
import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.resume import ResumeDraft, ResumeSection
from app.schemas.resume import (
    ResumeDraftCreateRequest,
    ResumeDraftResponse,
    ResumeOptimizeRequest,
    ResumeOptimizeResponse,
    ResumeSectionResponse,
    ResumeSectionUpdateRequest,
    ResumeRiskCheckResponse,
    RiskItem,
)
from app.utils.llm import get_llm

logger = logging.getLogger(__name__)


class ServiceException(Exception):
    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message


class ResumeService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------
    # 创建草稿
    # ------------------------------------------------------------------
    async def create_draft(self, user_id: int, req: ResumeDraftCreateRequest) -> ResumeDraftResponse:
        existing = await self.db.execute(
            select(ResumeDraft).where(ResumeDraft.user_id == user_id)
        )
        count = len(existing.scalars().all())

        draft = ResumeDraft(
            user_id=user_id,
            version=req.version or f"V{count + 1}.0",
            status="draft",
        )
        self.db.add(draft)
        await self.db.commit()
        await self.db.refresh(draft)
        # 重新加载以预取 sections 关系，避免 _draft_to_response 中触发惰性加载
        result = await self.db.execute(
            select(ResumeDraft)
            .where(ResumeDraft.id == draft.id)
            .options(selectinload(ResumeDraft.sections))
        )
        draft = result.scalar_one()
        return self._draft_to_response(draft)

    # ------------------------------------------------------------------
    # 草稿列表
    # ------------------------------------------------------------------
    async def list_drafts(self, user_id: int) -> list[ResumeDraftResponse]:
        result = await self.db.execute(
            select(ResumeDraft)
            .where(ResumeDraft.user_id == user_id)
            .options(selectinload(ResumeDraft.sections))
            .order_by(ResumeDraft.updated_at.desc())
        )
        drafts = result.scalars().all()
        return [self._draft_to_response(d) for d in drafts]

    # ------------------------------------------------------------------
    # 草稿详情
    # ------------------------------------------------------------------
    async def get_draft(self, user_id: int, draft_id: int) -> ResumeDraftResponse | None:
        draft = await self._get_user_draft(user_id, draft_id)
        if not draft:
            return None
        return self._draft_to_response(draft)

    # ------------------------------------------------------------------
    # 更新段落
    # ------------------------------------------------------------------
    async def update_section(
        self, user_id: int, draft_id: int, section_id: int, req: ResumeSectionUpdateRequest
    ) -> ResumeSectionResponse | None:
        draft = await self._get_user_draft(user_id, draft_id)
        if not draft:
            raise ServiceException(40401, "草稿不存在")

        if section_id == 0:
            section = ResumeSection(draft_id=draft_id)
            update_data = req.model_dump(exclude_unset=True)
            for field, value in update_data.items():
                setattr(section, field, value)
            if not section.section_type:
                raise ServiceException(40001, "新建段落必须指定 section_type")
            self.db.add(section)
            await self.db.commit()
            await self.db.refresh(section)
            return ResumeSectionResponse.model_validate(section)

        result = await self.db.execute(
            select(ResumeSection).where(
                ResumeSection.id == section_id,
                ResumeSection.draft_id == draft_id,
            )
        )
        section = result.scalar_one_or_none()
        if not section:
            raise ServiceException(40401, "段落不存在")

        update_data = req.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(section, field, value)

        await self.db.commit()
        await self.db.refresh(section)
        return ResumeSectionResponse.model_validate(section)

    # ------------------------------------------------------------------
    # AI 润色段落
    # ------------------------------------------------------------------
    async def optimize_section(
        self, user_id: int, draft_id: int, section_id: int, req: ResumeOptimizeRequest
    ) -> ResumeOptimizeResponse:
        draft = await self._get_user_draft(user_id, draft_id)
        if not draft:
            raise ServiceException(40401, "草稿不存在")

        result = await self.db.execute(
            select(ResumeSection).where(
                ResumeSection.id == section_id,
                ResumeSection.draft_id == draft_id,
            )
        )
        section = result.scalar_one_or_none()
        if not section:
            raise ServiceException(40401, "段落不存在")

        star_context = ""
        if req.star_s or req.star_t or req.star_a or req.star_r:
            star_context = f"""
用户已按 STAR 框架拆解该段落：
- Situation（背景/情境）：{req.star_s or '未填写'}
- Task（目标/任务）：{req.star_t or '未填写'}
- Action（行动/措施）：{req.star_a or '未填写'}
- Result（结果/成效）：{req.star_r or '未填写'}
"""

        prompt = f"""你是一位资深的简历优化师，擅长帮助应届生打磨简历内容。请根据以下信息优化这段简历描述。

## 原始内容
{req.original_text}
{star_context}
## 任务
请以 JSON 格式返回优化结果（只返回 JSON，不要包含其他文字）：

```json
{{
  "optimized_text": "<优化后的简历段落，100-200字，使用动词开头、量化成果、体现技术深度>",
  "suggestions": ["<优化建议1>", "<优化建议2>", "<优化建议3>"]
}}
```

## 优化原则
1. 用强动词开头（如"设计"、"主导"、"优化"、"搭建"）
2. 尽量量化成果（性能提升X%、服务X万用户、减少X%成本）
3. 体现技术深度和个人贡献（用了什么技术、解决了什么问题）
4. 如果 STAR 信息完整，整合为一段连贯的描述
5. 去除口语化表达，使用简洁专业的书面语
6. 不夸大事实，不捏造数据，基于原始内容合理润色"""

        try:
            ai_result = await asyncio.to_thread(self._invoke_llm, prompt, temperature=0.7)
            optimized_text = ai_result.get("optimized_text", req.original_text)
            suggestions = ai_result.get("suggestions", [])
        except Exception as e:
            logger.error(f"AI 润色失败: {e}")
            optimized_text = req.original_text
            suggestions = ["AI 润色暂时不可用，请稍后重试"]

        section.optimized_text = optimized_text
        if req.star_s:
            section.star_s = req.star_s
        if req.star_t:
            section.star_t = req.star_t
        if req.star_a:
            section.star_a = req.star_a
        if req.star_r:
            section.star_r = req.star_r
        section.original_text = req.original_text
        await self.db.commit()

        return ResumeOptimizeResponse(
            optimized_text=optimized_text,
            suggestions=suggestions,
        )

    # ------------------------------------------------------------------
    # 段落风险检测
    # ------------------------------------------------------------------
    async def risk_check_section(
        self, user_id: int, draft_id: int, section_id: int
    ) -> ResumeRiskCheckResponse:
        draft = await self._get_user_draft(user_id, draft_id)
        if not draft:
            raise ServiceException(40401, "草稿不存在")

        result = await self.db.execute(
            select(ResumeSection).where(
                ResumeSection.id == section_id,
                ResumeSection.draft_id == draft_id,
            )
        )
        section = result.scalar_one_or_none()
        if not section:
            raise ServiceException(40401, "段落不存在")

        text_to_check = section.optimized_text or section.original_text
        if not text_to_check:
            return ResumeRiskCheckResponse(has_risk=False, risk_items=[])

        prompt = f"""你是一位HR面试官和简历审核专家。请对以下简历段落进行风险检测，识别可能的夸大、虚假、不合理之处。

## 待检测内容
{text_to_check}

## STAR 参考信息
- Situation: {section.star_s or '无'}
- Task: {section.star_t or '无'}
- Action: {section.star_a or '无'}
- Result: {section.star_r or '无'}

## 任务
请以 JSON 格式返回检测结果（只返回 JSON，不要包含其他文字）：

```json
{{
  "has_risk": true或false,
  "risk_items": [
    {{
      "severity": "high|medium|low",
      "description": "<风险描述>",
      "suggestion": "<修改建议>"
    }}
  ]
}}
```

## 检测维度
1. **数据夸大**：如"服务千万用户"但实际可能是课程作业；"性能提升300%"但没有合理依据
2. **职责夸大**：如应届生写"主导"、"带领团队"但实际可能只是参与
3. **技术不实**：声称使用了某技术但描述中的用法与该技术实际用途不符
4. **逻辑矛盾**：前后描述自相矛盾，或时间线不合理
5. **敏感信息**：泄露公司内部数据、项目机密等
6. 如果内容真实合理、无明显风险，返回 has_risk: false、risk_items: []"""

        try:
            ai_result = await asyncio.to_thread(self._invoke_llm, prompt, temperature=0.2)
            has_risk = ai_result.get("has_risk", False)
            raw_items = ai_result.get("risk_items", [])
            risk_items = [
                RiskItem(
                    severity=item.get("severity", "low"),
                    description=item.get("description", ""),
                    suggestion=item.get("suggestion", ""),
                )
                for item in raw_items
                if item.get("description")
            ]
        except Exception as e:
            logger.error(f"AI 风险检测失败: {e}")
            return ResumeRiskCheckResponse(has_risk=False, risk_items=[])

        section.risk_flags = json.dumps(
            [item.model_dump() for item in risk_items], ensure_ascii=False
        )
        await self.db.commit()

        return ResumeRiskCheckResponse(has_risk=has_risk, risk_items=risk_items)

    # ------------------------------------------------------------------
    # 导出草稿
    # ------------------------------------------------------------------
    async def export_draft(self, user_id: int, draft_id: int) -> dict | None:
        draft = await self._get_user_draft(user_id, draft_id)
        if not draft:
            return None

        sections_data = []
        for s in sorted(draft.sections, key=lambda x: x.order_index):
            sections_data.append({
                "section_type": s.section_type,
                "content": s.optimized_text or s.original_text or "",
                "star": {
                    "situation": s.star_s,
                    "task": s.star_t,
                    "action": s.star_a,
                    "result": s.star_r,
                },
            })

        draft.status = "finalized"
        await self.db.commit()

        return {
            "draft_id": draft.id,
            "version": draft.version,
            "status": "finalized",
            "sections": sections_data,
        }

    # ------------------------------------------------------------------
    # 生成 PDF
    # ------------------------------------------------------------------
    async def generate_pdf(self, user_id: int, draft_id: int):
        """生成简历 PDF 文件，返回 BytesIO 或 None"""
        from io import BytesIO
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import cm
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        try:
            pdfmetrics.registerFont(TTFont("SimHei", "SimHei.ttf"))
        except Exception:
            pass
        font = "SimHei" if "SimHei" in pdfmetrics.getRegisteredFontNames() else "Helvetica"

        draft = await self._get_user_draft(user_id, draft_id)
        if not draft:
            return None

        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer, pagesize=A4,
            rightMargin=2 * cm, leftMargin=2 * cm,
            topMargin=2 * cm, bottomMargin=2 * cm,
        )

        styles = getSampleStyleSheet()
        heading = ParagraphStyle("H", parent=styles["Heading2"], fontName=font, fontSize=14, spaceAfter=10)
        normal = ParagraphStyle("N", parent=styles["Normal"], fontName=font, fontSize=11, leading=18)

        section_names = {
            "basic_info": "个人信息", "job_intention": "求职意向",
            "education": "教育经历", "project": "项目经历",
            "internship": "实习经历", "work_experience": "工作经历",
            "skill": "专业技能", "certificate": "荣誉奖项",
            "self_evaluation": "自我评价", "other": "其他",
        }

        story = []
        for s in sorted(draft.sections, key=lambda x: x.order_index):
            title = section_names.get(s.section_type, s.section_type)
            story.append(Paragraph(title, heading))

            content = s.optimized_text or ""
            if not content:
                # 尝试从 original_text 解析可读内容
                raw = s.original_text or ""
                if raw.startswith("{"):
                    try:
                        parsed = json.loads(raw)
                        if parsed.get("content"):
                            content = parsed["content"]
                        else:
                            parts = []
                            for k, v in parsed.items():
                                if isinstance(v, str) and v.strip():
                                    parts.append(v)
                                elif isinstance(v, list) and v:
                                    parts.append(", ".join(str(i) for i in v))
                            content = " | ".join(parts) if parts else ""
                    except Exception:
                        content = raw
                else:
                    content = raw

            # STAR 字段优先
            star_parts = []
            if s.star_s:
                star_parts.append(f"【背景】{s.star_s}")
            if s.star_t:
                star_parts.append(f"【任务】{s.star_t}")
            if s.star_a:
                star_parts.append(f"【行动】{s.star_a}")
            if s.star_r:
                star_parts.append(f"【成果】{s.star_r}")
            if star_parts:
                content = "；".join(star_parts)

            if content:
                # reportlab Paragraph 需要转义 XML 特殊字符
                safe_content = content.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                story.append(Paragraph(safe_content, normal))
            story.append(Spacer(1, 12))

        if not story:
            story.append(Paragraph("（暂无内容）", normal))

        doc.build(story)
        buffer.seek(0)
        return buffer

    # ------------------------------------------------------------------
    # 删除草稿
    # ------------------------------------------------------------------
    async def delete_draft(self, user_id: int, draft_id: int) -> None:
        draft = await self._get_user_draft(user_id, draft_id)
        if not draft:
            raise ServiceException(40401, "草稿不存在")
        # 先删除关联段落（级联删除）
        for section in draft.sections:
            await self.db.delete(section)
        await self.db.delete(draft)
        await self.db.commit()

    # ==================================================================
    # 私有辅助方法
    # ==================================================================

    async def _get_user_draft(self, user_id: int, draft_id: int) -> ResumeDraft | None:
        result = await self.db.execute(
            select(ResumeDraft)
            .where(
                ResumeDraft.id == draft_id,
                ResumeDraft.user_id == user_id,
            )
            .options(selectinload(ResumeDraft.sections))
        )
        return result.scalar_one_or_none()

    def _invoke_llm(self, prompt: str, temperature: float = 0.5) -> dict:
        llm = get_llm(streaming=False)
        llm.temperature = temperature
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        return self._parse_ai_response(content)

    def _parse_ai_response(self, content: str) -> dict:
        json_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", content)
        if json_match:
            json_str = json_match.group(1)
        else:
            json_match = re.search(r"\{[\s\S]*\}", content)
            if json_match:
                json_str = json_match.group(0)
            else:
                json_str = content

        try:
            return json.loads(json_str)
        except json.JSONDecodeError as e:
            logger.warning(f"AI 响应 JSON 解析失败: {e}, 原始内容: {content[:500]}")
            return {}

    @staticmethod
    def _draft_to_response(draft: ResumeDraft) -> ResumeDraftResponse:
        sections = [
            ResumeSectionResponse.model_validate(s)
            for s in sorted(draft.sections or [], key=lambda x: x.order_index)
        ]
        return ResumeDraftResponse(
            id=draft.id,
            version=draft.version,
            status=draft.status,
            sections=sections,
            created_at=draft.created_at.isoformat() if draft.created_at else None,
            updated_at=draft.updated_at.isoformat() if draft.updated_at else None,
        )
