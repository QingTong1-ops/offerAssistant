"""题库 Schema：题目、答题、错题"""

from datetime import datetime

from pydantic import BaseModel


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
