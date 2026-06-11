"""用户反馈服务：创建反馈、列表查询、管理员处理、统计"""

import json
from datetime import datetime

from sqlalchemy import select, func, and_, cast, Date
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.feedback import Feedback, FeedbackType, FeedbackStatus
from app.models.user import User
from app.schemas.feedback import (
    FeedbackCreateRequest,
    FeedbackResponse,
    FeedbackStatusRequest,
    FeedbackReplyRequest,
    FeedbackStatsResponse,
    AdminFeedbackResponse,
    FeedbackUser,
)


def _parse_images(images_str: str | None) -> list[str] | None:
    """将数据库中 JSON 字符串转为列表"""
    if not images_str:
        return None
    try:
        return json.loads(images_str)
    except (json.JSONDecodeError, TypeError):
        return None


def _feedback_to_response(feedback: Feedback) -> FeedbackResponse:
    """ORM → Pydantic 响应转换"""
    return FeedbackResponse(
        id=feedback.id,
        type=feedback.type,
        title=feedback.title,
        content=feedback.content,
        images=_parse_images(feedback.images),
        status=feedback.status,
        admin_reply=feedback.admin_reply,
        created_at=feedback.created_at,
        replied_at=feedback.replied_at,
    )


class FeedbackService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_feedback(self, user_id: int, req: FeedbackCreateRequest) -> FeedbackResponse:
        """创建反馈。Demo 阶段暂不限制提交次数"""

        # 序列化 images 为 JSON 字符串
        images_json = json.dumps(req.images) if req.images else None

        feedback = Feedback(
            user_id=user_id,
            type=req.type,
            title=req.title,
            content=req.content,
            images=images_json,
            app_version=req.app_version,
            device_info=req.device_info,
            status=FeedbackStatus.PENDING.value,
        )
        self.db.add(feedback)
        await self.db.commit()
        await self.db.refresh(feedback)
        return _feedback_to_response(feedback)

    async def list_user_feedbacks(
        self,
        user_id: int,
        page: int = 1,
        size: int = 20,
        feedback_type: str | None = None,
        status: str | None = None,
    ) -> tuple[list[FeedbackResponse], int]:
        """用户查看自己的反馈列表"""
        # 构建查询条件
        conditions = [Feedback.user_id == user_id]
        if feedback_type:
            conditions.append(Feedback.type == feedback_type)
        if status:
            conditions.append(Feedback.status == status)

        # 总数
        count_query = select(func.count()).select_from(Feedback).where(and_(*conditions))
        total = await self.db.scalar(count_query) or 0

        # 分页数据
        data_query = (
            select(Feedback)
            .where(and_(*conditions))
            .order_by(Feedback.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        result = await self.db.execute(data_query)
        feedbacks = result.scalars().all()

        return [_feedback_to_response(f) for f in feedbacks], total

    async def get_feedback(
        self, feedback_id: int, user_id: int | None = None
    ) -> FeedbackResponse | None:
        """获取反馈详情。user_id 不为 None 时校验归属"""
        query = select(Feedback).where(Feedback.id == feedback_id)
        result = await self.db.execute(query)
        feedback = result.scalar_one_or_none()

        if not feedback:
            return None
        if user_id is not None and feedback.user_id != user_id:
            return None  # 无权查看

        return _feedback_to_response(feedback)

    async def delete_feedback(self, feedback_id: int, user_id: int) -> None:
        """用户删除自己的反馈。校验归属，已回复的反馈不可删除"""
        query = select(Feedback).where(Feedback.id == feedback_id)
        result = await self.db.execute(query)
        feedback = result.scalar_one_or_none()

        if not feedback:
            raise ValueError("反馈不存在")
        if feedback.user_id != user_id:
            raise ValueError("无权删除他人反馈")
        if feedback.admin_reply:
            raise ValueError("已回复的反馈不可删除")

        await self.db.delete(feedback)
        await self.db.commit()

    async def get_feedback_for_admin(self, feedback_id: int) -> AdminFeedbackResponse | None:
        """管理员获取反馈详情（含用户信息）"""
        from sqlalchemy.orm import selectinload

        query = (
            select(Feedback)
            .options(selectinload(Feedback.user).selectinload(User.profile))
            .where(Feedback.id == feedback_id)
        )
        result = await self.db.execute(query)
        feedback = result.scalar_one_or_none()

        if not feedback:
            return None

        user_info = None
        if feedback.user:
            user_info = FeedbackUser(
                id=feedback.user.id,
                phone=feedback.user.phone,
                email=feedback.user.email,
                name=feedback.user.profile.name if feedback.user.profile else None,
                avatar_url=feedback.user.profile.avatar_url if feedback.user.profile else None,
            )

        return AdminFeedbackResponse(
            id=feedback.id,
            type=feedback.type,
            title=feedback.title,
            content=feedback.content,
            images=_parse_images(feedback.images),
            status=feedback.status,
            admin_reply=feedback.admin_reply,
            created_at=feedback.created_at,
            replied_at=feedback.replied_at,
            user=user_info,
        )
    async def list_all_feedbacks(
        self,
        page: int = 1,
        size: int = 20,
        feedback_type: str | None = None,
        status: str | None = None,
        keyword: str | None = None,
    ) -> tuple[list[FeedbackResponse], int]:
        """管理员查看全部反馈，支持多条件筛选"""
        conditions = []
        if feedback_type:
            conditions.append(Feedback.type == feedback_type)
        if status:
            conditions.append(Feedback.status == status)
        if keyword:
            conditions.append(
                Feedback.title.contains(keyword) | Feedback.content.contains(keyword)
            )

        count_query = select(func.count()).select_from(Feedback)
        if conditions:
            count_query = count_query.where(and_(*conditions))
        total = await self.db.scalar(count_query) or 0

        data_query = (
            select(Feedback)
            .order_by(Feedback.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        if conditions:
            data_query = data_query.where(and_(*conditions))
        result = await self.db.execute(data_query)
        feedbacks = result.scalars().all()

        return [_feedback_to_response(f) for f in feedbacks], total

    async def update_status(self, feedback_id: int, status: str) -> FeedbackResponse:
        """管理员更新反馈状态"""
        # 校验状态值
        valid_statuses = [s.value for s in FeedbackStatus]
        if status not in valid_statuses:
            raise ValueError(f"无效的状态值，允许: {valid_statuses}")

        query = select(Feedback).where(Feedback.id == feedback_id)
        result = await self.db.execute(query)
        feedback = result.scalar_one_or_none()

        if not feedback:
            raise ValueError("反馈不存在")

        feedback.status = status
        await self.db.commit()
        await self.db.refresh(feedback)
        return _feedback_to_response(feedback)

    async def reply_feedback(
        self, feedback_id: int, admin_id: int, reply: str
    ) -> FeedbackResponse:
        """管理员回复反馈，自动将状态改为 reviewing（若当前为 pending）"""
        query = select(Feedback).where(Feedback.id == feedback_id)
        result = await self.db.execute(query)
        feedback = result.scalar_one_or_none()

        if not feedback:
            raise ValueError("反馈不存在")

        feedback.admin_reply = reply
        feedback.replied_by = admin_id
        feedback.replied_at = datetime.now()

        # 若当前为 pending，自动切换为 reviewing
        if feedback.status == FeedbackStatus.PENDING.value:
            feedback.status = FeedbackStatus.REVIEWING.value

        await self.db.commit()
        await self.db.refresh(feedback)
        return _feedback_to_response(feedback)

    async def get_stats(self) -> FeedbackStatsResponse:
        """反馈统计：各状态数量、各类型数量、近 7 天趋势"""
        # 总数
        total = await self.db.scalar(
            select(func.count()).select_from(Feedback)
        ) or 0

        # 按状态统计
        status_counts = {}
        for s in FeedbackStatus:
            count = await self.db.scalar(
                select(func.count()).select_from(Feedback).where(
                    Feedback.status == s.value
                )
            ) or 0
            status_counts[s.value] = count

        # 按类型统计
        type_counts = {}
        for t in FeedbackType:
            count = await self.db.scalar(
                select(func.count()).select_from(Feedback).where(
                    Feedback.type == t.value
                )
            ) or 0
            type_counts[t.value] = count

        return FeedbackStatsResponse(
            total=total,
            pending=status_counts.get("pending", 0),
            reviewing=status_counts.get("reviewing", 0),
            resolved=status_counts.get("resolved", 0),
            declined=status_counts.get("declined", 0),
            by_type=type_counts,
        )
