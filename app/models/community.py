"""社区模块 ORM 模型：帖子、评论、点赞、分类"""

from sqlalchemy import func, Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.database import Base


class PostCategory(Base):
    """帖子分类"""
    __tablename__ = "post_categories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(30), nullable=False, unique=True, comment="分类名称")
    description = Column(String(100), nullable=True, comment="分类描述")
    sort_order = Column(Integer, default=0, comment="排序权重")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())

    posts = relationship("Post", back_populates="category")


class Post(Base):
    __tablename__ = "posts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    category_id = Column(Integer, ForeignKey("post_categories.id"), nullable=False)
    title = Column(String(100), nullable=False, comment="帖子标题")
    content = Column(Text, nullable=False, comment="帖子正文")
    images = Column(Text, nullable=True, comment="图片 URL 列表，JSON 数组")
    view_count = Column(Integer, default=0, comment="浏览量")
    like_count = Column(Integer, default=0, comment="点赞数")
    comment_count = Column(Integer, default=0, comment="评论数")
    is_pinned = Column(Boolean, default=False, comment="置顶")
    is_essence = Column(Boolean, default=False, comment="精华")
    is_deleted = Column(Boolean, default=False, comment="软删除")
    deleted_reason = Column(String(200), nullable=True, comment="删除原因")
    created_at = Column(DateTime, server_default=func.now(), index=True)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    user = relationship("User", back_populates="posts")
    category = relationship("PostCategory", back_populates="posts")
    comments = relationship("Comment", back_populates="post", order_by="Comment.created_at")
    likes = relationship("PostLike", back_populates="post")


class Comment(Base):
    __tablename__ = "comments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    parent_id = Column(Integer, ForeignKey("comments.id"), nullable=True, comment="父评论 ID，支持嵌套回复")
    content = Column(Text, nullable=False, comment="评论内容")
    is_deleted = Column(Boolean, default=False, comment="软删除")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    post = relationship("Post", back_populates="comments")
    user = relationship("User", back_populates="comments")
    parent = relationship("Comment", remote_side=[id], back_populates="replies")
    replies = relationship("Comment", back_populates="parent", order_by="Comment.created_at")


class PostLike(Base):
    __tablename__ = "post_likes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    post_id = Column(Integer, ForeignKey("posts.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    post = relationship("Post", back_populates="likes")
    user = relationship("User", back_populates="post_likes")
