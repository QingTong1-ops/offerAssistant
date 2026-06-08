"""面试答题训练服务：STAR/DPPS 框架完整性检测、缺失环节标注、话术优化建议（AI 驱动）"""

import json
from datetime import datetime, timedelta

from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview import InterviewFramework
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
        
        # 精确匹配
        for fw in frameworks:
            if fw["name"] == framework:
                framework_info = fw
                break
        
        # 包含匹配（如 "STAR" 匹配 "STAR 法则"）
        if not framework_info:
            for fw in frameworks:
                if framework in fw["name"] or fw["name"] in framework:
                    framework_info = fw
                    break
        
        # 大小写不敏感匹配
        if not framework_info:
            framework_upper = framework.upper()
            for fw in frameworks:
                if framework_upper in fw["name"].upper():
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

        return result

    async def history(self, user_id: int) -> list[dict]:
        """获取历史模拟答题记录"""
        return []

    async def growth_curve(self, user_id: int) -> dict:
        """获取成长曲线"""
        return {
            "metric_type": "expression_completeness",
            "data_points": [],
        }