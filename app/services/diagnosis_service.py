"""诊断服务：五维评分计算、差距分析、可改变/不可改变项分类（AI 驱动）"""

from sqlalchemy.ext.asyncio import AsyncSession


class DiagnosisService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def submit(self, user_id: int, req):
        ...

    async def list_reports(self, user_id: int):
        ...

    async def get_report(self, user_id: int, report_id: int):
        ...

    async def cognitive_acknowledge(self, user_id: int, report_id: int):
        ...
