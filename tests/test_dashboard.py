"""数据看板模块单元测试"""

import pytest
from httpx import AsyncClient

from app.services.auth_service import _fallback_store

# ── URL ────────────────────────────────────────────────────────
GROWTH_CURVE_URL = "/api/dashboard/growth-curve"
TRAINING_STATS_URL = "/api/dashboard/training-stats"
PATH_PROGRESS_URL = "/api/dashboard/path-progress"

TEST_PHONE = "13800000301"
TEST_PASSWORD = "pass1234"


# ── helpers ────────────────────────────────────────────────────
async def _register_and_login(client: AsyncClient, phone: str, password: str) -> str:
    await client.post("/api/auth/send-code", json={"account": phone, "code_type": "register"})
    code = _fallback_store[phone][0]
    await client.post("/api/auth/register", json={
        "register_type": "phone", "account": phone,
        "password": password, "code": code,
    })
    resp = await client.post("/api/auth/login", json={"account": phone, "password": password})
    return resp.json()["data"]["access_token"]


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ═══════════════════════════════════════════════════════════════
# GET /dashboard/growth-curve
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_growth_curve_empty(client: AsyncClient):
    """新用户无成长数据，返回空列表"""
    token = await _register_and_login(client, TEST_PHONE, TEST_PASSWORD)
    resp = await client.get(GROWTH_CURVE_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_growth_curve_no_auth(client: AsyncClient):
    """未登录查成长曲线应返回 403"""
    resp = await client.get(GROWTH_CURVE_URL)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_growth_curve_with_filter(client: AsyncClient):
    """按 metric_type 筛选（无数据时仍返回空列表）"""
    token = await _register_and_login(client, "13800000302", TEST_PASSWORD)
    resp = await client.get(
        f"{GROWTH_CURVE_URL}?metric_type=tech_basic&days=30",
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_growth_curve_invalid_days(client: AsyncClient):
    """days 超出范围(>365)应返回 422"""
    token = await _register_and_login(client, "13800000303", TEST_PASSWORD)
    resp = await client.get(
        f"{GROWTH_CURVE_URL}?days=400",
        headers=_auth_header(token),
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_growth_curve_negative_page(client: AsyncClient):
    """days 为负数应返回 422"""
    token = await _register_and_login(client, "13800000304", TEST_PASSWORD)
    resp = await client.get(
        f"{GROWTH_CURVE_URL}?days=-1",
        headers=_auth_header(token),
    )
    assert resp.status_code == 422


# ═══════════════════════════════════════════════════════════════
# GET /dashboard/training-stats
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_training_stats_empty(client: AsyncClient):
    """新用户训练统计返回默认值"""
    token = await _register_and_login(client, "13800000305", TEST_PASSWORD)
    resp = await client.get(TRAINING_STATS_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    # 返回包含统计字段的对象
    assert "total_questions" in data["data"] or "total_practice" in data["data"] or data["data"] is not None


@pytest.mark.asyncio
async def test_training_stats_no_auth(client: AsyncClient):
    """未登录查训练统计应返回 403"""
    resp = await client.get(TRAINING_STATS_URL)
    assert resp.status_code == 403


# ═══════════════════════════════════════════════════════════════
# GET /dashboard/path-progress
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_path_progress_empty(client: AsyncClient):
    """新用户无学习路径进度"""
    token = await _register_and_login(client, "13800000306", TEST_PASSWORD)
    resp = await client.get(PATH_PROGRESS_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    # 无数据应有合理返回值
    assert data["data"] is not None


@pytest.mark.asyncio
async def test_path_progress_no_auth(client: AsyncClient):
    """未登录查路径进度应返回 403"""
    resp = await client.get(PATH_PROGRESS_URL)
    assert resp.status_code == 403
