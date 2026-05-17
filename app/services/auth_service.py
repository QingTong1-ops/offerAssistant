"""认证服务：注册、登录、验证码、token 签发/刷新"""

from sqlalchemy.ext.asyncio import AsyncSession


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def register(self, req):
        ...

    async def login(self, req):
        ...

    async def login_by_code(self, req):
        ...

    async def send_code(self, req):
        ...

    async def refresh_token(self, token: str):
        ...
