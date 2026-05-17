"""路径规划服务：主路径+备选路径生成、周任务拆分（AI 驱动）、资源推荐"""

from sqlalchemy.ext.asyncio import AsyncSession


class LearningPathService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def generate_path(self, user_id: int, diagnosis_id: int):
        ...

    async def list_paths(self, user_id: int):
        ...

    async def get_path(self, user_id: int, path_id: int):
        ...

    async def complete_task(self, user_id: int, path_id: int, task_id: int):
        ...

    async def list_resources(self, direction: str | None = None, topic: str | None = None):
        ...

    async def recommend_resources(self, user_id: int):
        ...
