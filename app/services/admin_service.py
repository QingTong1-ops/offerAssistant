"""管理后台服务：管理员登录认证、用户量/活跃度统计、学期/内容更新"""

from sqlalchemy.ext.asyncio import AsyncSession


class AdminService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def login(self, username: str, password: str):
        ...

    async def user_stats(self):
        ...

    async def list_users(self, page: int = 1, size: int = 20):
        ...

    async def dashboard(self):
        ...

    async def update_semester(self, semester: str):
        ...
