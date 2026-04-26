from pydantic import BaseModel


class ChatMessage(BaseModel):
    """聊天消息模型"""
    role: str   # "user" | "assistant"
    content: str


class ChatRequest(BaseModel):
    """聊天请求模型"""
    resume_text: str
    history: list[ChatMessage]
    user_message: str


class EndInterviewRequest(BaseModel):
    """结束面试请求模型"""
    resume_text: str
    history: list[ChatMessage]
