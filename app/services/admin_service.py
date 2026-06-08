"""管理后台服务：管理员登录认证、用户量/活跃度统计、学期/内容更新"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin import Admin
from app.models.diagnosis import DiagnosisRecord
from app.models.interview import InterviewRecord
from app.models.job_requirement import JobRequirement
from app.models.question import Question
from app.models.user import User, UserProfile
from app.schemas.admin import (
    AdminDashboardResponse,
    AdminLoginResponse,
    UserListItem,
    UserStatsResponse,
)
from app.security import create_access_token, verify_password


class AdminService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def login(self, username: str, password: str) -> AdminLoginResponse:
        result = await self.db.execute(
            select(Admin).where(Admin.username == username)
        )
        admin = result.scalar_one_or_none()

        if not admin or not verify_password(password, admin.password_hash):
            return None

        if not admin.is_active:
            return None

        token = create_access_token(data={"sub": str(admin.id), "role": admin.role})
        return AdminLoginResponse(access_token=token)

    async def user_stats(self) -> UserStatsResponse:
        now = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = today_start - timedelta(days=today_start.weekday())

        total_users = await self.db.scalar(
            select(func.count()).select_from(User)
        ) or 0

        active_users_today = await self.db.scalar(
            select(func.count()).select_from(User).where(
                User.updated_at >= today_start
            )
        ) or 0

        new_users_this_week = await self.db.scalar(
            select(func.count()).select_from(User).where(
                User.created_at >= week_start
            )
        ) or 0

        return UserStatsResponse(
            total_users=total_users,
            active_users_today=active_users_today,
            new_users_this_week=new_users_this_week,
        )

    async def list_users(
        self, page: int = 1, size: int = 20, keyword: str | None = None
    ) -> tuple[list[UserListItem], int]:
        query = select(User, UserProfile).outerjoin(
            UserProfile, User.id == UserProfile.user_id
        )

        if keyword:
            query = query.where(
                (User.phone.contains(keyword))
                | (User.email.contains(keyword))
                | (UserProfile.name.contains(keyword))
            )

        count_query = select(func.count()).select_from(User)
        if keyword:
            count_query = count_query.outerjoin(
                UserProfile, User.id == UserProfile.user_id
            ).where(
                (User.phone.contains(keyword))
                | (User.email.contains(keyword))
                | (UserProfile.name.contains(keyword))
            )

        total = await self.db.scalar(count_query) or 0

        query = query.order_by(User.created_at.desc())
        query = query.offset((page - 1) * size).limit(size)

        result = await self.db.execute(query)
        rows = result.all()

        items = []
        for row in rows:
            user = row[0]
            profile = row[1]
            items.append(UserListItem(
                id=user.id,
                phone=user.phone,
                email=user.email,
                is_active=user.is_active,
                created_at=user.created_at.strftime("%Y-%m-%d %H:%M:%S") if user.created_at else None,
                name=profile.name if profile else None,
                school=profile.school if profile else None,
                target_position=profile.target_position if profile else None,
            ))

        return items, total

    async def dashboard(self) -> AdminDashboardResponse:
        now = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = today_start - timedelta(days=today_start.weekday())

        total_users = await self.db.scalar(
            select(func.count()).select_from(User)
        ) or 0

        active_users_today = await self.db.scalar(
            select(func.count()).select_from(User).where(
                User.updated_at >= today_start
            )
        ) or 0

        new_users_this_week = await self.db.scalar(
            select(func.count()).select_from(User).where(
                User.created_at >= week_start
            )
        ) or 0

        total_interview_records = await self.db.scalar(
            select(func.count()).select_from(InterviewRecord)
        ) or 0

        total_diagnosis_records = await self.db.scalar(
            select(func.count()).select_from(DiagnosisRecord)
        ) or 0

        total_questions = await self.db.scalar(
            select(func.count()).select_from(Question).where(Question.is_active == True)
        ) or 0

        return AdminDashboardResponse(
            total_users=total_users,
            active_users_today=active_users_today,
            new_users_this_week=new_users_this_week,
            total_interview_records=total_interview_records,
            total_diagnosis_records=total_diagnosis_records,
            total_questions=total_questions,
        )

    async def update_semester(self, semester: str) -> int:
        result = await self.db.execute(
            update(JobRequirement)
            .where(JobRequirement.is_active == True)
            .values(semester=semester)
        )
        await self.db.commit()
        return result.rowcount
