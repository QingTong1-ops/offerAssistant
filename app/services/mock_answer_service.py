"""面试答题训练服务：STAR/DPPS 框架完整性检测、缺失环节标注、话术优化建议（AI 驱动）"""

import json

from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview import InterviewFramework
from app.models.mock_answer import MockAnswerRecord
from app.utils.llm import get_llm


class MockAnswerService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------
    # 框架
    # ------------------------------------------------------------------
    async def list_frameworks(self) -> list[dict]:
        """获取答题框架列表"""
        query = select(InterviewFramework).where(
            or_(
                InterviewFramework.is_active == True,  # noqa: E712
                InterviewFramework.is_active == None,  # noqa: E711
            )
        )
        result = await self.db.execute(query)
        frameworks = result.scalars().all()

        return [
            {
                "id": fw.id,
                "name": fw.name,
                "description": fw.description,
                "steps": json.loads(fw.steps) if fw.steps else [],
            }
            for fw in frameworks
        ]

    async def _resolve_framework(
        self, framework_name: str
    ) -> dict | None:
        """根据名称查找框架（三级匹配：精确 → 包含 → 大小写不敏感）"""
        frameworks = await self.list_frameworks()

        for fw in frameworks:
            if fw["name"] == framework_name:
                return fw
        for fw in frameworks:
            if framework_name in fw["name"] or fw["name"] in framework_name:
                return fw
        upper = framework_name.upper()
        for fw in frameworks:
            if upper in fw["name"].upper():
                return fw
        return None

    # ------------------------------------------------------------------
    # 评估
    # ------------------------------------------------------------------
    async def generate_question(
        self, framework: str, requirements: str
    ) -> dict:
        """AI 根据框架和用户要求生成面试题"""
        framework_info = await self._resolve_framework(framework)

        if not framework_info:
            raise ValueError(f"框架 {framework} 不存在")

        steps = framework_info["steps"]
        steps_str = "\n".join(
            [f"{i + 1}. {step}" for i, step in enumerate(steps)]
        )
        requirements_text = (
            f"\n## 用户要求\n请围绕以下技术领域/方向生成面试题：{requirements}"
            if requirements.strip()
            else ""
        )

        llm = get_llm(streaming=False)

        prompt = f"""你是一位资深技术面试官，需要为候选人设计一道高质量的面试题。

## 答题框架：{framework}
框架步骤：
{steps_str}
{requirements_text}

## 要求
1. 题目应为开放式问题，适合用 {framework} 框架回答
2. 题目应有足够的深度，能考察候选人的真实水平
3. 题目应结合用户要求的技术方向（如果有）
4. 只返回题目本身，不要包含任何解释、分析或额外内容

请直接返回面试题目（一句话或一小段）："""

        response = llm.invoke(prompt)
        return {"question": response.content.strip()}

    # ------------------------------------------------------------------
    # 评估
    # ------------------------------------------------------------------
    async def evaluate(
        self, user_id: int, question: str, framework: str, answer: str
    ) -> dict:
        """AI 评估回答的框架完整度，并持久化记录"""
        framework_info = await self._resolve_framework(framework)

        if not framework_info:
            raise ValueError(f"框架 {framework} 不存在")

        steps = framework_info["steps"]
        steps_str = "\n".join(
            [f"{i + 1}. {step}" for i, step in enumerate(steps)]
        )

        llm = get_llm(streaming=False)

        prompt = f"""你是一位专业的面试评估专家。请根据以下答题框架评估用户的回答完整度。

## 面试问题
{question}

## 答题框架：{framework}
框架步骤：
{steps_str}

## 用户回答
{answer}

请评估用户的回答是否覆盖了框架的所有步骤，并给出以下信息：

1. **完整度评分**（0-100分）：根据框架步骤的覆盖程度评分
2. **缺失环节**：列出用户回答中缺失或不够充分的框架步骤
3. **优化建议**：针对缺失环节给出具体的改进建议
4. **优化后的回答**：给出一个符合框架的完整回答示例

请以以下 JSON 格式返回结果（不要包含任何其他文字）：
{{
    "completeness_score": <数字>,
    "missing_parts": ["<缺失的步骤1>", "<缺失的步骤2>"],
    "suggestions": ["<建议1>", "<建议2>"],
    "optimized_answer": "<完整的优化回答>"
}}
"""

        response = llm.invoke(prompt)
        content = response.content

        try:
            result = json.loads(content)
        except json.JSONDecodeError:
            result = {
                "completeness_score": 60,
                "missing_parts": ["无法解析AI响应"],
                "suggestions": ["请重新提交评估请求"],
                "optimized_answer": answer,
            }

        # 持久化
        record = MockAnswerRecord(
            user_id=user_id,
            framework_id=framework_info["id"],
            question=question,
            answer=answer,
            completeness_score=result["completeness_score"],
            missing_parts=json.dumps(
                result.get("missing_parts", []), ensure_ascii=False
            ),
            suggestions=json.dumps(
                result.get("suggestions", []), ensure_ascii=False
            ),
            optimized_answer=result.get("optimized_answer", ""),
        )
        self.db.add(record)
        await self.db.commit()

        return result

    # ------------------------------------------------------------------
    # 历史
    # ------------------------------------------------------------------
    async def history(self, user_id: int) -> list[dict]:
        """获取历史模拟答题记录（按时间倒序）"""
        query = (
            select(MockAnswerRecord, InterviewFramework.name)
            .join(
                InterviewFramework,
                MockAnswerRecord.framework_id == InterviewFramework.id,
            )
            .where(MockAnswerRecord.user_id == user_id)
            .order_by(MockAnswerRecord.created_at.desc())
        )
        result = await self.db.execute(query)
        rows = result.all()

        return [
            {
                "id": record.id,
                "question": record.question,
                "framework": framework_name,
                "answer": record.answer,
                "completeness_score": record.completeness_score,
                "created_at": record.created_at.isoformat()
                if record.created_at
                else "",
            }
            for record, framework_name in rows
        ]

    # ------------------------------------------------------------------
    # 成长曲线
    # ------------------------------------------------------------------
    async def growth_curve(self, user_id: int) -> dict:
        """获取表达完整度成长曲线（按日期聚合平均分）"""
        query = (
            select(
                func.date(MockAnswerRecord.created_at).label("date"),
                func.avg(MockAnswerRecord.completeness_score).label("avg"),
            )
            .where(MockAnswerRecord.user_id == user_id)
            .group_by(func.date(MockAnswerRecord.created_at))
            .order_by(func.date(MockAnswerRecord.created_at).asc())
        )
        result = await self.db.execute(query)
        rows = result.all()

        data_points = [
            {"date": str(row.date), "value": round(row.avg)}
            for row in rows
        ]

        return {
            "metric_type": "expression_completeness",
            "data_points": data_points,
        }
