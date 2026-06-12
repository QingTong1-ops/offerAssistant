"""社区模块单元测试"""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.admin import Admin
from app.security import create_access_token, hash_password
from app.services.auth_service import _fallback_store
from tests.conftest import TestAsyncSessionLocal

# ── URL ────────────────────────────────────────────────────────
CATEGORIES_URL = "/api/community/categories"
POSTS_URL = "/api/community/posts"
ADMIN_CATEGORIES_URL = "/api/admin/community/categories"
ADMIN_POSTS_URL = "/api/admin/community/posts"
ADMIN_COMMENTS_URL = "/api/admin/community/comments"

TEST_EMAIL = "test_a@example.com"
TEST_EMAIL_B = "test_b@example.com"
TEST_PASSWORD = "pass1234"
ADMIN_USERNAME = "test_cm_admin"
ADMIN_PASSWORD = "admin123"

# ── helpers ────────────────────────────────────────────────────
async def _register_and_login(client: AsyncClient, email: str, password: str) -> str:
    """注册用户并登录，返回 access_token"""
    await client.post("/api/auth/send-code", json={"account": email, "code_type": "register"})
    code = _fallback_store[email][0]
    await client.post("/api/auth/register", json={
        "register_type": "email", "account": email,
        "password": password, "code": code,
    })
    resp = await client.post("/api/auth/login", json={"account": email, "password": password})
    return resp.json()["data"]["access_token"]


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _ensure_admin() -> str:
    """在测试库中创建管理员并返回 access_token"""
    async with TestAsyncSessionLocal() as db:
        result = await db.execute(select(Admin).where(Admin.username == ADMIN_USERNAME))
        admin = result.scalar_one_or_none()
        if not admin:
            admin = Admin(
                username=ADMIN_USERNAME,
                password_hash=hash_password(ADMIN_PASSWORD),
                role="admin",
            )
            db.add(admin)
            await db.commit()
            await db.refresh(admin)
        _admin_token_cache = create_access_token({"sub": str(admin.id)})
        return _admin_token_cache


async def _seed_category(
    client: AsyncClient, admin_token: str,
    name: str = "面试经验", description: str = "分享面试经历",
) -> int:
    """通过 API 创建分类并返回 ID"""
    resp = await client.post(
        ADMIN_CATEGORIES_URL,
        json={"name": name, "description": description},
        headers=_auth_header(admin_token),
    )
    return resp.json()["data"]["id"]


def _post_body(category_id: int, **overrides) -> dict:
    """快捷构造帖子请求体"""
    return {
        "category_id": category_id,
        "title": "测试帖子标题",
        "content": "这是一条测试帖子的内容，至少要有十个字以上才行",
        **overrides,
    }


def _comment_body(content: str = "这是一条测试评论", **overrides) -> dict:
    """快捷构造评论请求体"""
    return {"content": content, **overrides}


# ════════════════════════════════════════════════════════════════
# 分类
# ════════════════════════════════════════════════════════════════

class TestListCategories:
    """GET /api/community/categories"""

    @pytest.mark.asyncio
    async def test_list_empty(self, client: AsyncClient):
        """无分类时返回空列表"""
        resp = await client.get(CATEGORIES_URL)
        data = resp.json()
        assert data["code"] == 0
        assert data["data"] == []

    @pytest.mark.asyncio
    async def test_list_with_data(self, client: AsyncClient):
        """有分类时返回列表（含帖子数）"""
        admin_token = await _ensure_admin()
        await _seed_category(client, admin_token, "面试经验")
        await _seed_category(client, admin_token, "技术讨论")
        resp = await client.get(CATEGORIES_URL)
        data = resp.json()
        assert data["code"] == 0
        assert len(data["data"]) == 2
        assert data["data"][0]["post_count"] == 0


class TestAdminCreateCategory:
    """POST /api/admin/community/categories"""

    @pytest.mark.asyncio
    async def test_create_ok(self, client: AsyncClient):
        """管理员创建分类成功"""
        admin_token = await _ensure_admin()
        resp = await client.post(
            ADMIN_CATEGORIES_URL,
            json={"name": "算法刷题", "description": "算法练习讨论"},
            headers=_auth_header(admin_token),
        )
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["name"] == "算法刷题"

    @pytest.mark.asyncio
    async def test_create_duplicate(self, client: AsyncClient):
        """同名分类创建失败"""
        admin_token = await _ensure_admin()
        await _seed_category(client, admin_token, "独家秘笈")
        resp = await client.post(
            ADMIN_CATEGORIES_URL,
            json={"name": "独家秘笈"},
            headers=_auth_header(admin_token),
        )
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_create_no_auth(self, client: AsyncClient):
        """普通用户不能创建分类，应返回 401"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.post(
            ADMIN_CATEGORIES_URL,
            json={"name": "用户创建分类"},
            headers=_auth_header(token),
        )
        assert resp.status_code == 401


class TestAdminUpdateCategory:
    """PUT /api/admin/community/categories/{id}"""

    @pytest.mark.asyncio
    async def test_update_ok(self, client: AsyncClient):
        """管理员编辑分类成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token, "旧名称")
        resp = await client.put(
            f"{ADMIN_CATEGORIES_URL}/{cat_id}",
            json={"name": "新名称", "sort_order": 10},
            headers=_auth_header(admin_token),
        )
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["name"] == "新名称"


class TestAdminDeleteCategory:
    """DELETE /api/admin/community/categories/{id}"""

    @pytest.mark.asyncio
    async def test_delete_empty_category(self, client: AsyncClient):
        """删除无帖子的分类成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token, "待删除分类")
        resp = await client.delete(
            f"{ADMIN_CATEGORIES_URL}/{cat_id}",
            headers=_auth_header(admin_token),
        )
        assert resp.json()["code"] == 0
        # 确认已软删除
        list_resp = await client.get(CATEGORIES_URL)
        assert len(list_resp.json()["data"]) == 0

    @pytest.mark.asyncio
    async def test_delete_category_with_posts(self, client: AsyncClient):
        """有帖子的分类不能删除"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token, "有帖子的分类")
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        resp = await client.delete(
            f"{ADMIN_CATEGORIES_URL}/{cat_id}",
            headers=_auth_header(admin_token),
        )
        assert resp.status_code == 400


# ════════════════════════════════════════════════════════════════
# 帖子 — 创建
# ════════════════════════════════════════════════════════════════

class TestCreatePost:
    """POST /api/community/posts"""

    @pytest.mark.asyncio
    async def test_create_ok(self, client: AsyncClient):
        """正常发帖应返回成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["title"] == "测试帖子标题"
        assert data["data"]["view_count"] == 0

    @pytest.mark.asyncio
    async def test_create_no_auth(self, client: AsyncClient):
        """未登录发帖应返回 403"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        resp = await client.post(POSTS_URL, json=_post_body(cat_id))
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_create_short_title(self, client: AsyncClient):
        """标题不足 2 字应返回 422"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.post(
            POSTS_URL, json=_post_body(cat_id, title=""), headers=_auth_header(token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_create_short_content(self, client: AsyncClient):
        """正文为空应返回 422"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.post(
            POSTS_URL, json=_post_body(cat_id, content=""), headers=_auth_header(token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_create_category_not_found(self, client: AsyncClient):
        """分类不存在应返回 400"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.post(
            POSTS_URL, json=_post_body(category_id=99999), headers=_auth_header(token),
        )
        assert resp.status_code == 400


# ════════════════════════════════════════════════════════════════
# 帖子 — 列表 & 详情
# ════════════════════════════════════════════════════════════════

class TestListPosts:
    """GET /api/community/posts"""

    @pytest.mark.asyncio
    async def test_list_empty(self, client: AsyncClient):
        """无帖子时返回空列表"""
        resp = await client.get(POSTS_URL)
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["items"] == []

    @pytest.mark.asyncio
    async def test_list_hot_sort(self, client: AsyncClient):
        """按热门排序返回帖子"""
        resp = await client.get(POSTS_URL, params={"sort": "hot"})
        assert resp.json()["code"] == 0

    @pytest.mark.asyncio
    async def test_list_filter_category(self, client: AsyncClient):
        """按分类筛选帖子"""
        admin_token = await _ensure_admin()
        cat_a = await _seed_category(client, admin_token, "A类")
        cat_b = await _seed_category(client, admin_token, "B类")
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        await client.post(POSTS_URL, json=_post_body(cat_a, title="A帖"), headers=_auth_header(token))
        await client.post(POSTS_URL, json=_post_body(cat_b, title="B帖"), headers=_auth_header(token))

        resp = await client.get(POSTS_URL, params={"category_id": cat_a})
        data = resp.json()
        assert data["data"]["total"] == 1
        assert data["data"]["items"][0]["category_name"] == "A类"

    @pytest.mark.asyncio
    async def test_list_filter_keyword(self, client: AsyncClient):
        """按关键词搜索帖子"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        await client.post(
            POSTS_URL, json=_post_body(cat_id, title="Redis面试题总结"), headers=_auth_header(token),
        )
        await client.post(
            POSTS_URL, json=_post_body(cat_id, title="MySQL优化经验"), headers=_auth_header(token),
        )
        resp = await client.get(POSTS_URL, params={"keyword": "Redis"})
        assert resp.json()["data"]["total"] == 1

    @pytest.mark.asyncio
    async def test_deleted_post_not_in_list(self, client: AsyncClient):
        """已删除的帖子不出现在公开列表"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]
        await client.delete(f"{POSTS_URL}/{post_id}", headers=_auth_header(token))

        resp = await client.get(POSTS_URL)
        assert resp.json()["data"]["total"] == 0


class TestListMyPosts:
    """GET /api/community/posts/my"""

    @pytest.mark.asyncio
    async def test_list_my_posts_empty(self, client: AsyncClient):
        """新用户的发帖列表为空"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.get(f"{POSTS_URL}/my", headers=_auth_header(token))
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["items"] == []
        assert data["data"]["total"] == 0

    @pytest.mark.asyncio
    async def test_list_my_posts_only_own(self, client: AsyncClient):
        """只能看到自己的帖子"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token_a = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        token_b = await _register_and_login(client, TEST_EMAIL_B, TEST_PASSWORD)
        await client.post(POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token_a))
        await client.post(POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token_b))

        resp = await client.get(f"{POSTS_URL}/my", headers=_auth_header(token_a))
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["total"] == 1
        assert data["data"]["items"][0]["author_name"] != ""

    @pytest.mark.asyncio
    async def test_list_my_posts_no_auth(self, client: AsyncClient):
        """未登录访问应返回 403"""
        resp = await client.get(f"{POSTS_URL}/my")
        assert resp.status_code == 403


class TestGetPostDetail:
    """GET /api/community/posts/{id}"""

    @pytest.mark.asyncio
    async def test_get_detail_ok(self, client: AsyncClient):
        """查看帖子详情，浏览量应增加"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]

        resp = await client.get(f"{POSTS_URL}/{post_id}")
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["title"] == "测试帖子标题"
        assert data["data"]["view_count"] == 1  # 第一次查看 +1

    @pytest.mark.asyncio
    async def test_get_detail_not_found(self, client: AsyncClient):
        """不存在的帖子应返回 404"""
        resp = await client.get(f"{POSTS_URL}/99999")
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_get_detail_deleted_returns_404(self, client: AsyncClient):
        """已删除的帖子应返回 404"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]
        await client.delete(f"{POSTS_URL}/{post_id}", headers=_auth_header(token))

        resp = await client.get(f"{POSTS_URL}/{post_id}")
        assert resp.status_code == 404


# ════════════════════════════════════════════════════════════════
# 帖子 — 编辑 & 删除
# ════════════════════════════════════════════════════════════════

class TestUpdatePost:
    """PUT /api/community/posts/{id}"""

    @pytest.mark.asyncio
    async def test_update_ok(self, client: AsyncClient):
        """作者编辑自己帖子成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]

        resp = await client.put(
            f"{POSTS_URL}/{post_id}",
            json={"title": "修改后的标题"},
            headers=_auth_header(token),
        )
        assert resp.json()["code"] == 0
        assert resp.json()["data"]["title"] == "修改后的标题"

    @pytest.mark.asyncio
    async def test_update_not_owner(self, client: AsyncClient):
        """非作者编辑他人帖子应返回 400"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token_a = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        token_b = await _register_and_login(client, TEST_EMAIL_B, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token_a),
        )
        post_id = create_resp.json()["data"]["id"]

        resp = await client.put(
            f"{POSTS_URL}/{post_id}",
            json={"title": "B修改A的帖子"},
            headers=_auth_header(token_b),
        )
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_update_deleted_post(self, client: AsyncClient):
        """编辑已删除的帖子应失败"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]
        await client.delete(f"{POSTS_URL}/{post_id}", headers=_auth_header(token))

        resp = await client.put(
            f"{POSTS_URL}/{post_id}",
            json={"title": "试图编辑已删除"},
            headers=_auth_header(token),
        )
        assert resp.status_code == 400


class TestDeletePost:
    """DELETE /api/community/posts/{id}"""

    @pytest.mark.asyncio
    async def test_delete_ok(self, client: AsyncClient):
        """作者删除自己帖子成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]

        resp = await client.delete(f"{POSTS_URL}/{post_id}", headers=_auth_header(token))
        assert resp.json()["code"] == 0

    @pytest.mark.asyncio
    async def test_delete_not_owner(self, client: AsyncClient):
        """非作者删除他人帖子应返回 400"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token_a = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        token_b = await _register_and_login(client, TEST_EMAIL_B, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token_a),
        )
        post_id = create_resp.json()["data"]["id"]

        resp = await client.delete(f"{POSTS_URL}/{post_id}", headers=_auth_header(token_b))
        assert resp.status_code == 400


# ════════════════════════════════════════════════════════════════
# 点赞
# ════════════════════════════════════════════════════════════════

class TestToggleLike:
    """POST /api/community/posts/{id}/like"""

    @pytest.mark.asyncio
    async def test_like_ok(self, client: AsyncClient):
        """点赞成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]

        resp = await client.post(f"{POSTS_URL}/{post_id}/like", headers=_auth_header(token))
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["liked"] is True
        assert data["data"]["like_count"] == 1

    @pytest.mark.asyncio
    async def test_unlike_toggle(self, client: AsyncClient):
        """再次调用取消点赞"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]

        # 第一次：点赞
        await client.post(f"{POSTS_URL}/{post_id}/like", headers=_auth_header(token))
        # 第二次：取消
        resp = await client.post(f"{POSTS_URL}/{post_id}/like", headers=_auth_header(token))
        data = resp.json()
        assert data["data"]["liked"] is False
        assert data["data"]["like_count"] == 0

    @pytest.mark.asyncio
    async def test_like_post_not_found(self, client: AsyncClient):
        """点赞不存在的帖子应返回 400"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.post(f"{POSTS_URL}/99999/like", headers=_auth_header(token))
        assert resp.status_code == 400


# ════════════════════════════════════════════════════════════════
# 评论
# ════════════════════════════════════════════════════════════════

class TestCreateComment:
    """POST /api/community/posts/{id}/comments"""

    @pytest.mark.asyncio
    async def test_create_ok(self, client: AsyncClient):
        """正常评论成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]

        resp = await client.post(
            f"{POSTS_URL}/{post_id}/comments",
            json=_comment_body(),
            headers=_auth_header(token),
        )
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["content"] == "这是一条测试评论"

    @pytest.mark.asyncio
    async def test_create_nested_reply(self, client: AsyncClient):
        """回复某条评论（嵌套评论）"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]
        comment_resp = await client.post(
            f"{POSTS_URL}/{post_id}/comments",
            json=_comment_body("一级评论"),
            headers=_auth_header(token),
        )
        parent_id = comment_resp.json()["data"]["id"]

        resp = await client.post(
            f"{POSTS_URL}/{post_id}/comments",
            json=_comment_body("回复一级评论", parent_id=parent_id),
            headers=_auth_header(token),
        )
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["parent_id"] == parent_id

    @pytest.mark.asyncio
    async def test_create_post_not_found(self, client: AsyncClient):
        """对不存在的帖子评论应返回 400"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.post(
            f"{POSTS_URL}/99999/comments",
            json=_comment_body(),
            headers=_auth_header(token),
        )
        assert resp.status_code == 400


class TestListComments:
    """GET /api/community/posts/{id}/comments"""

    @pytest.mark.asyncio
    async def test_list_with_nested(self, client: AsyncClient):
        """评论列表包含嵌套结构"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]

        # 发一条顶级评论
        await client.post(
            f"{POSTS_URL}/{post_id}/comments",
            json=_comment_body("顶层"),
            headers=_auth_header(token),
        )

        resp = await client.get(f"{POSTS_URL}/{post_id}/comments")
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["total"] == 1
        assert len(data["data"]["items"]) == 1


class TestDeleteComment:
    """DELETE /api/community/comments/{id}"""

    @pytest.mark.asyncio
    async def test_delete_own_ok(self, client: AsyncClient):
        """删除自己的评论成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]
        comment_resp = await client.post(
            f"{POSTS_URL}/{post_id}/comments",
            json=_comment_body(),
            headers=_auth_header(token),
        )
        comment_id = comment_resp.json()["data"]["id"]

        resp = await client.delete(
            f"/api/community/comments/{comment_id}",
            headers=_auth_header(token),
        )
        assert resp.json()["code"] == 0

    @pytest.mark.asyncio
    async def test_delete_not_owner(self, client: AsyncClient):
        """删除他人的评论应返回 400"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token_a = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        token_b = await _register_and_login(client, TEST_EMAIL_B, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token_a),
        )
        post_id = create_resp.json()["data"]["id"]
        comment_resp = await client.post(
            f"{POSTS_URL}/{post_id}/comments",
            json=_comment_body(),
            headers=_auth_header(token_a),
        )
        comment_id = comment_resp.json()["data"]["id"]

        resp = await client.delete(
            f"/api/community/comments/{comment_id}",
            headers=_auth_header(token_b),
        )
        assert resp.status_code == 400


# ════════════════════════════════════════════════════════════════
# 管理端 — 帖子管理
# ════════════════════════════════════════════════════════════════

class TestAdminDeletePost:
    """DELETE /api/admin/community/posts/{id}"""

    @pytest.mark.asyncio
    async def test_admin_force_delete(self, client: AsyncClient):
        """管理员强制删除他人帖子成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]

        resp = await client.request(
            "DELETE", f"{ADMIN_POSTS_URL}/{post_id}",
            json={"reason": "违规内容"},
            headers=_auth_header(admin_token),
        )
        assert resp.json()["code"] == 0


class TestAdminPinPost:
    """PUT /api/admin/community/posts/{id}/pin"""

    @pytest.mark.asyncio
    async def test_pin_toggle(self, client: AsyncClient):
        """置顶/取消置顶切换成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]

        # 置顶
        resp = await client.put(
            f"{ADMIN_POSTS_URL}/{post_id}/pin",
            headers=_auth_header(admin_token),
        )
        assert resp.json()["data"]["is_pinned"] is True
        # 取消置顶
        resp = await client.put(
            f"{ADMIN_POSTS_URL}/{post_id}/pin",
            headers=_auth_header(admin_token),
        )
        assert resp.json()["data"]["is_pinned"] is False


class TestAdminEssencePost:
    """PUT /api/admin/community/posts/{id}/essence"""

    @pytest.mark.asyncio
    async def test_essence_toggle(self, client: AsyncClient):
        """精华/取消精华切换成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]

        resp = await client.put(
            f"{ADMIN_POSTS_URL}/{post_id}/essence",
            headers=_auth_header(admin_token),
        )
        assert resp.json()["data"]["is_essence"] is True


class TestAdminListAllPosts:
    """GET /api/admin/community/posts"""

    @pytest.mark.asyncio
    async def test_list_all_including_deleted(self, client: AsyncClient):
        """管理员可以查看已删除的帖子"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]
        await client.delete(f"{POSTS_URL}/{post_id}", headers=_auth_header(token))

        resp = await client.get(
            ADMIN_POSTS_URL,
            headers=_auth_header(admin_token),
            params={"is_deleted": True},
        )
        assert resp.json()["data"]["total"] == 1


class TestAdminDeleteComment:
    """DELETE /api/admin/community/comments/{id}"""

    @pytest.mark.asyncio
    async def test_admin_force_delete_comment(self, client: AsyncClient):
        """管理员强制删除他人评论成功"""
        admin_token = await _ensure_admin()
        cat_id = await _seed_category(client, admin_token)
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            POSTS_URL, json=_post_body(cat_id), headers=_auth_header(token),
        )
        post_id = create_resp.json()["data"]["id"]
        comment_resp = await client.post(
            f"{POSTS_URL}/{post_id}/comments",
            json=_comment_body(),
            headers=_auth_header(token),
        )
        comment_id = comment_resp.json()["data"]["id"]

        resp = await client.delete(
            f"{ADMIN_COMMENTS_URL}/{comment_id}",
            headers=_auth_header(admin_token),
        )
        assert resp.json()["code"] == 0
