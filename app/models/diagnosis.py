"""自诊记录与详情 ORM 模型"""

from sqlalchemy import func, Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class DiagnosisRecord(Base):
    __tablename__ = "diagnosis_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    target_position = Column(String(50), nullable=False)
    target_company_tier = Column(String(20), nullable=False)
    overall_score = Column(Integer, nullable=False, comment="综合匹配度 0-100")
    gap_count_critical = Column(Integer, default=0)
    gap_count_moderate = Column(Integer, default=0)
    suggested_weeks = Column(Integer, nullable=True)
    report_json = Column(Text, nullable=True, comment="完整报告 JSON")
    created_at = Column(DateTime, server_default=func.now())

    user = relationship("User", back_populates="diagnosis_records")
    details = relationship("DiagnosisDetail", back_populates="record")


class DiagnosisDetail(Base):
    __tablename__ = "diagnosis_details"

    id = Column(Integer, primary_key=True, autoincrement=True)
    record_id = Column(Integer, ForeignKey("diagnosis_records.id"), nullable=False)
    dimension = Column(String(50), nullable=False, comment="计算机基础 / 编程能力 / 项目经验 / 系统架构 / 软技能")
    sub_dimension = Column(String(50), nullable=True)
    user_score = Column(Integer, nullable=False, comment="1-10")
    target_score = Column(Integer, nullable=False, comment="1-10")
    gap = Column(Integer, nullable=False)
    is_changable = Column(Boolean, default=True)

    record = relationship("DiagnosisRecord", back_populates="details")
