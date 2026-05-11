from sqlalchemy import func, Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    phone = Column(String(20), unique=True, nullable=True, comment="手机号")
    email = Column(String(120), unique=True, nullable=True, comment="邮箱")
    password_hash = Column(String(255), nullable=False, comment="bcrypt 哈希")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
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
    name = Column(String(50), nullable=True)
    school = Column(String(100), nullable=True)
    school_tier = Column(String(20), nullable=True, comment="985 / 211 / 双一流 / QS前100 / 其他")
    degree = Column(String(20), nullable=True, comment="本科 / 硕士 / 博士")
    major = Column(String(100), nullable=True)
    graduation_year = Column(String(10), nullable=True)
    target_position = Column(String(50), nullable=True)
    target_city = Column(String(20), nullable=True)
    target_company_tier = Column(String(20), nullable=True, comment="大厂 / 中厂 / 小厂")
    internship_count = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user = relationship("User", back_populates="profile")


class Admin(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="admin", comment="admin / super_admin")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
