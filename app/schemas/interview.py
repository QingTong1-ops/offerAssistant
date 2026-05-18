"""AI面试 Schema：对话消息、请求/响应"""

from pydantic import BaseModel


class StartRequest(BaseModel):
    resume_text: str = ""


class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class ChatRequest(BaseModel):
    resume_text: str
    history: list[ChatMessage]
    user_message: str


class EndInterviewRequest(BaseModel):
    resume_text: str
    history: list[ChatMessage]
    resume_file_name: str | None = None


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
