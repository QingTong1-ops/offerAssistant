# 用户反馈与社区模块后端设计

> 版本：v1.0  
> 日期：2026-06-08  
> 状态：设计阶段

---

## 1. 需求概述

### 1.1 用户反馈模块

收集用户对产品的意见、Bug 报告和功能建议，帮助产品迭代。

| 功能 | 用户端 | 管理端 |
|------|--------|--------|
| 提交反馈 | 创建反馈（类型 + 描述 + 截图） | — |
| 查看反馈 | 查看自己提交的历史 | 查看全部，支持筛选/搜索 |
| 处理反馈 | — | 更新状态、添加回复 |
| 通知 | 收到处理结果时通知 | — |

### 1.2 社区模块

用户之间交流面试经验、分享面经、讨论技术问题的轻量社区。

| 功能 | 用户端 | 管理端 |
|------|--------|--------|
| 帖子 | 创建/查看/编辑/删除自己的帖子 | 删除违规帖、置顶/精华 |
| 评论 | 评论帖子、删除自己的评论 | 删除违规评论 |
| 点赞 | 点赞/取消点赞帖子 | — |
| 分类 | 按分类浏览 | 管理分类 |
| 用户 | 查看自己的发帖/评论记录 | — |

---

## 2. 数据模型设计

### 2.1 用户反馈

```python
# app/models/feedback.py

from sqlalchemy import func, Boolean, Column, DateTime, ForeignKey, Integer, String, Text, Enum as SAEnum
from sqlalchemy.orm import relationship
from app.database import Base
import enum


class FeedbackType(str, enum.Enum):
    BUG = "bug"              # Bug 报告
    FEATURE = "feature"      # 功能建议
    EXPERIENCE = "experience"  # 使用体验
    OTHER = "other"          # 其他


class FeedbackStatus(str, enum.Enum):
    PENDING = "pending"        # 待处理
    REVIEWING = "reviewing"    # 处理中
    RESOLVED = "resolved"      # 已解决
    DECLINED = "declined"      # 已拒绝
    DUPLICATE = "duplicate"    # 重复反馈


class Feedback(Base):
    __tablename__ = "feedbacks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    type = Column(String(20), nullable=False, default=FeedbackType.OTHER.value, comment="反馈类型")
    title = Column(String(100), nullable=False, comment="反馈标题")
    content = Column(Text, nullable=False, comment="反馈正文")
    images = Column(Text, nullable=True, comment="截图 URL 列表，JSON 数组")
    app_version = Column(String(20), nullable=True, comment="App 版本号")
    device_info = Column(String(200), nullable=True, comment="设备信息")
    status = Column(String(20), nullable=False, default=FeedbackStatus.PENDING.value, comment="处理状态")
    admin_reply = Column(Text, nullable=True, comment="管理员回复")
    replied_by = Column(Integer, ForeignKey("admins.id"), nullable=True, comment="回复的管理员 ID")
    replied_at = Column(DateTime, nullable=True, comment="回复时间")
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    user = relationship("User", back_populates="feedbacks")
    admin = relationship("Admin", foreign_keys=[replied_by])
```

**User 模型补充**：在 `app/models/user.py` 的 `User` 类中添加：
```python
feedbacks = relationship("Feedback", back_populates="user")
```

### 2.2 社区帖子

```python
# app/models/community.py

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
```

**User 模型补充**：
```python
posts = relationship("Post", back_populates="user")
comments = relationship("Comment", back_populates="user")
post_likes = relationship("PostLike", back_populates="user")
```

### 2.3 ER 关系图

```
┌──────────┐       ┌──────────────┐       ┌──────────┐
│   User   │──1:N──│   Feedback   │──N:1──│  Admin   │
└──────────┘       └──────────────┘       └──────────┘
     │
     │ 1:N
     ▼
┌──────────┐       ┌──────────────┐
│   Post   │──1:N──│   Comment    │
└──────────┘       └──────────────┘
     │                     │
     │ N:1                 │ N:1
     ▼                     ▼
┌──────────────┐    ┌──────────┐
│ PostCategory │    │   User   │
└──────────────┘    └──────────┘

┌──────────┐
│ PostLike │── 多对多关联 Post × User
└──────────┘
```

### 2.4 索引策略

| 表 | 索引 | 用途 |
|----|------|------|
| `feedbacks` | `user_id`, `status`, `type`, `created_at` | 用户查自己的反馈、管理员筛选 |
| `posts` | `user_id`, `category_id`, `created_at`, `(is_deleted, created_at)` | 分类浏览、时间排序、过滤已删除 |
| `comments` | `post_id`, `user_id` | 查帖子的评论树、用户评论历史 |
| `post_likes` | `(post_id, user_id)` UNIQUE | 防止重复点赞 |

---

## 3. API 接口设计

### 3.1 用户反馈接口

```
前缀: /api/v1/feedback
认证: JWT (用户)
```

| 方法 | 路径 | 说明 | 参数 |
|------|------|------|------|
| POST | `/` | 提交反馈 | body: FeedbackCreateRequest |
| GET | `/` | 我的反馈列表 | query: page, size, type, status |
| GET | `/{id}` | 反馈详情 | path: id |

```
前缀: /api/v1/admin/feedback
认证: JWT (管理员)
```

| 方法 | 路径 | 说明 | 参数 |
|------|------|------|------|
| GET | `/` | 全部反馈列表 | query: page, size, type, status, keyword |
| GET | `/{id}` | 反馈详情 | path: id |
| PUT | `/{id}/status` | 更新状态 | body: FeedbackStatusRequest |
| PUT | `/{id}/reply` | 回复反馈 | body: FeedbackReplyRequest |
| GET | `/stats` | 反馈统计 | — |

### 3.2 社区接口

```
前缀: /api/v1/community
认证: JWT (用户，部分接口可匿名访问)
```

**帖子**：

| 方法 | 路径 | 说明 | 认证 | 参数 |
|------|------|------|------|------|
| POST | `/posts` | 发帖 | 必须 | body: PostCreateRequest |
| GET | `/posts` | 帖子列表 | 可选 | query: page, size, category_id, sort(latest/hot), keyword |
| GET | `/posts/{id}` | 帖子详情 | 可选 | path: id |
| PUT | `/posts/{id}` | 编辑帖子 | 必须(作者) | body: PostUpdateRequest |
| DELETE | `/posts/{id}` | 删除帖子 | 必须(作者) | path: id |
| POST | `/posts/{id}/like` | 点赞/取消 | 必须 | path: id |

**评论**：

| 方法 | 路径 | 说明 | 认证 | 参数 |
|------|------|------|------|------|
| POST | `/posts/{id}/comments` | 发表评论 | 必须 | body: CommentCreateRequest |
| GET | `/posts/{id}/comments` | 评论列表 | 可选 | query: page, size |
| DELETE | `/comments/{id}` | 删除评论 | 必须(作者) | path: id |

**分类**：

| 方法 | 路径 | 说明 | 认证 |
|------|------|------|------|
| GET | `/categories` | 所有分类 | 可选 |

```
前缀: /api/v1/admin/community
认证: JWT (管理员)
```

**管理端**：

| 方法 | 路径 | 说明 | 参数 |
|------|------|------|------|
| POST | `/categories` | 创建分类 | body: CategoryCreateRequest |
| PUT | `/categories/{id}` | 编辑分类 | body: CategoryUpdateRequest |
| DELETE | `/categories/{id}` | 删除分类 | path: id |
| DELETE | `/posts/{id}` | 删除帖子(强制) | body: {reason} |
| PUT | `/posts/{id}/pin` | 置顶/取消 | — |
| PUT | `/posts/{id}/essence` | 精华/取消 | — |
| DELETE | `/comments/{id}` | 删除评论(强制) | path: id |
| GET | `/posts` | 全部帖子(含已删) | query: page, size, is_deleted |

---

## 4. Schema 定义

### 4.1 反馈 Schema

```python
# app/schemas/feedback.py

from datetime import datetime
from pydantic import BaseModel, Field


class FeedbackCreateRequest(BaseModel):
    type: str = Field(default="other", pattern="^(bug|feature|experience|other)$")
    title: str = Field(min_length=2, max_length=100)
    content: str = Field(min_length=10, max_length=2000)
    images: list[str] | None = None        # 截图 URL 列表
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


class FeedbackStatusRequest(BaseModel):
    status: str = Field(pattern="^(pending|reviewing|resolved|declined|duplicate)$")


class FeedbackReplyRequest(BaseModel):
    reply: str = Field(min_length=1, max_length=1000)
```

### 4.2 社区 Schema

```python
# app/schemas/community.py

from datetime import datetime
from pydantic import BaseModel, Field


# ─── 分类 ───
class CategoryResponse(BaseModel):
    id: int
    name: str
    description: str | None = None
    post_count: int = 0

class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=30)
    description: str | None = None
    sort_order: int = 0

class CategoryUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    sort_order: int | None = None


# ─── 帖子 ───
class PostCreateRequest(BaseModel):
    category_id: int
    title: str = Field(min_length=2, max_length=100)
    content: str = Field(min_length=10, max_length=10000)
    images: list[str] | None = None

class PostUpdateRequest(BaseModel):
    title: str | None = None
    content: str | None = None
    images: list[str] | None = None

class PostListItem(BaseModel):
    """列表项（精简）"""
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
    is_liked: bool = False           # 当前用户是否已点赞
    created_at: datetime

class PostDetailResponse(BaseModel):
    """详情（完整）"""
    id: int
    title: str
    content: str
    images: list[str] | None = None
    category_id: int
    category_name: str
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


# ─── 评论 ───
class CommentCreateRequest(BaseModel):
    content: str = Field(min_length=1, max_length=500)
    parent_id: int | None = None     # 回复某条评论时传入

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
    replies: list["CommentResponse"] | None = None  # 嵌套子回复
```

---

## 5. 业务逻辑设计

### 5.1 反馈模块

```python
# app/services/feedback_service.py

class FeedbackService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_feedback(self, user_id: int, req: FeedbackCreateRequest) -> Feedback:
        """创建反馈。需要校验用户当日提交量，防止刷屏（每人每天最多 5 条）"""
        pass

    async def list_user_feedbacks(
        self, user_id: int, page: int, size: int,
        feedback_type: str | None, status: str | None
    ) -> tuple[list[Feedback], int]:
        """用户查看自己的反馈列表"""
        pass

    async def get_feedback(self, feedback_id: int, user_id: int | None = None) -> Feedback | None:
        """获取反馈详情。user_id 不为 None 时校验归属"""
        pass

    async def list_all_feedbacks(
        self, page: int, size: int, feedback_type: str | None,
        status: str | None, keyword: str | None
    ) -> tuple[list[Feedback], int]:
        """管理员查看全部反馈，支持多条件筛选"""
        pass

    async def update_status(self, feedback_id: int, status: str) -> Feedback:
        """管理员更新反馈状态"""
        pass

    async def reply_feedback(self, feedback_id: int, admin_id: int, reply: str) -> Feedback:
        """管理员回复反馈，自动将状态改为 resolving（若当前为 pending）"""
        pass

    async def get_stats(self) -> dict:
        """反馈统计：各状态数量、各类型数量、近 7 天趋势"""
        pass
```

### 5.2 社区模块

```python
# app/services/community_service.py

class CommunityService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ─── 分类 ───
    async def list_categories(self) -> list[PostCategory]:
        """列出所有激活的分类，按 sort_order 排序"""
        pass

    async def create_category(self, req: CategoryCreateRequest) -> PostCategory:
        pass

    # ─── 帖子 ───
    async def create_post(self, user_id: int, req: PostCreateRequest) -> Post:
        """发帖。校验分类存在、内容长度"""
        pass

    async def list_posts(
        self, page: int, size: int, category_id: int | None,
        sort: str, keyword: str | None, current_user_id: int | None
    ) -> tuple[list[dict], int]:
        """
        帖子列表。
        sort=latest → 按 created_at 倒序
        sort=hot → 按 (like_count * 2 + comment_count) / time_decay 排序
        返回时附带 current_user_id 的点赞状态
        """
        pass

    async def get_post_detail(self, post_id: int, current_user_id: int | None) -> dict | None:
        """帖子详情。自动增加 view_count（防刷：同一 IP 5 分钟内不重复计数）"""
        pass

    async def update_post(self, post_id: int, user_id: int, req: PostUpdateRequest) -> Post:
        """编辑帖子。校验归属，已删除的帖子不可编辑"""
        pass

    async def delete_post(self, post_id: int, user_id: int) -> None:
        """软删除帖子。普通用户只能删自己的"""
        pass

    async def admin_delete_post(self, post_id: int, reason: str) -> None:
        """管理员强制删除"""
        pass

    async def pin_post(self, post_id: int) -> Post:
        """切换置顶状态"""
        pass

    async def essence_post(self, post_id: int) -> Post:
        """切换精华状态"""
        pass

    # ─── 点赞 ───
    async def toggle_like(self, post_id: int, user_id: int) -> dict:
        """
        点赞/取消点赞（toggle 语义）。
        使用数据库 UNIQUE 约束 + ON CONFLICT 实现幂等。
        返回 {"liked": bool, "like_count": int}
        """
        pass

    # ─── 评论 ───
    async def create_comment(self, post_id: int, user_id: int, req: CommentCreateRequest) -> Comment:
        """发表评论。校验帖子存在且未删除、父评论存在且属于同一帖子。
        创建后原子更新 post.comment_count"""
        pass

    async def list_comments(self, post_id: int, page: int, size: int) -> tuple[list[Comment], int]:
        """
        评论列表，平铺返回。前端负责构建嵌套树。
        或者服务端构建树（数据量小时）：按 parent_id 分组，组装嵌套结构。
        """
        pass

    async def delete_comment(self, comment_id: int, user_id: int) -> None:
        """软删除评论。校验归属"""
        pass
```

---

## 6. 关键设计决策

### 6.1 评论嵌套方案：平铺存储 + 服务端组装

```
方案 A：平铺存储（parent_id），服务端按需组装树
方案 B：路径存储（path like /1/5/12/），直接排好序

选择方案 A。
原因：
- 嵌套层级不超过 3 层（帖子 → 评论 → 回复），数据量小
- parent_id 简单直观，不需要维护 path
- 项目规模小，不需要过度设计
```

### 6.2 热门排序：简单热度算法

```python
# 热度 = (点赞数 * 2 + 评论数) / (已过小时数 + 2) ^ 1.5
# 类似 Reddit/HackerNews 的热度衰减，区别是不引入"踩"
def hot_score(like_count: int, comment_count: int, created_at: datetime) -> float:
    hours_ago = (datetime.now() - created_at).total_seconds() / 3600
    return (like_count * 2 + comment_count) / ((hours_ago + 2) ** 1.5)
```

### 6.3 浏览量防刷

```python
# 同一 IP + 同一帖子，5 分钟内不重复计数
# 使用 Redis 缓存 key: view:{post_id}:{ip_hash}，TTL=300s
# 若无 Redis，退化为简单每次 +1（小项目可接受）
```

### 6.4 点赞幂等

```python
# 数据库层：post_likes 表 (post_id, user_id) 设 UNIQUE 约束
# 业务逻辑：INSERT ... ON CONFLICT DO NOTHING（或先查后插）
# 返回 toggle 语义：如果已存在 → DELETE 取消赞；如果不存在 → INSERT 点赞
```

### 6.5 软删除策略

帖子、评论均采用软删除（`is_deleted=True`），而非物理删除，原因：
- 保留数据用于审计和管理回溯
- 评论树不因中间节点删除而断裂（已删除的评论显示为"该评论已被删除"）
- 帖子被删除后，列表不可见但详情返回 404 提示

---

## 7. 集成清单

### 7.1 新增文件

```
app/models/feedback.py          # Feedback ORM
app/models/community.py         # Post, Comment, PostLike, PostCategory ORM
app/schemas/feedback.py         # 反馈请求/响应 Schema
app/schemas/community.py        # 社区请求/响应 Schema
app/services/feedback_service.py    # 反馈业务逻辑
app/services/community_service.py   # 社区业务逻辑
app/api/feedback.py             # 反馈路由（用户端 + 管理端）
app/api/community.py            # 社区路由（用户端 + 管理端）
```

### 7.2 修改文件

```
app/models/__init__.py          # 导出新 Model
app/models/user.py              # User 添加 feedbacks/posts/comments/post_likes 关系
app/api/__init__.py             # 注册新路由
```

### 7.3 数据库迁移

需要新增 4 张表：
- `feedbacks`
- `post_categories`
- `posts`
- `comments`
- `post_likes`

---

## 8. 安全与风控

| 场景 | 措施 |
|------|------|
| 刷反馈 | 每人每天最多 5 条反馈 |
| 刷帖 | 每人每天最多 10 帖（可配置） |
| 刷评论 | 每人每分钟最多 5 条评论 |
| 刷点赞 | UNIQUE 约束 + 无意义点赞不增加计数 |
| 敏感词 | 帖子/评论提交时过滤敏感词（可接入简单词库或 LLM 审核） |
| XSS | 前端富文本 → 后端存储时 strip HTML 标签，仅保留纯文本 |
| SQL 注入 | SQLAlchemy 参数化查询，天然免疫 |

---

## 9. 实施阶段建议

**Phase 1 — 反馈基础**（1-2 天）
- Feedback 表 + Model
- 用户提交反馈 / 查看自己的反馈
- 管理员列表 / 筛选 / 状态更新 / 回复

**Phase 2 — 社区基础**（2-3 天）
- Post + Comment + PostCategory 表
- 帖子 CRUD + 分类
- 评论 CRUD
- 点赞 toggle

**Phase 3 — 体验增强**（1 天）
- 热门排序
- 浏览量记录
- 搜索（标题关键词）

**Phase 4 — 管理与风控**（1 天）
- 管理员帖子管理（删除/置顶/精华）
- 频率限制
- 反馈统计接口

---

## 10. 扩展预留

当前设计预留了以下扩展空间：

- **通知系统**：`Feedback.replied_at` 和 `Comment.parent_id` 可作为通知触发点，后续接入站内信或推送
- **举报功能**：可在 `posts` / `comments` 表新增 `report_count`，或独立 `reports` 表
- **话题标签**：当前 `PostCategory` 是一级分类，后续可扩展为多标签（新增 `post_tags` 关联表）
- **收藏功能**：参考 `PostLike` 实现，新增 `PostFavorite` 表
- **内容审核**：可接入 LLM 做帖子/评论自动审核，标记 `review_status` 字段
- **富文本**：当前 `content` 为纯文本，可演进为 Markdown 或受限 HTML
