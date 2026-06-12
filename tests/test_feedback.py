"""用户反馈模块单元测试"""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.admin import Admin
from app.security import create_access_token, hash_password
from app.services.auth_service import _fallback_store
from tests.conftest import TestAsyncSessionLocal

# ── URL ────────────────────────────────────────────────────────
FEEDBACK_URL = "/api/feedback"
ADMIN_FEEDBACK_URL = "/api/admin/feedback"

TEST_EMAIL = "test_fb_a@example.com"
TEST_EMAIL_B = "test_fb_b@example.com"
TEST_PASSWORD = "pass1234"
ADMIN_USERNAME = "test_fb_admin"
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
        return create_access_token({"sub": str(admin.id)})


def _feedback_body(**overrides) -> dict:
    """快捷构造反馈请求体"""
    return {
        "type": "bug",
        "title": "测试反馈标题",
        "content": "这是一条测试反馈的内容，至少要有十个字以上",
        **overrides,
    }


# ════════════════════════════════════════════════════════════════
# 用户端 — 提交反馈
# ════════════════════════════════════════════════════════════════

class TestCreateFeedback:
    """POST /api/feedback"""

    @pytest.mark.asyncio
    async def test_create_ok(self, client: AsyncClient):
        """正常提交反馈应返回成功"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token),
        )
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["status"] == "pending"
        assert data["data"]["title"] == "测试反馈标题"

    @pytest.mark.asyncio
    async def test_create_no_auth(self, client: AsyncClient):
        """未登录提交反馈应返回 403"""
        resp = await client.post(FEEDBACK_URL, json=_feedback_body())
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_create_invalid_token(self, client: AsyncClient):
        """无效 token 提交反馈应返回 401"""
        resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(),
            headers=_auth_header("invalid.token.here"),
        )
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_create_missing_title(self, client: AsyncClient):
        """缺少标题应返回 422"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        body = _feedback_body()
        del body["title"]
        resp = await client.post(FEEDBACK_URL, json=body, headers=_auth_header(token))
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_create_short_content(self, client: AsyncClient):
        """正文为空应返回 422"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(content=""),
            headers=_auth_header(token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_create_invalid_type(self, client: AsyncClient):
        """无效的反馈类型应返回 422"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(type="invalid_type"),
            headers=_auth_header(token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_create_daily_limit(self, client: AsyncClient):
        """每天最多 5 条反馈，超过应返回 400"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        for i in range(5):
            resp = await client.post(
                FEEDBACK_URL,
                json=_feedback_body(title=f"反馈 #{i}"),
                headers=_auth_header(token),
            )
            assert resp.json()["code"] == 0
        resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(title="超额反馈"),
            headers=_auth_header(token),
        )
        assert resp.status_code == 400


# ════════════════════════════════════════════════════════════════
# 用户端 — 查看反馈
# ════════════════════════════════════════════════════════════════

class TestListUserFeedbacks:
    """GET /api/feedback"""

    @pytest.mark.asyncio
    async def test_list_empty(self, client: AsyncClient):
        """新用户反馈列表应为空"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.get(FEEDBACK_URL, headers=_auth_header(token))
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["items"] == []
        assert data["data"]["total"] == 0

    @pytest.mark.asyncio
    async def test_list_own(self, client: AsyncClient):
        """用户只能看到自己的反馈"""
        token_a = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        token_b = await _register_and_login(client, TEST_EMAIL_B, TEST_PASSWORD)
        await client.post(
            FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token_a),
        )
        await client.post(
            FEEDBACK_URL, json=_feedback_body(title="B的第一条"), headers=_auth_header(token_b),
        )
        await client.post(
            FEEDBACK_URL, json=_feedback_body(title="B的第二条"), headers=_auth_header(token_b),
        )
        resp_a = await client.get(FEEDBACK_URL, headers=_auth_header(token_a))
        assert resp_a.json()["data"]["total"] == 1
        resp_b = await client.get(FEEDBACK_URL, headers=_auth_header(token_b))
        assert resp_b.json()["data"]["total"] == 2

    @pytest.mark.asyncio
    async def test_list_filter_by_type(self, client: AsyncClient):
        """按类型筛选反馈"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        await client.post(
            FEEDBACK_URL, json=_feedback_body(type="bug", title="Bug反馈"),
            headers=_auth_header(token),
        )
        await client.post(
            FEEDBACK_URL, json=_feedback_body(type="feature", title="功能建议"),
            headers=_auth_header(token),
        )
        resp = await client.get(
            FEEDBACK_URL, headers=_auth_header(token), params={"type": "bug"},
        )
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["total"] == 1
        assert data["data"]["items"][0]["type"] == "bug"


class TestGetFeedback:
    """GET /api/feedback/{id}"""

    @pytest.mark.asyncio
    async def test_get_own(self, client: AsyncClient):
        """查看自己的反馈详情"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token),
        )
        fb_id = create_resp.json()["data"]["id"]
        resp = await client.get(f"{FEEDBACK_URL}/{fb_id}", headers=_auth_header(token))
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["id"] == fb_id

    @pytest.mark.asyncio
    async def test_get_others_returns_404(self, client: AsyncClient):
        """查看别人的反馈应返回 404"""
        token_a = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        token_b = await _register_and_login(client, TEST_EMAIL_B, TEST_PASSWORD)
        create_resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token_a),
        )
        fb_id = create_resp.json()["data"]["id"]
        resp = await client.get(f"{FEEDBACK_URL}/{fb_id}", headers=_auth_header(token_b))
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_get_not_found(self, client: AsyncClient):
        """不存在的反馈应返回 404"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.get(f"{FEEDBACK_URL}/99999", headers=_auth_header(token))
        assert resp.status_code == 404


# ════════════════════════════════════════════════════════════════
# 用户端 — 删除反馈
# ════════════════════════════════════════════════════════════════

class TestDeleteFeedback:
    """DELETE /api/feedback/{id}"""

    @pytest.mark.asyncio
    async def test_delete_own_ok(self, client: AsyncClient):
        """删除自己的反馈成功"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token),
        )
        fb_id = create_resp.json()["data"]["id"]
        resp = await client.delete(f"{FEEDBACK_URL}/{fb_id}", headers=_auth_header(token))
        assert resp.json()["code"] == 0

    @pytest.mark.asyncio
    async def test_delete_others_returns_400(self, client: AsyncClient):
        """删除别人的反馈应返回 400"""
        token_a = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        token_b = await _register_and_login(client, TEST_EMAIL_B, TEST_PASSWORD)
        create_resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token_a),
        )
        fb_id = create_resp.json()["data"]["id"]
        resp = await client.delete(f"{FEEDBACK_URL}/{fb_id}", headers=_auth_header(token_b))
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_delete_not_found(self, client: AsyncClient):
        """删除不存在的反馈应返回 400"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.delete(f"{FEEDBACK_URL}/99999", headers=_auth_header(token))
        assert resp.status_code == 400


# ════════════════════════════════════════════════════════════════
# 管理端 — 查看
# ════════════════════════════════════════════════════════════════

class TestAdminListFeedbacks:
    """GET /api/admin/feedback"""

    @pytest.mark.asyncio
    async def test_admin_list_all(self, client: AsyncClient):
        """管理员可以看到所有用户的反馈"""
        token_a = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        token_b = await _register_and_login(client, TEST_EMAIL_B, TEST_PASSWORD)
        await client.post(FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token_a))
        await client.post(
            FEEDBACK_URL, json=_feedback_body(title="第二条"), headers=_auth_header(token_b),
        )
        admin_token = await _ensure_admin()
        resp = await client.get(ADMIN_FEEDBACK_URL, headers=_auth_header(admin_token))
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["total"] == 2

    @pytest.mark.asyncio
    async def test_admin_list_no_auth(self, client: AsyncClient):
        """普通用户不能访问管理员接口，应返回 401"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        resp = await client.get(ADMIN_FEEDBACK_URL, headers=_auth_header(token))
        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_admin_list_filter_keyword(self, client: AsyncClient):
        """管理员按关键词搜索反馈"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        await client.post(
            FEEDBACK_URL, json=_feedback_body(title="登录页面崩溃"),
            headers=_auth_header(token),
        )
        await client.post(
            FEEDBACK_URL, json=_feedback_body(title="首页加载慢"),
            headers=_auth_header(token),
        )
        admin_token = await _ensure_admin()
        resp = await client.get(
            ADMIN_FEEDBACK_URL, headers=_auth_header(admin_token),
            params={"keyword": "崩溃"},
        )
        data = resp.json()
        assert data["data"]["total"] == 1


class TestAdminGetFeedback:
    """GET /api/admin/feedback/{id}"""

    @pytest.mark.asyncio
    async def test_admin_get_any(self, client: AsyncClient):
        """管理员可以查看任意用户的反馈"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token),
        )
        fb_id = create_resp.json()["data"]["id"]
        admin_token = await _ensure_admin()
        resp = await client.get(f"{ADMIN_FEEDBACK_URL}/{fb_id}", headers=_auth_header(admin_token))
        assert resp.json()["code"] == 0


# ════════════════════════════════════════════════════════════════
# 管理端 — 处理
# ════════════════════════════════════════════════════════════════

class TestAdminUpdateStatus:
    """PUT /api/admin/feedback/{id}/status"""

    @pytest.mark.asyncio
    async def test_update_status_ok(self, client: AsyncClient):
        """管理员更新反馈状态"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token),
        )
        fb_id = create_resp.json()["data"]["id"]
        admin_token = await _ensure_admin()
        resp = await client.put(
            f"{ADMIN_FEEDBACK_URL}/{fb_id}/status",
            json={"status": "resolved"}, headers=_auth_header(admin_token),
        )
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["status"] == "resolved"

    @pytest.mark.asyncio
    async def test_update_status_invalid(self, client: AsyncClient):
        """无效状态值应返回 422"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token),
        )
        fb_id = create_resp.json()["data"]["id"]
        admin_token = await _ensure_admin()
        resp = await client.put(
            f"{ADMIN_FEEDBACK_URL}/{fb_id}/status",
            json={"status": "not_a_status"}, headers=_auth_header(admin_token),
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_update_status_not_found(self, client: AsyncClient):
        """不存在的反馈应返回 400"""
        admin_token = await _ensure_admin()
        resp = await client.put(
            f"{ADMIN_FEEDBACK_URL}/99999/status",
            json={"status": "resolved"}, headers=_auth_header(admin_token),
        )
        assert resp.status_code == 400


class TestAdminReplyFeedback:
    """PUT /api/admin/feedback/{id}/reply"""

    @pytest.mark.asyncio
    async def test_reply_ok(self, client: AsyncClient):
        """管理员回复反馈"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token),
        )
        fb_id = create_resp.json()["data"]["id"]
        admin_token = await _ensure_admin()
        resp = await client.put(
            f"{ADMIN_FEEDBACK_URL}/{fb_id}/reply",
            json={"reply": "感谢反馈，我们已记录此问题"}, headers=_auth_header(admin_token),
        )
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["admin_reply"] == "感谢反馈，我们已记录此问题"
        assert data["data"]["status"] == "reviewing"

    @pytest.mark.asyncio
    async def test_reply_short(self, client: AsyncClient):
        """回复内容不足 1 字应返回 422"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        create_resp = await client.post(
            FEEDBACK_URL, json=_feedback_body(), headers=_auth_header(token),
        )
        fb_id = create_resp.json()["data"]["id"]
        admin_token = await _ensure_admin()
        resp = await client.put(
            f"{ADMIN_FEEDBACK_URL}/{fb_id}/reply",
            json={"reply": ""}, headers=_auth_header(admin_token),
        )
        assert resp.status_code == 422


class TestAdminFeedbackStats:
    """GET /api/admin/feedback/stats/summary"""

    @pytest.mark.asyncio
    async def test_stats_ok(self, client: AsyncClient):
        """获取反馈统计数据"""
        token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
        await client.post(
            FEEDBACK_URL, json=_feedback_body(type="bug"), headers=_auth_header(token),
        )
        await client.post(
            FEEDBACK_URL, json=_feedback_body(type="feature"), headers=_auth_header(token),
        )
        admin_token = await _ensure_admin()
        resp = await client.get(
            f"{ADMIN_FEEDBACK_URL}/stats/summary", headers=_auth_header(admin_token),
        )
        data = resp.json()
        assert data["code"] == 0
        assert data["data"]["total"] == 2
        assert data["data"]["pending"] == 2
        assert data["data"]["by_type"]["bug"] == 1
        assert data["data"]["by_type"]["feature"] == 1
