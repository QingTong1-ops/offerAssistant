"""岗位门槛库 ORM 模型"""

from sqlalchemy import func, Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class JobRequirement(Base):
    __tablename__ = "job_requirements"

    id = Column(Integer, primary_key=True, autoincrement=True)
    direction = Column(String(20), nullable=False, comment="后端 / 前端 / 算法 / 测试")
    company_tier = Column(String(20), nullable=False, comment="大厂 / 中厂 / 小厂")
    company_name = Column(String(50), nullable=True, comment="具体公司名")
    position_name = Column(String(100), nullable=False, comment="岗位名称")
    education_requirement = Column(Text, nullable=True)
    skill_requirements = Column(Text, nullable=True, comment="技能要求 JSON")
    experience_requirement = Column(Text, nullable=True)
    bonus_items = Column(Text, nullable=True, comment="加分项 JSON")
    semester = Column(String(20), nullable=False, comment="如 2026春招")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
    )
