"""用户长期面试画像 ORM 模型 — 跨面试复用的用户技术水平画像"""

from sqlalchemy import func, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class UserInterviewProfile(Base):
    __tablename__ = "user_interview_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    total_interviews = Column(Integer, default=0, comment="累计面试次数")
    avg_score = Column(Float, nullable=True, comment="历史平均得分 0-100")
    strong_topics = Column(Text, nullable=True, comment="优势领域 JSON 数组")
    weak_topics = Column(Text, nullable=True, comment="薄弱领域 JSON 数组")
    history_summary = Column(Text, nullable=True, comment="最近3次面试 LLM 生成概括")
    last_interview_at = Column(DateTime, nullable=True, comment="最近一次面试时间")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        comment="最后更新时间",
    )

    user = relationship("User", backref="interview_profile", uselist=False)
