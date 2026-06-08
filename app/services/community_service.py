"""社区服务"""

from sqlalchemy.ext.asyncio import AsyncSession


class CommunityService:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ─── 分类 ───
    # TODO: list_categories() -> list[PostCategory]
    # TODO: create_category(req) -> PostCategory
    # TODO: update_category(category_id, req) -> PostCategory
    # TODO: delete_category(category_id) -> None

    # ─── 帖子 ───
    # TODO: create_post(user_id, req) -> Post
    # TODO: list_posts(page, size, category_id, sort, keyword, current_user_id) -> (list, total)
    # TODO: get_post_detail(post_id, current_user_id) -> dict | None
    # TODO: update_post(post_id, user_id, req) -> Post
    # TODO: delete_post(post_id, user_id) -> None
    # TODO: admin_delete_post(post_id, reason) -> None
    # TODO: pin_post(post_id) -> Post
    # TODO: essence_post(post_id) -> Post

    # ─── 点赞 ───
    # TODO: toggle_like(post_id, user_id) -> dict

    # ─── 评论 ───
    # TODO: create_comment(post_id, user_id, req) -> Comment
    # TODO: list_comments(post_id, page, size) -> (list, total)
    # TODO: delete_comment(comment_id, user_id) -> None
