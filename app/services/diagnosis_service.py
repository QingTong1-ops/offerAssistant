"""诊断服务：五维评分计算、差距分析、可改变/不可改变项分类（AI 驱动）"""

import asyncio
import json
import logging
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.diagnosis import DiagnosisDetail, DiagnosisRecord
from app.models.job_requirement import JobRequirement
from app.models.user import User
from app.schemas.diagnosis import (
    DiagnosisReportResponse,
    DiagnosisSubmitRequest,
    GapDetail,
    ImprovementItem,
)
from app.utils.llm import get_llm

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# 维度配置：五维能力模型
# ------------------------------------------------------------------
DIMENSION_LABELS = {
    "computer_basic": "计算机基础",
    "coding": "编程能力",
    "project": "项目经验",
    "architecture": "系统架构",
    "soft_skill": "软技能",
}

# 各维度的目标分权重（用于综合得分计算）
DIMENSION_WEIGHTS = {
    "computer_basic": 0.15,
    "coding": 0.30,
    "project": 0.25,
    "architecture": 0.20,
    "soft_skill": 0.10,
}

# 不同企业梯度的默认目标分数（当岗位门槛库无匹配数据时使用）
TIER_DEFAULT_SCORES = {
    "大厂": {
        "computer_basic": 8,
        "coding": 8,
        "project": 7,
        "architecture": 7,
        "soft_skill": 6,
    },
    "中厂": {
        "computer_basic": 6,
        "coding": 6,
        "project": 6,
        "architecture": 5,
        "soft_skill": 5,
    },
    "小厂": {
        "computer_basic": 4,
        "coding": 5,
        "project": 4,
        "architecture": 3,
        "soft_skill": 4,
    },
}

# 不可改变的维度标识（学校背景、学历等先天因素）
UNCHANGEABLE_DIMENSIONS = {"school", "degree", "graduation_year"}


class ServiceException(Exception):
    """业务异常，由路由层捕获转换为 ApiResponse"""

    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message


class DiagnosisService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------
    # 提交诊断
    # ------------------------------------------------------------------
    async def submit(
        self, user_id: int, req: DiagnosisSubmitRequest
    ) -> DiagnosisReportResponse:
        # 1. 校验维度数据
        if not req.dimensions or len(req.dimensions) == 0:
            raise ServiceException(40001, "至少提交一个维度的自评数据")

        valid_dimensions = {
            d.dimension
            for d in req.dimensions
            if d.dimension in DIMENSION_WEIGHTS
        }
        if not valid_dimensions:
            raise ServiceException(
                40001,
                f"维度字段无效，有效值为：{', '.join(DIMENSION_WEIGHTS.keys())}",
            )

        # 2. 查询匹配的岗位门槛
        job_requirements = await self._match_job_requirements(
            req.target_position, req.target_company_tier
        )

        # 3. 获取用户档案信息
        user = await self._get_user(user_id)

        # 4. 获取目标分数基准
        target_scores = self._get_target_scores(req.target_company_tier)

        # 5. 调用 AI 进行差距分析和改进建议
        ai_result = await self._ai_analyze(
            user=user,
            target_position=req.target_position,
            target_company_tier=req.target_company_tier,
            dimensions=req.dimensions,
            target_scores=target_scores,
            job_requirements=job_requirements,
        )

        # 6. 计算综合得分
        overall_score = self._calculate_overall_score(
            req.dimensions, target_scores
        )

        # 7. 统计关键/中等缺口数
        gap_count_critical = 0
        gap_count_moderate = 0
        details = []

        for d in req.dimensions:
            target = target_scores.get(d.dimension, 5)
            gap = max(0, target - d.score)

            if gap >= 3:
                gap_count_critical += 1
            elif gap >= 1:
                gap_count_moderate += 1

            is_changable = self._is_changable(d.dimension, d.sub_dimension)

            details.append(
                GapDetail(
                    dimension=d.dimension,
                    sub_dimension=d.sub_dimension,
                    user_score=d.score,
                    target_score=target,
                    gap=gap,
                    is_changable=is_changable,
                )
            )

        # 8. 构建改进计划（来自 AI 结果）
        improvement_plan = [
            ImprovementItem(
                dimension=item.get("dimension", ""),
                suggestion=item.get("suggestion", ""),
                priority=item.get("priority", "medium"),
            )
            for item in ai_result.get("improvement_plan", [])
        ]

        # 9. 分离可改变/不可改变项
        changable_items = [
            d.sub_dimension
            for d in req.dimensions
            if self._is_changable(d.dimension, d.sub_dimension)
            and self._get_gap(d.score, target_scores.get(d.dimension, 5)) > 0
        ]
        unchangable_items = [
            d.sub_dimension
            for d in req.dimensions
            if not self._is_changable(d.dimension, d.sub_dimension)
        ]

        suggested_weeks = ai_result.get("suggested_weeks", None)

        # 10. 持久化诊断记录
        record = DiagnosisRecord(
            user_id=user_id,
            target_position=req.target_position,
            target_company_tier=req.target_company_tier,
            overall_score=overall_score,
            gap_count_critical=gap_count_critical,
            gap_count_moderate=gap_count_moderate,
            suggested_weeks=suggested_weeks,
            report_json=json.dumps(ai_result, ensure_ascii=False),
        )
        self.db.add(record)
        await self.db.flush()  # 获取 record.id

        # 持久化诊断详情
        for d in details:
            detail = DiagnosisDetail(
                record_id=record.id,
                dimension=d.dimension,
                sub_dimension=d.sub_dimension,
                user_score=d.user_score,
                target_score=d.target_score,
                gap=d.gap,
                is_changable=d.is_changable,
            )
            self.db.add(detail)

        await self.db.commit()

        return DiagnosisReportResponse(
            id=record.id,
            overall_score=overall_score,
            gap_count_critical=gap_count_critical,
            gap_count_moderate=gap_count_moderate,
            suggested_weeks=suggested_weeks,
            details=details,
            changable_items=changable_items,
            unchangable_items=unchangable_items,
            improvement_plan=improvement_plan,
        )

    # ------------------------------------------------------------------
    # 历史报告列表
    # ------------------------------------------------------------------
    async def list_reports(self, user_id: int) -> list[dict]:
        result = await self.db.execute(
            select(DiagnosisRecord)
            .where(DiagnosisRecord.user_id == user_id)
            .order_by(DiagnosisRecord.created_at.desc())
        )
        records = result.scalars().all()
        return [
            {
                "id": r.id,
                "target_position": r.target_position,
                "target_company_tier": r.target_company_tier,
                "overall_score": r.overall_score,
                "gap_count_critical": r.gap_count_critical,
                "gap_count_moderate": r.gap_count_moderate,
                "suggested_weeks": r.suggested_weeks,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in records
        ]

    # ------------------------------------------------------------------
    # 报告详情
    # ------------------------------------------------------------------
    async def get_report(
        self, user_id: int, report_id: int
    ) -> DiagnosisReportResponse | None:
        result = await self.db.execute(
            select(DiagnosisRecord)
            .where(
                DiagnosisRecord.id == report_id,
                DiagnosisRecord.user_id == user_id,
            )
            .options(selectinload(DiagnosisRecord.details))
        )
        record = result.scalar_one_or_none()
        if not record:
            return None

        details = [
            GapDetail(
                dimension=d.dimension,
                sub_dimension=d.sub_dimension,
                user_score=d.user_score,
                target_score=d.target_score,
                gap=d.gap,
                is_changable=d.is_changable,
            )
            for d in record.details
        ]

        # 从 report_json 中恢复 AI 结果
        ai_result = {}
        changable_items = []
        unchangable_items = []
        improvement_plan = []
        if record.report_json:
            try:
                ai_result = json.loads(record.report_json)
            except json.JSONDecodeError:
                pass

        for d in details:
            if d.is_changable and d.gap > 0:
                changable_items.append(d.sub_dimension)
            elif not d.is_changable:
                unchangable_items.append(d.sub_dimension)

        improvement_plan = [
            ImprovementItem(
                dimension=item.get("dimension", ""),
                suggestion=item.get("suggestion", ""),
                priority=item.get("priority", "medium"),
            )
            for item in ai_result.get("improvement_plan", [])
        ]

        return DiagnosisReportResponse(
            id=record.id,
            overall_score=record.overall_score,
            gap_count_critical=record.gap_count_critical,
            gap_count_moderate=record.gap_count_moderate,
            suggested_weeks=record.suggested_weeks,
            details=details,
            changable_items=changable_items,
            unchangable_items=unchangable_items,
            improvement_plan=improvement_plan,
        )

    # ------------------------------------------------------------------
    # 认知校准确认
    # ------------------------------------------------------------------
    async def cognitive_acknowledge(self, user_id: int, report_id: int) -> bool:
        result = await self.db.execute(
            select(DiagnosisRecord).where(
                DiagnosisRecord.id == report_id,
                DiagnosisRecord.user_id == user_id,
            )
        )
        record = result.scalar_one_or_none()
        if not record:
            return False

        # 在 report_json 中标记已确认
        report_data = {}
        if record.report_json:
            try:
                report_data = json.loads(record.report_json)
            except json.JSONDecodeError:
                pass
        report_data["cognitive_acknowledged"] = True
        record.report_json = json.dumps(report_data, ensure_ascii=False)
        await self.db.commit()
        return True

    # ==================================================================
    # 私有辅助方法
    # ==================================================================

    async def _get_user(self, user_id: int) -> User | None:
        """获取用户及其档案信息"""
        from app.models.user import UserProfile

        result = await self.db.execute(
            select(User)
            .where(User.id == user_id)
            .options(selectinload(User.profile))
        )
        return result.scalar_one_or_none()

    async def _match_job_requirements(
        self, target_position: str, company_tier: str
    ) -> list[JobRequirement]:
        """匹配岗位门槛数据"""
        stmt = select(JobRequirement).where(
            JobRequirement.is_active == True,
            JobRequirement.company_tier == company_tier,
        )
        result = await self.db.execute(stmt)
        all_requirements = result.scalars().all()

        # 优先精确匹配岗位名称，其次模糊匹配
        matched = [jr for jr in all_requirements if jr.position_name == target_position]
        if not matched:
            matched = [
                jr
                for jr in all_requirements
                if target_position in jr.position_name
                or jr.position_name in target_position
            ]
        if not matched:
            matched = all_requirements  # 同梯度所有岗位作为参考

        return matched

    def _get_target_scores(self, company_tier: str) -> dict[str, int]:
        """获取各维度的目标分数基准"""
        return TIER_DEFAULT_SCORES.get(company_tier, TIER_DEFAULT_SCORES["中厂"]).copy()

    def _is_changable(self, dimension: str, sub_dimension: str) -> bool:
        """判断某个维度/子维度是否可通过努力改变"""
        unchangable_keywords = [
            "学校", "学历", "学校档次", "毕业时间", "school", "degree",
            "院校", "本科学历", "硕士学历", "博士学历", "985", "211",
        ]
        for kw in unchangable_keywords:
            if kw in sub_dimension or kw in dimension:
                return False
        return True

    @staticmethod
    def _get_gap(user_score: int, target_score: int) -> int:
        return max(0, target_score - user_score)

    def _calculate_overall_score(
        self,
        dimensions: list,
        target_scores: dict[str, int],
    ) -> int:
        """计算综合匹配度得分（0-100）

        按维度权重加权计算：总分 = Σ(weight × min(user/target, 1) × 100)
        """
        total_weight = 0.0
        weighted_sum = 0.0

        for d in dimensions:
            weight = DIMENSION_WEIGHTS.get(d.dimension, 0.10)
            target = target_scores.get(d.dimension, 5)
            if target <= 0:
                ratio = 1.0
            else:
                ratio = min(d.score / target, 1.0)
            weighted_sum += weight * ratio
            total_weight += weight

        # 补充未填写的维度（按权重自动补缺）
        filled_dimensions = {d.dimension for d in dimensions}
        for dim, weight in DIMENSION_WEIGHTS.items():
            if dim not in filled_dimensions:
                target = target_scores.get(dim, 5)
                avg_score = target // 2
                if target <= 0:
                    ratio = 1.0
                else:
                    ratio = min(avg_score / target, 1.0)
                weighted_sum += weight * ratio
                total_weight += weight

        if total_weight == 0:
            return 50

        score = int(round(weighted_sum / total_weight * 100))
        return max(0, min(100, score))

    async def _ai_analyze(
        self,
        user: User | None,
        target_position: str,
        target_company_tier: str,
        dimensions: list,
        target_scores: dict[str, int],
        job_requirements: list[JobRequirement],
    ) -> dict:
        """调用 AI 进行深度差距分析并生成改进建议"""

        # 构建用户画像
        profile = user.profile if user else None
        user_info_parts = []
        if profile:
            if profile.school:
                user_info_parts.append(f"学校: {profile.school}")
            if profile.school_tier:
                user_info_parts.append(f"学校档次: {profile.school_tier}")
            if profile.degree:
                user_info_parts.append(f"学历: {profile.degree}")
            if profile.major:
                user_info_parts.append(f"专业: {profile.major}")
            if profile.internship_count:
                user_info_parts.append(f"实习经历: {profile.internship_count}段")
        user_profile_text = "\n".join(user_info_parts) if user_info_parts else "暂无用户档案信息"

        # 构建岗位门槛参考
        jr_text = ""
        if job_requirements:
            for jr in job_requirements[:3]:  # 最多取3条
                jr_text += f"\n- {jr.position_name}（{jr.company_name or jr.company_tier}）："
                if jr.skill_requirements:
                    jr_text += f"\n  技能要求: {jr.skill_requirements}"
                if jr.education_requirement:
                    jr_text += f"\n  学历要求: {jr.education_requirement}"
                if jr.experience_requirement:
                    jr_text += f"\n  经验要求: {jr.experience_requirement}"
                if jr.bonus_items:
                    jr_text += f"\n  加分项: {jr.bonus_items}"
        if not jr_text:
            jr_text = "（未找到匹配的岗位门槛数据，请根据通用标准评估）"

        # 构建自评数据
        self_assessment = []
        for d in dimensions:
            label = DIMENSION_LABELS.get(d.dimension, d.dimension)
            target = target_scores.get(d.dimension, 5)
            gap = max(0, target - d.score)
            self_assessment.append(
                f"- {label} / {d.sub_dimension}: 自评{d.score}分, "
                f"目标{target}分, 差距{gap}分"
            )
        self_assessment_text = "\n".join(self_assessment)

        # AI 提示词
        prompt = f"""你是一位资深的互联网行业求职顾问，请根据以下信息进行求职差距诊断分析。

## 用户画像
{user_profile_text}

## 目标岗位
- 岗位方向: {target_position}
- 企业梯度: {target_company_tier}

## 岗位门槛参考
{jr_text}

## 自评数据（满分10分）
{self_assessment_text}

## 任务
请以 JSON 格式返回诊断结果（只返回 JSON，不要包含其他文字）：

```json
{{
  "target_scores": {{
    "computer_basic": <目标分>,
    "coding": <目标分>,
    "project": <目标分>,
    "architecture": <目标分>,
    "soft_skill": <目标分>
  }},
  "gap_analysis": [
    {{
      "dimension": "<维度key>",
      "sub_dimension": "<子维度名称>",
      "gap_level": "critical|moderate|none",
      "analysis": "<差距分析文字>"
    }}
  ],
  "suggested_weeks": <建议冲刺周数，整数>,
  "improvement_plan": [
    {{
      "dimension": "<维度key>",
      "suggestion": "<具体可操作的改进建议>",
      "priority": "high|medium|low"
    }}
  ],
  "changable_items": ["<可改变的短板>"],
  "unchangable_items": ["<不可改变的硬性短板>"],
  "overall_summary": "<整体总结建议，200字以内>"
}}
```

要求：
1. 客观评价，不要过度乐观或悲观
2. 改进建议要具体可操作（如"刷LeetCode中等难度题30道"而非"提高编程能力"）
3. 大厂目标分通常为 7-8 分，中厂 5-7 分，小厂 3-5 分
4. 学校档次、学历、毕业时间通常为不可改变项；技能类为可改变项
5. gap_level: gap>=3 为 critical, gap=1-2 为 moderate, gap<=0 为 none"""

        try:
            result = await asyncio.to_thread(self._invoke_llm, prompt)
            return result
        except Exception as e:
            logger.error(f"AI 诊断分析失败: {e}")
            # 降级：返回基础分析结果
            return self._fallback_analysis(dimensions, target_scores)

    def _invoke_llm(self, prompt: str) -> dict:
        """同步调用 LLM（在 asyncio.to_thread 中执行）"""
        llm = get_llm(streaming=False)
        # 诊断/报告类使用 temperature=0.3
        llm.temperature = 0.3
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        return self._parse_ai_response(content)

    def _parse_ai_response(self, content: str) -> dict:
        """从 AI 回复中提取 JSON"""
        # 尝试匹配 ```json ... ``` 或直接的 JSON
        json_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", content)
        if json_match:
            json_str = json_match.group(1)
        else:
            # 尝试匹配整个响应作为一个 JSON 对象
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

    def _fallback_analysis(
        self, dimensions: list, target_scores: dict[str, int]
    ) -> dict:
        """AI 调用失败时的降级分析"""
        improvement_plan = []
        changable_items = []
        unchangable_items = []

        for d in dimensions:
            target = target_scores.get(d.dimension, 5)
            gap = max(0, target - d.score)
            label = DIMENSION_LABELS.get(d.dimension, d.dimension)
            is_changable = self._is_changable(d.dimension, d.sub_dimension)

            if gap > 0:
                if is_changable:
                    changable_items.append(d.sub_dimension)
                else:
                    unchangable_items.append(d.sub_dimension)

                priority = "high" if gap >= 3 else "medium" if gap >= 1 else "low"
                improvement_plan.append({
                    "dimension": d.dimension,
                    "suggestion": f"建议针对「{d.sub_dimension}」进行专项提升，目标提高{gap}分",
                    "priority": priority,
                })

        # 估算建议周数：每个高优先级缺口约需 2-3 周
        high_count = sum(1 for item in improvement_plan if item["priority"] == "high")
        medium_count = sum(1 for item in improvement_plan if item["priority"] == "medium")
        suggested_weeks = high_count * 3 + medium_count * 2

        return {
            "improvement_plan": improvement_plan,
            "suggested_weeks": suggested_weeks,
            "changable_items": changable_items,
            "unchangable_items": unchangable_items,
            "overall_summary": "请根据各维度差距制定针对性提升计划。",
        }
