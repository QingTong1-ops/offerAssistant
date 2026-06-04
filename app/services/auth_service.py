"""认证服务：注册、登录、验证码、token 签发/刷新"""

import logging
import random
import re
import time

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.schemas.auth import CodeLoginRequest, SendCodeRequest
from app.schemas.user import LoginRequest, RegisterRequest, TokenResponse
from app.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.utils.code_store import code_store
from app.utils.email import email_client
from app.utils.sms import sms_client

logger = logging.getLogger(__name__)


def _generate_code() -> str:
    return f"{random.randint(100000, 999999)}"


# ---- 验证码存储（Redis 优先，内存兜底）----
CODE_EXPIRE_SECONDS = 300
_fallback_store: dict[str, tuple[str, float]] = {}


async def _set_code(account: str, code: str) -> None:
    if code_store:
        await code_store.set_code(account, code)
    else:
        _fallback_store[account] = (code, time.time() + CODE_EXPIRE_SECONDS)


async def _verify_and_consume_code(account: str, code: str) -> bool:
    if code_store:
        return await code_store.verify_and_consume(account, code)
    entry = _fallback_store.get(account)
    if not entry:
        return False
    stored_code, expires_at = entry
    if time.time() > expires_at:
        del _fallback_store[account]
        return False
    if stored_code != code:
        return False
    del _fallback_store[account]
    return True


class ServiceException(Exception):
    """业务异常，由路由层捕获转换为 ApiResponse"""

    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _is_phone(account: str) -> bool:
        return bool(re.fullmatch(r"1[3-9]\d{9}", account))

    @staticmethod
    def _is_email(account: str) -> bool:
        return bool(re.fullmatch(r"[^@]+@[^@]+\.[^@]+", account))

    async def _find_user_by_account(self, account: str) -> User | None:
        result = await self.db.execute(
            select(User).where(or_(User.phone == account, User.email == account))
        )
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # 注册
    # ------------------------------------------------------------------
    async def register(self, req: RegisterRequest) -> TokenResponse:
        if req.register_type not in ("phone", "email"):
            raise ServiceException(40002, "register_type 必须为 phone 或 email")

        if req.register_type == "phone":
            if not self._is_phone(req.account):
                raise ServiceException(40001, "手机号格式不正确")
            result = await self.db.execute(select(User).where(User.phone == req.account))
        else:
            if not self._is_email(req.account):
                raise ServiceException(40001, "邮箱格式不正确")
            result = await self.db.execute(select(User).where(User.email == req.account))

        if result.scalar_one_or_none():
            raise ServiceException(40001, "该账号已注册")

        if not await _verify_and_consume_code(req.account, req.code):
            raise ServiceException(40003, "验证码错误或已过期")

        user = User(
            phone=req.account if req.register_type == "phone" else None,
            email=req.account if req.register_type == "email" else None,
            password_hash=hash_password(req.password),
        )
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)

        token = create_access_token({"sub": str(user.id)})
        return TokenResponse(access_token=token)

    # ------------------------------------------------------------------
    # 密码登录
    # ------------------------------------------------------------------
    async def login(self, req: LoginRequest) -> TokenResponse:
        user = await self._find_user_by_account(req.account)
        if not user:
            raise ServiceException(40101, "账号或密码错误")

        if not verify_password(req.password, user.password_hash):
            raise ServiceException(40101, "账号或密码错误")

        if not user.is_active:
            raise ServiceException(40300, "账号已被禁用")

        token = create_access_token({"sub": str(user.id)})
        return TokenResponse(access_token=token)

    # ------------------------------------------------------------------
    # 验证码登录
    # ------------------------------------------------------------------
    async def login_by_code(self, req: CodeLoginRequest) -> TokenResponse:
        user = await self._find_user_by_account(req.account)
        if not user:
            raise ServiceException(40102, "账号不存在，请先注册")

        if not await _verify_and_consume_code(req.account, req.code):
            raise ServiceException(40003, "验证码错误或已过期")

        if not user.is_active:
            raise ServiceException(40300, "账号已被禁用")

        token = create_access_token({"sub": str(user.id)})
        return TokenResponse(access_token=token)

    # ------------------------------------------------------------------
    # 发送验证码
    # ------------------------------------------------------------------
    async def send_code(self, req: SendCodeRequest) -> dict:
        if req.code_type == "register":
            user = await self._find_user_by_account(req.account)
            if user:
                raise ServiceException(40001, "该账号已注册，请直接登录")
        elif req.code_type == "login":
            user = await self._find_user_by_account(req.account)
            if not user:
                raise ServiceException(40102, "账号不存在，请先注册")
        else:
            raise ServiceException(40002, "code_type 必须为 register 或 login")

        code = _generate_code()
        await _set_code(req.account, code)

        is_phone = self._is_phone(req.account)
        is_email = self._is_email(req.account)

        if is_phone and sms_client:
            sent = await sms_client.send_code(req.account, code)
            if not sent:
                raise ServiceException(50000, "短信发送失败，请稍后重试")
        elif is_email and email_client:
            sent = await email_client.send_code(req.account, code)
            if not sent:
                raise ServiceException(50000, "邮件发送失败，请稍后重试")
        else:
            # 开发环境兜底：打印到控制台
            logger.warning(f"[DEV] 验证码已发送到 {req.account}，验证码为: {code}")

        return {"account": req.account, "sent": True}

    # ------------------------------------------------------------------
    # 刷新 Token
    # ------------------------------------------------------------------
    async def refresh_token(self, token: str) -> TokenResponse:
        try:
            payload = decode_access_token(token)
        except Exception:
            raise ServiceException(40100, "Token 无效或已过期")

        user_id = payload.get("sub")
        if not user_id:
            raise ServiceException(40100, "Token 无效或已过期")

        user = await self.db.get(User, int(user_id))
        if not user:
            raise ServiceException(40100, "用户不存在")
        if not user.is_active:
            raise ServiceException(40300, "账号已被禁用")

        new_token = create_access_token({"sub": str(user.id)})
        return TokenResponse(access_token=new_token)
