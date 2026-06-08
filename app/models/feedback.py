"""用户反馈 ORM 模型"""

import enum

from sqlalchemy import func, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class FeedbackType(str, enum.Enum):
    BUG = "bug"
    FEATURE = "feature"
    EXPERIENCE = "experience"
    OTHER = "other"


class FeedbackStatus(str, enum.Enum):
    PENDING = "pending"
    REVIEWING = "reviewing"
    RESOLVED = "resolved"
    DECLINED = "declined"
    DUPLICATE = "duplicate"


class Feedback(Base):
    __tablename__ = "feedbacks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    type = Column(String(20), nullable=False, default=FeedbackType.OTHER.value, comment="反馈类型：bug/feature/experience/other")
    title = Column(String(100), nullable=False, comment="反馈标题")
    content = Column(Text, nullable=False, comment="反馈正文")
    images = Column(Text, nullable=True, comment="截图 URL 列表，JSON 数组")
    app_version = Column(String(20), nullable=True, comment="App 版本号")
    device_info = Column(String(200), nullable=True, comment="设备信息")
    status = Column(String(20), nullable=False, default=FeedbackStatus.PENDING.value, comment="处理状态")
    admin_reply = Column(Text, nullable=True, comment="管理员回复")
    replied_by = Column(Integer, ForeignKey("admins.id"), nullable=True, comment="回复的管理员 ID")
    replied_at = Column(DateTime, nullable=True, comment="回复时间")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    user = relationship("User", back_populates="feedbacks")
    admin = relationship("Admin", foreign_keys=[replied_by])
