"""题库 Schema：题目、答题、错题"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class QuestionCreateRequest(BaseModel):
    """创建题目请求"""
    direction: str = Field(..., description="方向：后端/前端/算法")
    category: str = Field(..., description="分类：计算机基础/算法/系统设计/编程语言等")
    question_type: str = Field(..., description="题型：choice / practice")
    difficulty: str = Field(..., description="难度：easy/medium/hard")
    title: str = Field(..., description="题目标题/题干")
    options: Optional[str] = Field(None, description="选择题选项 JSON 字符串")
    answer: str = Field(..., description="正确答案")
    score: int = Field(10, description="分值")
    dimension: Optional[str] = Field(None, description="考察维度")


class QuestionUpdateRequest(BaseModel):
    """更新题目请求（所有字段可选）"""
    direction: Optional[str] = Field(None, description="方向：后端/前端/算法")
    category: Optional[str] = Field(None, description="分类")
    question_type: Optional[str] = Field(None, description="题型：choice / practice")
    difficulty: Optional[str] = Field(None, description="难度：easy/medium/hard")
    title: Optional[str] = Field(None, description="题目标题/题干")
    options: Optional[str] = Field(None, description="选择题选项 JSON 字符串")
    answer: Optional[str] = Field(None, description="正确答案")
    score: Optional[int] = Field(None, description="分值")
    dimension: Optional[str] = Field(None, description="考察维度")


class QuestionResponse(BaseModel):
    id: int
    direction: str
    category: str
    question_type: str
    difficulty: str
    title: str
    options: str | None = None
    score: int = 10
    dimension: str | None = None

    class Config:
        from_attributes = True


class QuestionDetail(BaseModel):
    id: int
    direction: str
    category: str
    question_type: str
    difficulty: str
    title: str
    options: str | None = None
    score: int = 10
    dimension: str | None = None

    class Config:
        from_attributes = True


class AnswerRequest(BaseModel):
    answer: str


class AnswerResponse(BaseModel):
    is_correct: bool
    score_earned: int
    correct_answer: str
    explanation: str | None = None


class WrongQuestionResponse(BaseModel):
    id: int
    question_id: int
    total_attempts: int
    is_mastered: bool
    last_attempt_at: datetime | None = None

    class Config:
        from_attributes = True
