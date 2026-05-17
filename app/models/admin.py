"""管理员 ORM 模型"""

from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy import func

from app.database import Base


class Admin(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="admin", comment="admin / super_admin")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())
