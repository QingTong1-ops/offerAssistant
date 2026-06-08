"""用户反馈请求/响应 Schema"""

from datetime import datetime
from pydantic import BaseModel, Field


class FeedbackCreateRequest(BaseModel):
    type: str = Field(default="other", pattern="^(bug|feature|experience|other)$")
    title: str = Field(min_length=2, max_length=100)
    content: str = Field(min_length=10, max_length=2000)
    images: list[str] | None = None
    app_version: str | None = None
    device_info: str | None = None


class FeedbackResponse(BaseModel):
    id: int
    type: str
    title: str
    content: str
    images: list[str] | None = None
    status: str
    admin_reply: str | None = None
    created_at: datetime
    replied_at: datetime | None = None

    class Config:
        from_attributes = True


class FeedbackStatusRequest(BaseModel):
    status: str = Field(pattern="^(pending|reviewing|resolved|declined|duplicate)$")


class FeedbackReplyRequest(BaseModel):
    reply: str = Field(min_length=1, max_length=1000)


class FeedbackStatsResponse(BaseModel):
    total: int
    pending: int
    reviewing: int
    resolved: int
    declined: int
    by_type: dict
