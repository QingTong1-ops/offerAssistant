"""AI面试记录、消息、答题框架 ORM 模型"""

from sqlalchemy import func, Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class InterviewRecord(Base):
    __tablename__ = "interview_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    resume_file_name = Column(String(200), nullable=True)
    resume_text = Column(Text, nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    overall_score = Column(Integer, nullable=True, comment="0-100")
    rating = Column(String(20), nullable=True, comment="优秀/良好/待提升")
    tech_depth = Column(Integer, nullable=True, comment="0-10")
    logic = Column(Integer, nullable=True, comment="0-10")
    breadth = Column(Integer, nullable=True, comment="0-10")
    adaptability = Column(Integer, nullable=True, comment="0-10")
    granularity = Column(Integer, nullable=True, comment="0-10")
    report_json = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="interview_records")
    messages = relationship(
        "InterviewMessage",
        back_populates="record",
        order_by="InterviewMessage.sequence",
        cascade="all, delete-orphan",
    )


class InterviewMessage(Base):
    __tablename__ = "interview_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    record_id = Column(Integer, ForeignKey("interview_records.id"), nullable=False)
    sequence = Column(Integer, nullable=False)
    role = Column(String(15), nullable=False, comment="interviewer / candidate")
    content = Column(Text, nullable=False)

    record = relationship("InterviewRecord", back_populates="messages")


class InterviewFramework(Base):
    __tablename__ = "interview_frameworks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(50), nullable=False, comment="STAR / 定义-原理-场景-实践")
    description = Column(Text, nullable=True)
    steps = Column(Text, nullable=False, comment="步骤 JSON 数组")
    is_active = Column(Boolean, default=True)
