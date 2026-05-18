"""用户信息服务：个人信息 CRUD、数据脱敏"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.user import User, UserProfile
from app.utils.mask import mask_email, mask_name, mask_phone


class UserService:
    def __init__(self, db: AsyncSession):
        self.db = db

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
