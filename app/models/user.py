from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    phone = Column(String(20), unique=True, nullable=True, comment="手机号（加密存储）")
    email = Column(String(120), unique=True, nullable=True, comment="邮箱")
    password_hash = Column(String(255), nullable=False, comment="bcrypt 哈希")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")
    updated_at = Column(
        DateTime,
        server_default="CURRENT_TIMESTAMP",
        onupdate="CURRENT_TIMESTAMP",
    )

    profile = relationship("UserProfile", back_populates="user", uselist=False)
    diagnosis_records = relationship("DiagnosisRecord", back_populates="user")
    learning_paths = relationship("LearningPath", back_populates="user")
    interview_records = relationship("InterviewRecord", back_populates="user")
    resume_drafts = relationship("ResumeDraft", back_populates="user")


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    name = Column(String(50), nullable=True, comment="脱敏后姓名")
    school = Column(String(100), nullable=True)
    school_tier = Column(String(20), nullable=True, comment="985 / 211 / 双一流 / 其他")
    degree = Column(String(20), nullable=True, comment="本科 / 硕士 / 博士")
    major = Column(String(100), nullable=True)
    graduation_year = Column(String(10), nullable=True)
    target_position = Column(String(50), nullable=True)
    target_city = Column(String(20), nullable=True)
    target_company_tier = Column(String(20), nullable=True, comment="大厂 / 中厂 / 小厂")
    internship_count = Column(Integer, default=0)
    created_at = Column(DateTime, server_default="CURRENT_TIMESTAMP")
    updated_at = Column(
        DateTime,
        server_default="CURRENT_TIMESTAMP",
        onupdate="CURRENT_TIMESTAMP",
    )

    user = relationship("User", back_populates="profile")
