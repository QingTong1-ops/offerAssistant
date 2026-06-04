"""面试答题训练评估记录 ORM 模型"""

from sqlalchemy import func, Column, DateTime, ForeignKey, Integer, String, Text

from app.database import Base


class MockAnswerRecord(Base):
    __tablename__ = "mock_answer_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    framework_id = Column(Integer, ForeignKey("interview_frameworks.id"), nullable=False)
    question = Column(Text, nullable=False, comment="面试问题")
    answer = Column(Text, nullable=False, comment="用户回答")
    completeness_score = Column(Integer, nullable=False, comment="框架完整度 0-100")
    missing_parts = Column(Text, nullable=True, comment="缺失环节 JSON 数组")
    suggestions = Column(Text, nullable=True, comment="改进建议 JSON 数组")
    optimized_answer = Column(Text, nullable=True, comment="AI优化后回答")
    created_at = Column(DateTime, server_default=func.now())
