"""数据看板服务：多维度成长曲线聚合、训练完成度计算、路径进度计算"""

from sqlalchemy.ext.asyncio import AsyncSession


class DashboardService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def growth_curve(self, user_id: int, metric_type: str | None = None, days: int = 90):
        ...

    async def training_stats(self, user_id: int):
        ...

    async def path_progress(self, user_id: int):
        ...
