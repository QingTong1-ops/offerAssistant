"""AI面试 Schema：对话消息、请求/响应、答题训练"""

from pydantic import BaseModel


class StartRequest(BaseModel):
    resume_text: str = ""


class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


# 答题训练相关 Schema
class FrameworkResponse(BaseModel):
    id: int
    name: str
    description: str | None = None
    steps: list[str]


class MockAnswerEvaluateRequest(BaseModel):
    question: str
    framework: str  # "STAR" | "DPPS"
    answer: str


class QuestionGenerateRequest(BaseModel):
    """面试题生成请求"""
    framework: str  # 答题框架名称，如 "STAR"
    requirements: str = ""  # 用户补充要求，如 "数据库、Java、高并发"


class QuestionGenerateResponse(BaseModel):
    """面试题生成响应"""
    question: str  # AI 生成的面试题


class MockAnswerEvaluateResponse(BaseModel):
    completeness_score: int  # 框架完整度 0-100
    missing_parts: list[str]  # 缺失环节
    optimized_answer: str  # 优化后回答
    suggestions: list[str]  # 优化建议


class MockAnswerHistoryResponse(BaseModel):
    id: int
    question: str
    framework: str
    answer: str
    completeness_score: int
    created_at: str


class GrowthCurveDataPoint(BaseModel):
    date: str
    value: int


class GrowthCurveResponse(BaseModel):
    metric_type: str
    data_points: list[GrowthCurveDataPoint]


class ChatRequest(BaseModel):
    resume_text: str
    history: list[ChatMessage]
    user_message: str
    session_id: str | None = None  # Agent 会话 ID（可选，用于关联 start 创建的会话）


class EndInterviewRequest(BaseModel):
    resume_text: str
    history: list[ChatMessage]
    resume_file_name: str | None = None
    session_id: str | None = None  # Agent 会话 ID（可选）


class InterviewRecordResponse(BaseModel):
    id: int
    resume_file_name: str | None = None
    resume_text: str | None = None
    duration_seconds: int | None = None
    overall_score: int | None = None
    rating: str | None = None
    tech_depth: int | None = None
    logic: int | None = None
    breadth: int | None = None
    adaptability: int | None = None
    granularity: int | None = None
    report_json: str | None = None
    created_at: str | None = None

    class Config:
        from_attributes = True


class InterviewMessageResponse(BaseModel):
    id: int
    sequence: int
    role: str
    content: str

    class Config:
        from_attributes = True
