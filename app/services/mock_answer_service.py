"""面试答题训练服务：STAR/DPPS 框架完整性检测、缺失环节标注、话术优化建议（AI 驱动）"""

import json
from datetime import datetime, timedelta

from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview import InterviewFramework
from app.models.mock_answer import MockAnswerRecord
from app.utils.llm import get_llm


class MockAnswerService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_frameworks(self) -> list[dict]:
        """获取答题框架列表"""
        query = select(InterviewFramework).where(InterviewFramework.is_active == True)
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

    async def evaluate(
        self, user_id: int, question: str, framework: str, answer: str
    ) -> dict:
        """AI评估回答的框架完整度"""
        frameworks = await self.list_frameworks()
        framework_info = None
        for fw in frameworks:
            if fw["name"] == framework:
                framework_info = fw
                break

        if not framework_info:
            raise ValueError(f"框架 {framework} 不存在")

        steps = framework_info["steps"]
        steps_str = "\n".join([f"{i+1}. {step}" for i, step in enumerate(steps)])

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
{
    "completeness_score": <数字>,
    "missing_parts": ["<缺失的步骤1>", "<缺失的步骤2>"],
    "suggestions": ["<建议1>", "<建议2>"],
    "optimized_answer": "<完整的优化回答>"
}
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

        record = MockAnswerRecord(
            user_id=user_id,
            framework_id=framework_info["id"],
            question=question,
            answer=answer,
            completeness_score=result.get("completeness_score", 60),
            missing_parts=json.dumps(result.get("missing_parts", []), ensure_ascii=False),
            suggestions=json.dumps(result.get("suggestions", []), ensure_ascii=False),
            optimized_answer=result.get("optimized_answer", ""),
        )
        self.db.add(record)
        await self.db.commit()

        return result

    async def history(self, user_id: int) -> list[dict]:
        """获取历史模拟答题记录"""
        query = (
            select(MockAnswerRecord, InterviewFramework.name)
            .join(InterviewFramework, MockAnswerRecord.framework_id == InterviewFramework.id)
            .where(MockAnswerRecord.user_id == user_id)
            .order_by(MockAnswerRecord.created_at.desc())
        )
        result = await self.db.execute(query)
        rows = result.all()

        return [
            {
                "id": record.id,
                "question": record.question,
                "answer": record.answer,
                "framework": fw_name,
                "completeness_score": record.completeness_score,
                "missing_parts": json.loads(record.missing_parts) if record.missing_parts else [],
                "suggestions": json.loads(record.suggestions) if record.suggestions else [],
                "optimized_answer": record.optimized_answer,
                "created_at": record.created_at.strftime("%Y-%m-%d %H:%M:%S") if record.created_at else None,
            }
            for record, fw_name in rows
        ]

    async def growth_curve(self, user_id: int) -> dict:
        """获取成长曲线 — 按天聚合平均完整度分数"""
        query = (
            select(
                func.date(MockAnswerRecord.created_at).label("date"),
                func.avg(MockAnswerRecord.completeness_score).label("avg_score"),
            )
            .where(MockAnswerRecord.user_id == user_id)
            .group_by(func.date(MockAnswerRecord.created_at))
            .order_by(func.date(MockAnswerRecord.created_at))
        )
        result = await self.db.execute(query)
        rows = result.all()

        return {
            "metric_type": "expression_completeness",
            "data_points": [
                {"date": str(row.date), "score": round(float(row.avg_score))}
                for row in rows
            ],
        }