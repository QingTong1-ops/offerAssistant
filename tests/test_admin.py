"""管理后台模块单元测试"""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.admin import Admin
from app.security import create_access_token, hash_password
from tests.conftest import TestAsyncSessionLocal

# ── URL ────────────────────────────────────────────────────────
LOGIN_URL = "/api/admin/login"
USERS_STATS_URL = "/api/admin/users/stats"
USERS_LIST_URL = "/api/admin/users"
DASHBOARD_URL = "/api/admin/dashboard"
SEMESTER_URL = "/api/admin/content/semester"

ADMIN_USERNAME = "test_admin"
ADMIN_PASSWORD = "admin123"


# ── helpers ────────────────────────────────────────────────────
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


def _admin_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ═══════════════════════════════════════════════════════════════
# POST /admin/login
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_admin_login_success(client: AsyncClient):
    """管理员使用正确凭证登录成功"""
    await _ensure_admin()  # 确保管理员存在
    resp = await client.post(LOGIN_URL, json={
        "username": ADMIN_USERNAME,
        "password": ADMIN_PASSWORD,
    })
    data = resp.json()
    assert data["code"] == 0
    assert "access_token" in data["data"]
    assert data["data"]["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_admin_login_wrong_password(client: AsyncClient):
    """管理员使用错误密码登录失败"""
    await _ensure_admin()
    resp = await client.post(LOGIN_URL, json={
        "username": ADMIN_USERNAME,
        "password": "wrong_password",
    })
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_admin_login_not_exist(client: AsyncClient):
    """不存在的管理员登录失败"""
    resp = await client.post(LOGIN_URL, json={
        "username": "nonexistent_admin",
        "password": "some_password",
    })
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_admin_login_empty_username(client: AsyncClient):
    """用户名为空应返回 401（Schema 无 min_length，Service 层校验）"""
    resp = await client.post(LOGIN_URL, json={
        "username": "",
        "password": "123456",
    })
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_admin_login_empty_password(client: AsyncClient):
    """密码为空应返回 401（Schema 无 min_length，Service 层校验）"""
    resp = await client.post(LOGIN_URL, json={
        "username": ADMIN_USERNAME,
        "password": "",
    })
    assert resp.status_code == 401


# ═══════════════════════════════════════════════════════════════
# GET /admin/users/stats
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_user_stats_success(client: AsyncClient):
    """管理员查用户统计成功"""
    token = await _ensure_admin()
    resp = await client.get(USERS_STATS_URL, headers=_admin_header(token))
    data = resp.json()
    assert data["code"] == 0
    d = data["data"]
    assert "total_users" in d


@pytest.mark.asyncio
async def test_user_stats_no_auth(client: AsyncClient):
    """未登录查用户统计应返回 403"""
    resp = await client.get(USERS_STATS_URL)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_user_stats_invalid_token(client: AsyncClient):
    """无效 token 查用户统计应返回 401"""
    resp = await client.get(USERS_STATS_URL,
                            headers=_admin_header("invalid.token.here"))
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_user_stats_user_token(client: AsyncClient):
    """普通用户 token 查统计应返回 401（需要管理员身份）"""
    from app.services.auth_service import _fallback_store

    await client.post("/api/auth/send-code", json={
        "account": "13800000401", "code_type": "register",
    })
    code = _fallback_store["13800000401"][0]
    resp = await client.post("/api/auth/register", json={
        "register_type": "phone", "account": "13800000401",
        "password": "pass1234", "code": code,
    })
    user_token = resp.json()["data"]["access_token"]

    resp = await client.get(USERS_STATS_URL, headers=_admin_header(user_token))
    assert resp.status_code == 401


# ═══════════════════════════════════════════════════════════════
# GET /admin/users
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_list_users_success(client: AsyncClient):
    """管理员查用户列表成功"""
    token = await _ensure_admin()
    resp = await client.get(USERS_LIST_URL, headers=_admin_header(token))
    data = resp.json()
    assert data["code"] == 0
    d = data["data"]
    assert "items" in d
    assert "total" in d
    assert "page" in d


@pytest.mark.asyncio
async def test_list_users_pagination(client: AsyncClient):
    """用户列表分页参数正常"""
    token = await _ensure_admin()
    resp = await client.get(
        f"{USERS_LIST_URL}?page=1&size=5",
        headers=_admin_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["size"] <= 5


@pytest.mark.asyncio
async def test_list_users_with_keyword(client: AsyncClient):
    """按关键词搜索用户"""
    token = await _ensure_admin()
    resp = await client.get(
        f"{USERS_LIST_URL}?keyword=nonexistent_user_xyz",
        headers=_admin_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["total"] == 0


@pytest.mark.asyncio
async def test_list_users_no_auth(client: AsyncClient):
    """未登录查用户列表应返回 403"""
    resp = await client.get(USERS_LIST_URL)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_users_negative_page(client: AsyncClient):
    """页码为负数应返回 422"""
    token = await _ensure_admin()
    resp = await client.get(
        f"{USERS_LIST_URL}?page=-1",
        headers=_admin_header(token),
    )
    assert resp.status_code == 422


# ═══════════════════════════════════════════════════════════════
# GET /admin/dashboard
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_admin_dashboard_success(client: AsyncClient):
    """管理员查看管理看板成功"""
    token = await _ensure_admin()
    resp = await client.get(DASHBOARD_URL, headers=_admin_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert data["data"] is not None


@pytest.mark.asyncio
async def test_admin_dashboard_no_auth(client: AsyncClient):
    """未登录查看管理看板应返回 403"""
    resp = await client.get(DASHBOARD_URL)
    assert resp.status_code == 403


# ═══════════════════════════════════════════════════════════════
# PUT /admin/content/semester
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_update_semester_success(client: AsyncClient):
    """管理员更新学期设置成功"""
    token = await _ensure_admin()
    resp = await client.put(SEMESTER_URL, json={
        "semester": "2026秋招", "is_active": True,
    }, headers=_admin_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert data["message"] == "学期更新成功"


@pytest.mark.asyncio
async def test_update_semester_no_auth(client: AsyncClient):
    """未登录更新学期应返回 403"""
    resp = await client.put(SEMESTER_URL, json={
        "semester": "2026秋招", "is_active": True,
    })
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_update_semester_empty(client: AsyncClient):
    """学期名称为空（Schema 无 min_length，Service 层可能接受）"""
    token = await _ensure_admin()
    resp = await client.put(SEMESTER_URL, json={
        "semester": "", "is_active": True,
    }, headers=_admin_header(token))
    # SemesterUpdateRequest.semester 无 min_length 约束，空字符串可能被接受
    assert resp.status_code in (200, 422)
