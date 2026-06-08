"""用户反馈服务"""

from sqlalchemy.ext.asyncio import AsyncSession


class FeedbackService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # TODO: 实现反馈业务逻辑
    # - create_feedback(user_id, req) -> Feedback
    # - list_user_feedbacks(user_id, page, size, feedback_type, status) -> (list, total)
    # - get_feedback(feedback_id, user_id=None) -> Feedback | None
    # - list_all_feedbacks(page, size, feedback_type, status, keyword) -> (list, total)
    # - update_status(feedback_id, status) -> Feedback
    # - reply_feedback(feedback_id, admin_id, reply) -> Feedback
    # - get_stats() -> dict
