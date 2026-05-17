"""面试答题训练服务：STAR/DPPS 框架完整性检测、缺失环节标注、话术优化建议（AI 驱动）"""

from sqlalchemy.ext.asyncio import AsyncSession


class MockAnswerService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_frameworks(self):
        ...

    async def evaluate(self, user_id: int, question: str, framework: str, answer: str):
        ...

    async def history(self, user_id: int):
        ...

    async def growth_curve(self, user_id: int):
        ...
