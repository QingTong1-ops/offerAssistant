"""岗位门槛库服务：门槛数据查询、筛选、匹配"""

from sqlalchemy.ext.asyncio import AsyncSession


class JobRequirementService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_requirements(self, direction: str | None = None, tier: str | None = None):
        ...

    async def get_requirement(self, requirement_id: int):
        ...

    async def create_requirement(self, req):
        ...

    async def update_requirement(self, requirement_id: int, req):
        ...

    async def delete_requirement(self, requirement_id: int):
        ...
