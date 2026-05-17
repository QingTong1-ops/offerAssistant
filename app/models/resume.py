"""简历草稿与段落 ORM 模型"""

from sqlalchemy import func, Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class ResumeDraft(Base):
    __tablename__ = "resume_drafts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    version = Column(String(10), nullable=True, comment="V1.0")
    status = Column(String(20), default="draft", comment="draft / reviewed / finalized")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user = relationship("User", back_populates="resume_drafts")
    sections = relationship("ResumeSection", back_populates="draft")


class ResumeSection(Base):
    __tablename__ = "resume_sections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    draft_id = Column(Integer, ForeignKey("resume_drafts.id"), nullable=False)
    section_type = Column(String(30), nullable=False, comment="basic_info / education / project / skill / certificate")
    star_s = Column(Text, nullable=True, comment="Situation")
    star_t = Column(Text, nullable=True, comment="Task")
    star_a = Column(Text, nullable=True, comment="Action")
    star_r = Column(Text, nullable=True, comment="Result")
    original_text = Column(Text, nullable=True)
    optimized_text = Column(Text, nullable=True, comment="AI 润色后")
    risk_flags = Column(Text, nullable=True, comment="风险提示 JSON")
    order_index = Column(Integer, default=0)

    draft = relationship("ResumeDraft", back_populates="sections")
