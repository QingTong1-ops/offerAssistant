"""题库、用户答题记录、错题本 ORM 模型"""

from sqlalchemy import func, Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    direction = Column(String(20), nullable=False, comment="后端/前端/算法")
    category = Column(String(30), nullable=False, comment="计算机基础/算法/系统设计/编程语言等")
    question_type = Column(String(20), nullable=False, comment="choice / practice")
    difficulty = Column(String(10), nullable=False, comment="easy/medium/hard")
    title = Column(Text, nullable=False)
    options = Column(Text, nullable=True, comment="选择题选项 JSON")
    answer = Column(Text, nullable=False, comment="正确答案")
    score = Column(Integer, default=10)
    dimension = Column(String(50), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())


class UserAnswer(Base):
    __tablename__ = "user_answers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    user_answer = Column(Text, nullable=False)
    is_correct = Column(Boolean, nullable=False)
    score_earned = Column(Integer, default=0)
    time_spent_seconds = Column(Integer, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class WrongQuestion(Base):
    __tablename__ = "wrong_questions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    total_attempts = Column(Integer, default=1)
    is_mastered = Column(Boolean, default=False)
    last_attempt_at = Column(DateTime, server_default=func.now())
    created_at = Column(DateTime, server_default=func.now())
