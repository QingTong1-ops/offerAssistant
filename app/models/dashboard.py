"""成长指标看板 ORM 模型"""

from sqlalchemy import func, Column, DateTime, ForeignKey, Integer, String

from app.database import Base


class GrowthMetric(Base):
    __tablename__ = "growth_metrics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    metric_type = Column(String(30), nullable=False, comment="tech_basic / interview_express / resume_score")
    metric_value = Column(Integer, nullable=False, comment="0-100")
    recorded_at = Column(DateTime, server_default=func.now())
