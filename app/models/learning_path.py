"""学习路径、周任务、学习资源 ORM 模型"""

from sqlalchemy import func, Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class LearningPath(Base):
    __tablename__ = "learning_paths"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    diagnosis_id = Column(Integer, ForeignKey("diagnosis_records.id"), nullable=True)
    path_type = Column(String(20), nullable=False, comment="main / alternative")
    title = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    total_weeks = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="learning_paths")
    diagnosis = relationship("DiagnosisRecord", foreign_keys=[diagnosis_id])
    tasks = relationship(
        "PathTask",
        back_populates="path",
        order_by="PathTask.week_number, PathTask.order_in_week",
    )


class PathTask(Base):
    __tablename__ = "path_tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    path_id = Column(Integer, ForeignKey("learning_paths.id"), nullable=False)
    week_number = Column(Integer, nullable=False)
    order_in_week = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    resource_ids = Column(String(500), nullable=True, comment="关联资源ID，逗号分隔")
    is_completed = Column(Boolean, default=False)

    path = relationship("LearningPath", back_populates="tasks")


class LearningResource(Base):
    __tablename__ = "learning_resources"

    id = Column(Integer, primary_key=True, autoincrement=True)
    direction = Column(String(20), nullable=False, comment="后端/前端/算法/通用")
    topic = Column(String(100), nullable=False)
    title = Column(String(200), nullable=False)
    url = Column(String(500), nullable=True)
    resource_type = Column(String(20), nullable=False, comment="免费课程/付费课程/文档/题库/书籍")
    cost = Column(String(10), default="免费")
    difficulty = Column(String(10), nullable=True, comment="入门/初级/中级/高级")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
