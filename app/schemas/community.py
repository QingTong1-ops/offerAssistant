"""社区模块请求/响应 Schema"""

from datetime import datetime
from pydantic import BaseModel, Field


# ─── 分类 ───

class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=30)
    description: str | None = None
    sort_order: int = 0


class CategoryUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    sort_order: int | None = None


class CategoryResponse(BaseModel):
    id: int
    name: str
    description: str | None = None
    post_count: int = 0

    class Config:
        from_attributes = True


# ─── 帖子 ───

class PostCreateRequest(BaseModel):
    category_id: int
    title: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=10000)
    images: list[str] | None = None


class PostUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=100)
    content: str | None = Field(default=None, min_length=1, max_length=10000)
    images: list[str] | None = None


class PostListItem(BaseModel):
    """帖子列表项（精简）"""
    id: int
    title: str
    category_name: str
    author_name: str
    author_avatar: str | None = None
    view_count: int = 0
    like_count: int = 0
    comment_count: int = 0
    is_pinned: bool = False
    is_essence: bool = False
    is_liked: bool = False
    created_at: datetime

    class Config:
        from_attributes = True


class PostDetailResponse(BaseModel):
    """帖子详情（完整）"""
    id: int
    title: str
    content: str
    images: list[str] | None = None
    category_id: int
    category_name: str
    author_id: int
    author_name: str
    author_avatar: str | None = None
    view_count: int
    like_count: int
    comment_count: int
    is_pinned: bool
    is_essence: bool
    is_liked: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class AdminDeleteRequest(BaseModel):
    reason: str = Field(max_length=200)


# ─── 评论 ───

class CommentCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=500)
    parent_id: int | None = None


class CommentResponse(BaseModel):
    id: int
    post_id: int
    user_id: int
    user_name: str
    user_avatar: str | None = None
    parent_id: int | None = None
    content: str
    is_deleted: bool = False
    created_at: datetime
    replies: list["CommentResponse"] | None = None

    class Config:
        from_attributes = True
