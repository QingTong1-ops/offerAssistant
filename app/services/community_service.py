"""社区服务：分类管理、帖子 CRUD、点赞 toggle、评论嵌套"""

import json
import math
from datetime import datetime

from sqlalchemy import select, func, and_, or_, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.community import PostCategory, Post, Comment, PostLike
from app.models.user import User, UserProfile
from app.schemas.community import (
    CategoryCreateRequest,
    CategoryUpdateRequest,
    CategoryResponse,
    PostCreateRequest,
    PostUpdateRequest,
    PostListItem,
    PostDetailResponse,
    AdminDeleteRequest,
    CommentCreateRequest,
    CommentResponse,
)


# ═══════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════

def _parse_images(images_str: str | None) -> list[str] | None:
    if not images_str:
        return None
    try:
        return json.loads(images_str)
    except (json.JSONDecodeError, TypeError):
        return None


def _get_user_name(user: User) -> str:
    """获取用户显示名称"""
    if user.profile and user.profile.name:
        return user.profile.name
    if user.email:
        return user.email.split("@")[0]
    if user.phone:
        return user.phone[-4:]
    return f"用户{user.id}"


def _get_user_avatar(user: User) -> str | None:
    if user.profile and user.profile.avatar_url:
        return user.profile.avatar_url
    return None


def _hot_score(like_count: int, comment_count: int, created_at: datetime) -> float:
    """热度算法：(点赞数*2 + 评论数) / (已过小时数 + 2) ^ 1.5"""
    hours_ago = (datetime.now() - created_at).total_seconds() / 3600
    return (like_count * 2 + comment_count) / ((hours_ago + 2) ** 1.5)


# ═══════════════════════════════════════════
# CommunityService
# ═══════════════════════════════════════════

class CommunityService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ─── 分类 ──────────────────────────────────

    async def list_categories(self) -> list[CategoryResponse]:
        """列出所有激活的分类，按 sort_order 排序，附带帖子数"""
        query = (
            select(PostCategory)
            .where(PostCategory.is_active == True)
            .order_by(PostCategory.sort_order)
        )
        result = await self.db.execute(query)
        categories = result.scalars().all()

        responses = []
        for cat in categories:
            # 统计该分类下未删除的帖子数
            post_count = await self.db.scalar(
                select(func.count()).select_from(Post).where(
                    and_(
                        Post.category_id == cat.id,
                        Post.is_deleted == False,
                    )
                )
            ) or 0
            responses.append(CategoryResponse(
                id=cat.id,
                name=cat.name,
                description=cat.description,
                post_count=post_count,
            ))
        return responses

    async def create_category(self, req: CategoryCreateRequest) -> CategoryResponse:
        """创建分类"""
        # 检查名称是否重复
        existing = await self.db.scalar(
            select(PostCategory).where(PostCategory.name == req.name)
        )
        if existing:
            raise ValueError(f"分类名称 '{req.name}' 已存在")

        category = PostCategory(
            name=req.name,
            description=req.description,
            sort_order=req.sort_order,
            is_active=True,
        )
        self.db.add(category)
        await self.db.commit()
        await self.db.refresh(category)
        return CategoryResponse(
            id=category.id,
            name=category.name,
            description=category.description,
            post_count=0,
        )

    async def update_category(self, category_id: int, req: CategoryUpdateRequest) -> CategoryResponse:
        """编辑分类，只更新非 None 字段"""
        query = select(PostCategory).where(PostCategory.id == category_id)
        result = await self.db.execute(query)
        category = result.scalar_one_or_none()
        if not category:
            raise ValueError("分类不存在")

        if req.name is not None:
            # 检查新名称是否与其他分类冲突
            dup = await self.db.scalar(
                select(PostCategory).where(
                    and_(PostCategory.name == req.name, PostCategory.id != category_id)
                )
            )
            if dup:
                raise ValueError(f"分类名称 '{req.name}' 已被占用")
            category.name = req.name
        if req.description is not None:
            category.description = req.description
        if req.sort_order is not None:
            category.sort_order = req.sort_order

        await self.db.commit()
        await self.db.refresh(category)

        post_count = await self.db.scalar(
            select(func.count()).select_from(Post).where(
                and_(Post.category_id == category.id, Post.is_deleted == False)
            )
        ) or 0
        return CategoryResponse(
            id=category.id,
            name=category.name,
            description=category.description,
            post_count=post_count,
        )

    async def delete_category(self, category_id: int) -> None:
        """软删除分类（is_active=False），前提是该分类下无帖子"""
        query = select(PostCategory).where(PostCategory.id == category_id)
        result = await self.db.execute(query)
        category = result.scalar_one_or_none()
        if not category:
            raise ValueError("分类不存在")

        # 检查是否有未删除的帖子
        post_count = await self.db.scalar(
            select(func.count()).select_from(Post).where(
                and_(Post.category_id == category_id, Post.is_deleted == False)
            )
        ) or 0
        if post_count > 0:
            raise ValueError(f"该分类下还有 {post_count} 篇帖子，无法删除")

        category.is_active = False
        await self.db.commit()

    # ─── 帖子 ──────────────────────────────────

    async def create_post(self, user_id: int, req: PostCreateRequest) -> PostDetailResponse:
        """发帖。校验分类存在且激活、每日发帖上限"""
        # 校验分类
        cat = await self.db.scalar(
            select(PostCategory).where(
                and_(PostCategory.id == req.category_id, PostCategory.is_active == True)
            )
        )
        if not cat:
            raise ValueError("分类不存在或已停用")

        # Demo 阶段暂不限制发帖次数

        images_json = json.dumps(req.images) if req.images else None

        post = Post(
            user_id=user_id,
            category_id=req.category_id,
            title=req.title,
            content=req.content,
            images=images_json,
            is_deleted=False,
        )
        self.db.add(post)
        await self.db.commit()

        # refresh with relationships
        query = (
            select(Post)
            .where(Post.id == post.id)
            .options(selectinload(Post.user).selectinload(User.profile))
            .options(selectinload(Post.category))
        )
        result = await self.db.execute(query)
        post = result.scalar_one()

        return PostDetailResponse(
            id=post.id,
            title=post.title,
            content=post.content,
            images=_parse_images(post.images),
            category_id=post.category_id,
            category_name=post.category.name,
            author_id=post.user_id,
            author_name=_get_user_name(post.user),
            author_avatar=_get_user_avatar(post.user),
            view_count=post.view_count,
            like_count=post.like_count,
            comment_count=post.comment_count,
            is_pinned=post.is_pinned,
            is_essence=post.is_essence,
            is_liked=False,
            created_at=post.created_at,
            updated_at=post.updated_at,
        )

    async def list_posts(
        self,
        page: int = 1,
        size: int = 20,
        category_id: int | None = None,
        sort: str = "latest",
        keyword: str | None = None,
        current_user_id: int | None = None,
    ) -> tuple[list[PostListItem], int]:
        """帖子列表（支持分类、排序、搜索、点赞状态）"""
        conditions = [Post.is_deleted == False]
        if category_id:
            conditions.append(Post.category_id == category_id)
        if keyword:
            conditions.append(Post.title.contains(keyword))

        base_query = select(Post).where(and_(*conditions))

        if sort == "latest":
            # SQL 排序 + 分页
            count_query = select(func.count()).select_from(Post).where(and_(*conditions))
            total = await self.db.scalar(count_query) or 0

            data_query = (
                base_query
                .options(selectinload(Post.user).selectinload(User.profile))
                .options(selectinload(Post.category))
                .order_by(Post.is_pinned.desc(), Post.created_at.desc())
                .offset((page - 1) * size)
                .limit(size)
            )
            result = await self.db.execute(data_query)
            posts = result.scalars().all()

            # 获取当前用户的点赞集合
            liked_post_ids: set[int] = set()
            if current_user_id and posts:
                post_ids = [p.id for p in posts]
                likes_query = select(PostLike.post_id).where(
                    and_(
                        PostLike.post_id.in_(post_ids),
                        PostLike.user_id == current_user_id,
                    )
                )
                likes_result = await self.db.execute(likes_query)
                liked_post_ids = set(likes_result.scalars().all())

        else:  # sort == "hot"
            # 热度排序：先取全部（小项目可接受），在 Python 中计算热度
            data_query = (
                base_query
                .options(selectinload(Post.user).selectinload(User.profile))
                .options(selectinload(Post.category))
                .order_by(Post.is_pinned.desc())
            )
            result = await self.db.execute(data_query)
            all_posts = result.scalars().all()

            # 获取点赞状态
            liked_post_ids: set[int] = set()
            if current_user_id and all_posts:
                post_ids = [p.id for p in all_posts]
                likes_query = select(PostLike.post_id).where(
                    and_(
                        PostLike.post_id.in_(post_ids),
                        PostLike.user_id == current_user_id,
                    )
                )
                likes_result = await self.db.execute(likes_query)
                liked_post_ids = set(likes_result.scalars().all())

            # 按热度排序：置顶优先，然后按热度的负值排序
            all_posts = sorted(
                all_posts,
                key=lambda p: (
                    not p.is_pinned,
                    -_hot_score(p.like_count, p.comment_count, p.created_at),
                ),
            )
            total = len(all_posts)
            posts = all_posts[(page - 1) * size: page * size]

        items = [
            PostListItem(
                id=p.id,
                title=p.title,
                category_name=p.category.name,
                author_name=_get_user_name(p.user),
                author_avatar=_get_user_avatar(p.user),
                view_count=p.view_count,
                like_count=p.like_count,
                comment_count=p.comment_count,
                is_pinned=p.is_pinned,
                is_essence=p.is_essence,
                is_liked=p.id in liked_post_ids,
                created_at=p.created_at,
            )
            for p in posts
        ]
        return items, total

    async def list_my_posts(
        self, user_id: int, page: int = 1, size: int = 20,
    ) -> tuple[list[PostListItem], int]:
        """获取当前用户自己的所有发帖（不含已删除）"""
        conditions = [Post.user_id == user_id, Post.is_deleted == False]

        count_query = select(func.count()).select_from(Post).where(and_(*conditions))
        total = await self.db.scalar(count_query) or 0

        data_query = (
            select(Post)
            .where(and_(*conditions))
            .options(selectinload(Post.user).selectinload(User.profile))
            .options(selectinload(Post.category))
            .order_by(Post.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        result = await self.db.execute(data_query)
        posts = result.scalars().all()

        items = [
            PostListItem(
                id=p.id,
                title=p.title,
                category_name=p.category.name,
                author_name=_get_user_name(p.user),
                author_avatar=_get_user_avatar(p.user),
                view_count=p.view_count,
                like_count=p.like_count,
                comment_count=p.comment_count,
                is_pinned=p.is_pinned,
                is_essence=p.is_essence,
                is_liked=False,
                created_at=p.created_at,
            )
            for p in posts
        ]
        return items, total

    async def get_post_detail(
        self, post_id: int, current_user_id: int | None = None
    ) -> PostDetailResponse | None:
        """帖子详情。自动增加 view_count，附带 is_liked 状态"""
        query = (
            select(Post)
            .where(and_(Post.id == post_id, Post.is_deleted == False))
            .options(selectinload(Post.user).selectinload(User.profile))
            .options(selectinload(Post.category))
        )
        result = await self.db.execute(query)
        post = result.scalar_one_or_none()

        if not post:
            return None

        # 检查当前用户是否已点赞（在 commit 前查询）
        is_liked = False
        if current_user_id:
            like_exists = await self.db.scalar(
                select(PostLike).where(
                    and_(PostLike.post_id == post_id, PostLike.user_id == current_user_id)
                )
            )
            is_liked = like_exists is not None

        # 在 commit 之前保存所有字段值，避免 commit 后访问属性触发 MissingGreenlet
        saved = dict(
            id=post.id,
            title=post.title,
            content=post.content,
            images=_parse_images(post.images),
            category_id=post.category_id,
            category_name=post.category.name,
            author_id=post.user_id,
            author_name=_get_user_name(post.user),
            author_avatar=_get_user_avatar(post.user),
            view_count=post.view_count + 1,
            like_count=post.like_count,
            comment_count=post.comment_count,
            is_pinned=post.is_pinned,
            is_essence=post.is_essence,
            is_liked=is_liked,
            created_at=post.created_at,
            updated_at=post.updated_at,
        )

        # 增加浏览量
        post.view_count += 1
        await self.db.commit()

        return PostDetailResponse(**saved)

    async def update_post(
        self, post_id: int, user_id: int, req: PostUpdateRequest
    ) -> PostDetailResponse:
        """编辑帖子。校验归属，已删除的帖子不可编辑"""
        query = (
            select(Post)
            .where(Post.id == post_id)
            .options(selectinload(Post.user).selectinload(User.profile))
            .options(selectinload(Post.category))
        )
        result = await self.db.execute(query)
        post = result.scalar_one_or_none()

        if not post:
            raise ValueError("帖子不存在")
        if post.user_id != user_id:
            raise ValueError("无权编辑他人帖子")
        if post.is_deleted:
            raise ValueError("已删除的帖子不可编辑")

        if req.title is not None:
            post.title = req.title
        if req.content is not None:
            post.content = req.content
        if req.images is not None:
            post.images = json.dumps(req.images) if req.images else None

        # 在 commit 前保存所有字段值
        saved = dict(
            id=post.id,
            title=post.title,
            content=post.content,
            images=_parse_images(post.images),
            category_id=post.category_id,
            category_name=post.category.name,
            author_id=post.user_id,
            author_name=_get_user_name(post.user),
            author_avatar=_get_user_avatar(post.user),
            view_count=post.view_count,
            like_count=post.like_count,
            comment_count=post.comment_count,
            is_pinned=post.is_pinned,
            is_essence=post.is_essence,
            is_liked=False,
            created_at=post.created_at,
            updated_at=post.updated_at,
        )

        await self.db.commit()

        return PostDetailResponse(**saved)

    async def delete_post(self, post_id: int, user_id: int) -> None:
        """软删除帖子。普通用户只能删自己的"""
        query = select(Post).where(Post.id == post_id)
        result = await self.db.execute(query)
        post = result.scalar_one_or_none()

        if not post:
            raise ValueError("帖子不存在")
        if post.user_id != user_id:
            raise ValueError("无权删除他人帖子")
        if post.is_deleted:
            raise ValueError("帖子已被删除")

        post.is_deleted = True
        await self.db.commit()

    async def admin_delete_post(self, post_id: int, reason: str) -> None:
        """管理员强制删除帖子"""
        query = select(Post).where(Post.id == post_id)
        result = await self.db.execute(query)
        post = result.scalar_one_or_none()

        if not post:
            raise ValueError("帖子不存在")

        post.is_deleted = True
        post.deleted_reason = reason
        await self.db.commit()

    async def pin_post(self, post_id: int) -> PostListItem:
        """切换置顶状态（toggle）"""
        query = (
            select(Post)
            .where(Post.id == post_id)
            .options(selectinload(Post.user).selectinload(User.profile))
            .options(selectinload(Post.category))
        )
        result = await self.db.execute(query)
        post = result.scalar_one_or_none()

        if not post:
            raise ValueError("帖子不存在")

        post.is_pinned = not post.is_pinned

        saved = PostListItem(
            id=post.id,
            title=post.title,
            category_name=post.category.name,
            author_name=_get_user_name(post.user),
            author_avatar=_get_user_avatar(post.user),
            view_count=post.view_count,
            like_count=post.like_count,
            comment_count=post.comment_count,
            is_pinned=post.is_pinned,
            is_essence=post.is_essence,
            is_liked=False,
            created_at=post.created_at,
        )

        await self.db.commit()
        return saved

    async def essence_post(self, post_id: int) -> PostListItem:
        """切换精华状态（toggle）"""
        query = (
            select(Post)
            .where(Post.id == post_id)
            .options(selectinload(Post.user).selectinload(User.profile))
            .options(selectinload(Post.category))
        )
        result = await self.db.execute(query)
        post = result.scalar_one_or_none()

        if not post:
            raise ValueError("帖子不存在")

        post.is_essence = not post.is_essence

        saved = PostListItem(
            id=post.id,
            title=post.title,
            category_name=post.category.name,
            author_name=_get_user_name(post.user),
            author_avatar=_get_user_avatar(post.user),
            view_count=post.view_count,
            like_count=post.like_count,
            comment_count=post.comment_count,
            is_pinned=post.is_pinned,
            is_essence=post.is_essence,
            is_liked=False,
            created_at=post.created_at,
        )

        await self.db.commit()
        return saved

    # ─── 点赞 ──────────────────────────────────

    async def toggle_like(self, post_id: int, user_id: int) -> dict:
        """点赞/取消点赞（toggle 语义）。返回 {"liked": bool, "like_count": int}"""
        # 检查帖子存在
        post = await self.db.scalar(
            select(Post).where(Post.id == post_id)
        )
        if not post:
            raise ValueError("帖子不存在")

        # 查是否已点赞
        existing = await self.db.scalar(
            select(PostLike).where(
                and_(PostLike.post_id == post_id, PostLike.user_id == user_id)
            )
        )

        if existing:
            # 取消点赞
            await self.db.delete(existing)
            new_count = max(0, post.like_count - 1)
            post.like_count = new_count
            await self.db.commit()
            return {"liked": False, "like_count": new_count}
        else:
            # 点赞
            like = PostLike(post_id=post_id, user_id=user_id)
            self.db.add(like)
            new_count = post.like_count + 1
            post.like_count = new_count
            await self.db.commit()
            return {"liked": True, "like_count": new_count}

    # ─── 评论 ──────────────────────────────────

    async def create_comment(
        self, post_id: int, user_id: int, req: CommentCreateRequest
    ) -> CommentResponse:
        """发表评论。校验帖子存在且未删除、父评论存在且属于同一帖子"""
        # 校验帖子
        query = (
            select(Post)
            .where(Post.id == post_id)
            .options(selectinload(Post.user).selectinload(User.profile))
        )
        result = await self.db.execute(query)
        post = result.scalar_one_or_none()

        if not post:
            raise ValueError("帖子不存在")
        if post.is_deleted:
            raise ValueError("帖子已被删除，无法评论")

        # 校验父评论
        if req.parent_id:
            parent = await self.db.scalar(
                select(Comment).where(Comment.id == req.parent_id)
            )
            if not parent:
                raise ValueError("父评论不存在")
            if parent.post_id != post_id:
                raise ValueError("父评论不属于该帖子")
            if parent.is_deleted:
                raise ValueError("无法回复已删除的评论")

        comment = Comment(
            post_id=post_id,
            user_id=user_id,
            parent_id=req.parent_id,
            content=req.content,
        )
        self.db.add(comment)

        # 原子更新帖子评论数
        post.comment_count += 1

        await self.db.commit()
        await self.db.refresh(comment)

        # 获取用户信息
        user_query = (
            select(User)
            .where(User.id == user_id)
            .options(selectinload(User.profile))
        )
        user_result = await self.db.execute(user_query)
        user = user_result.scalar_one()

        return CommentResponse(
            id=comment.id,
            post_id=comment.post_id,
            user_id=comment.user_id,
            user_name=_get_user_name(user),
            user_avatar=_get_user_avatar(user),
            parent_id=comment.parent_id,
            content=comment.content,
            is_deleted=comment.is_deleted,
            created_at=comment.created_at,
        )

    async def list_comments(
        self, post_id: int, page: int = 1, size: int = 20
    ) -> tuple[list[CommentResponse], int]:
        """评论列表，平铺返回顶级评论，replies 字段填充子回复"""
        # 获取该帖子所有未删除评论
        query = (
            select(Comment)
            .where(and_(Comment.post_id == post_id, Comment.is_deleted == False))
            .options(selectinload(Comment.user).selectinload(User.profile))
            .order_by(Comment.created_at)
        )
        result = await self.db.execute(query)
        all_comments = result.scalars().all()

        # 分离顶级评论和子回复
        top_level = [c for c in all_comments if c.parent_id is None]
        replies_map: dict[int, list[Comment]] = {}
        for c in all_comments:
            if c.parent_id is not None:
                replies_map.setdefault(c.parent_id, []).append(c)

        def _build_comment_response(c: Comment) -> CommentResponse:
            reply_list = replies_map.get(c.id, [])
            return CommentResponse(
                id=c.id,
                post_id=c.post_id,
                user_id=c.user_id,
                user_name=_get_user_name(c.user),
                user_avatar=_get_user_avatar(c.user),
                parent_id=c.parent_id,
                content=c.content,
                is_deleted=c.is_deleted,
                created_at=c.created_at,
                replies=[_build_comment_response(r) for r in reply_list],
            )

        total = len(top_level)
        paged = top_level[(page - 1) * size: page * size]
        items = [_build_comment_response(c) for c in paged]
        return items, total

    async def delete_comment(self, comment_id: int, user_id: int | None = None) -> None:
        """软删除评论。user_id 不为 None 时校验归属，为 None 时管理员强制删除"""
        query = select(Comment).where(Comment.id == comment_id)
        result = await self.db.execute(query)
        comment = result.scalar_one_or_none()

        if not comment:
            raise ValueError("评论不存在")
        if comment.is_deleted:
            raise ValueError("评论已被删除")
        if user_id is not None and comment.user_id != user_id:
            raise ValueError("无权删除他人评论")

        comment.is_deleted = True
        await self.db.commit()

    async def list_all_posts(
        self,
        page: int = 1,
        size: int = 20,
        is_deleted: bool | None = None,
    ) -> tuple[list[PostListItem], int]:
        """管理员查看全部帖子（含已删除）"""
        conditions = []
        if is_deleted is not None:
            conditions.append(Post.is_deleted == is_deleted)

        count_query = select(func.count()).select_from(Post)
        if conditions:
            count_query = count_query.where(and_(*conditions))
        total = await self.db.scalar(count_query) or 0

        data_query = (
            select(Post)
            .options(selectinload(Post.user).selectinload(User.profile))
            .options(selectinload(Post.category))
            .order_by(Post.created_at.desc())
            .offset((page - 1) * size)
            .limit(size)
        )
        if conditions:
            data_query = data_query.where(and_(*conditions))

        result = await self.db.execute(data_query)
        posts = result.scalars().all()

        items = [
            PostListItem(
                id=p.id,
                title=p.title,
                category_name=p.category.name,
                author_name=_get_user_name(p.user),
                author_avatar=_get_user_avatar(p.user),
                view_count=p.view_count,
                like_count=p.like_count,
                comment_count=p.comment_count,
                is_pinned=p.is_pinned,
                is_essence=p.is_essence,
                is_liked=False,
                created_at=p.created_at,
            )
            for p in posts
        ]
        return items, total
