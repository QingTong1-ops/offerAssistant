"""用户信息服务：个人信息 CRUD、数据脱敏"""

from sqlalchemy.ext.asyncio import AsyncSession


class UserService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_profile(self, user_id: int):
        ...

    async def update_profile(self, user_id: int, req):
        ...

    async def get_masked_profile(self, user_id: int):
        ...
