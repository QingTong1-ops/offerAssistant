"""用户信息服务：个人信息 CRUD、数据脱敏、绑定管理"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.user import User, UserProfile
from app.schemas.user import (
    BindEmailRequest,
    BindPhoneRequest,
    RebindPhoneRequest,
    SendBindCodeRequest,
)
from app.services.auth_service import (
    ServiceException,
    generate_code,
    set_code,
    verify_and_consume_code,
)
from app.utils.email import email_client
from app.utils.mask import mask_email, mask_name, mask_phone

import logging

logger = logging.getLogger(__name__)


class UserService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ------------------------------------------------------------------
    # 资料查询与更新
    # ------------------------------------------------------------------
    async def get_profile(self, user_id: int) -> User | None:
        result = await self.db.execute(
            select(User).where(User.id == user_id).options(selectinload(User.profile))
        )
        return result.scalar_one_or_none()

    async def update_profile(self, user_id: int, req) -> User | None:
        result = await self.db.execute(
            select(User).where(User.id == user_id).options(selectinload(User.profile))
        )
        user = result.scalar_one_or_none()
        if not user:
            return None

        if user.profile is None:
            user.profile = UserProfile(user_id=user_id)
            self.db.add(user.profile)

        update_data = req.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(user.profile, field, value)

        await self.db.commit()
        await self.db.refresh(user.profile)
        return user

    async def update_avatar(self, user_id: int, avatar_url: str):
        result = await self.db.execute(
            select(User).where(User.id == user_id).options(selectinload(User.profile))
        )
        user = result.scalar_one_or_none()
        if not user:
            return None

        if user.profile is None:
            user.profile = UserProfile(user_id=user_id)
            self.db.add(user.profile)

        user.profile.avatar_url = avatar_url
        await self.db.commit()
        await self.db.refresh(user.profile)
        return user

    async def get_masked_profile(self, user_id: int) -> dict | None:
        user = await self.get_profile(user_id)
        if not user:
            return None
        profile = user.profile
        return {
            "phone": mask_phone(user.phone) if user.phone else None,
            "email": mask_email(user.email) if user.email else None,
            "name": mask_name(profile.name) if profile else None,
            "school": profile.school if profile else None,
            "school_tier": profile.school_tier if profile else None,
            "degree": profile.degree if profile else None,
            "major": profile.major if profile else None,
            "graduation_year": profile.graduation_year if profile else None,
            "target_position": profile.target_position if profile else None,
            "target_city": profile.target_city if profile else None,
            "target_company_tier": profile.target_company_tier if profile else None,
            "internship_count": profile.internship_count if profile else 0,
        }

    # ------------------------------------------------------------------
    # 发送绑定验证码
    # ------------------------------------------------------------------
    async def send_bind_code(self, user: User, req: SendBindCodeRequest) -> dict:
        if req.target == "phone":
            # 向用户当前邮箱发送验证码
            if not user.email:
                raise ServiceException(40002, "请先绑定邮箱")
            code = generate_code()
            await set_code(user.email, code)
            if email_client:
                sent = await email_client.send_code(user.email, code)
                if not sent:
                    raise ServiceException(50000, "邮件发送失败，请稍后重试")
            else:
                logger.warning(f"[DEV] 绑定验证码已发送到 {user.email}，验证码为: {code}")
            return {"target": "phone", "sent_to": user.email}

        elif req.target == "email":
            # 向新邮箱发送验证码
            if not req.account:
                raise ServiceException(40001, "请提供新邮箱地址")
            import re
            if not re.fullmatch(r"[^@]+@[^@]+\.[^@]+", req.account):
                raise ServiceException(40001, "邮箱格式不正确")
            result = await self.db.execute(select(User).where(User.email == req.account))
            if result.scalar_one_or_none():
                raise ServiceException(40001, "该邮箱已被其他账号绑定")
            code = generate_code()
            await set_code(req.account, code)
            if email_client:
                sent = await email_client.send_code(req.account, code)
                if not sent:
                    raise ServiceException(50000, "邮件发送失败，请稍后重试")
            else:
                logger.warning(f"[DEV] 绑定验证码已发送到 {req.account}，验证码为: {code}")
            return {"target": "email", "sent_to": req.account}

        else:
            raise ServiceException(40002, "target 必须为 phone 或 email")

    # ------------------------------------------------------------------
    # 绑定手机号
    # ------------------------------------------------------------------
    async def bind_phone(self, user: User, req: BindPhoneRequest) -> User:
        if not user.email:
            raise ServiceException(40002, "请先绑定邮箱")

        # 校验发送到邮箱的验证码
        if not await verify_and_consume_code(user.email, req.code):
            raise ServiceException(40003, "验证码错误或已过期")

        import re
        if not re.fullmatch(r"1[3-9]\d{9}", req.phone):
            raise ServiceException(40001, "手机号格式不正确")

        result = await self.db.execute(select(User).where(User.phone == req.phone))
        if result.scalar_one_or_none():
            raise ServiceException(40001, "该手机号已被其他账号绑定")

        user.phone = req.phone
        await self.db.commit()
        result = await self.db.execute(
            select(User).options(selectinload(User.profile)).where(User.id == user.id)
        )
        return result.scalar_one()

    # ------------------------------------------------------------------
    # 绑定/换绑邮箱
    # ------------------------------------------------------------------
    async def bind_email(self, user: User, req: BindEmailRequest) -> User:
        import re
        if not re.fullmatch(r"[^@]+@[^@]+\.[^@]+", req.email):
            raise ServiceException(40001, "邮箱格式不正确")

        # 校验发送到新邮箱的验证码
        if not await verify_and_consume_code(req.email, req.code):
            raise ServiceException(40003, "验证码错误或已过期")

        result = await self.db.execute(select(User).where(User.email == req.email))
        if result.scalar_one_or_none():
            raise ServiceException(40001, "该邮箱已被其他账号绑定")

        user.email = req.email
        await self.db.commit()
        result = await self.db.execute(
            select(User).options(selectinload(User.profile)).where(User.id == user.id)
        )
        return result.scalar_one()

    # ------------------------------------------------------------------
    # 换绑手机号
    # ------------------------------------------------------------------
    async def rebind_phone(self, user: User, req: RebindPhoneRequest) -> User:
        if not user.email:
            raise ServiceException(40002, "请先绑定邮箱")

        # 校验发送到邮箱的验证码
        if not await verify_and_consume_code(user.email, req.code):
            raise ServiceException(40003, "验证码错误或已过期")

        import re
        if not re.fullmatch(r"1[3-9]\d{9}", req.new_phone):
            raise ServiceException(40001, "手机号格式不正确")

        result = await self.db.execute(select(User).where(User.phone == req.new_phone))
        if result.scalar_one_or_none():
            raise ServiceException(40001, "该手机号已被其他账号绑定")

        user.phone = req.new_phone
        await self.db.commit()
        result = await self.db.execute(
            select(User).options(selectinload(User.profile)).where(User.id == user.id)
        )
        return result.scalar_one()
