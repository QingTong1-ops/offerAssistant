"""岗位门槛库模块单元测试"""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.admin import Admin
from app.security import create_access_token, hash_password
from tests.conftest import TestAsyncSessionLocal

LIST_URL = "/api/job-requirements"
ADMIN_URL = "/api/admin/job-requirements"


def _jr_payload(**overrides) -> dict:
    return {
        "direction": "后端",
        "company_tier": "大厂",
        "company_name": "字节跳动",
        "position_name": "后端开发工程师",
        "education_requirement": "硕士及以上",
        "skill_requirements": '["Go", "微服务", "Redis"]',
        "experience_requirement": "3年以上后端开发经验",
        "bonus_items": '["开源贡献", "高并发经验"]',
        "semester": "2026春招",
        **overrides,
    }


async def _ensure_admin() -> str:
    """在测试库中创建管理员并返回 admin token"""
    async with TestAsyncSessionLocal() as db:
        result = await db.execute(select(Admin).where(Admin.username == "test_admin"))
        admin = result.scalar_one_or_none()
        if not admin:
            admin = Admin(
                username="test_admin",
                password_hash=hash_password("admin123"),
                role="admin",
            )
            db.add(admin)
            await db.commit()
            await db.refresh(admin)
        return create_access_token({"sub": str(admin.id)})


async def _create_jr(client: AsyncClient, **overrides) -> dict:
    admin_token = await _ensure_admin()
    resp = await client.post(
        ADMIN_URL, json=_jr_payload(**overrides),
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    data = resp.json()
    assert data["code"] == 0, data
    return data["data"]


# ------------------------------------------------------------------
# GET /api/job-requirements 列表
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_list_empty(client: AsyncClient):
    resp = await client.get(LIST_URL)
    data = resp.json()
    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_list_with_data(client: AsyncClient):
    await _create_jr(client, position_name="岗位A")
    await _create_jr(client, position_name="岗位B", direction="前端")

    resp = await client.get(LIST_URL)
    items = resp.json()["data"]
    assert len(items) >= 2


@pytest.mark.asyncio
async def test_list_filter_direction(client: AsyncClient):
    await _create_jr(client, direction="算法", position_name="算法岗")
    await _create_jr(client, direction="测试", position_name="测试岗")

    resp = await client.get(f"{LIST_URL}?direction=算法")
    items = resp.json()["data"]
    assert all(r["direction"] == "算法" for r in items)
    assert len(items) >= 1


@pytest.mark.asyncio
async def test_list_filter_tier(client: AsyncClient):
    await _create_jr(client, company_tier="大厂", position_name="大厂岗")
    await _create_jr(client, company_tier="中厂", position_name="中厂岗")

    resp = await client.get(f"{LIST_URL}?tier=大厂")
    items = resp.json()["data"]
    assert all(r["company_tier"] == "大厂" for r in items)


@pytest.mark.asyncio
async def test_list_combined_filter(client: AsyncClient):
    await _create_jr(client, direction="后端", company_tier="大厂",
                      position_name="大厂后端")
    await _create_jr(client, direction="后端", company_tier="中厂",
                      position_name="中厂后端")

    resp = await client.get(f"{LIST_URL}?direction=后端&tier=大厂")
    items = resp.json()["data"]
    for r in items:
        assert r["direction"] == "后端"
        assert r["company_tier"] == "大厂"


# ------------------------------------------------------------------
# GET /api/job-requirements/{id} 详情
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_get_requirement_found(client: AsyncClient):
    created = await _create_jr(client, position_name="详情测试岗")

    resp = await client.get(f"{LIST_URL}/{created['id']}")
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["position_name"] == "详情测试岗"


@pytest.mark.asyncio
async def test_get_requirement_not_found(client: AsyncClient):
    resp = await client.get(f"{LIST_URL}/99999")
    assert resp.json()["code"] == 40401


# ------------------------------------------------------------------
# POST /api/admin/job-requirements 创建
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_create_success(client: AsyncClient):
    admin_token = await _ensure_admin()
    resp = await client.post(
        ADMIN_URL, json=_jr_payload(),
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    data = resp.json()
    assert data["code"] == 0
    d = data["data"]
    assert d["direction"] == "后端"
    assert d["company_tier"] == "大厂"
    assert d["position_name"] == "后端开发工程师"
    assert d["id"] > 0

    # 公开接口可见
    resp2 = await client.get(LIST_URL)
    ids = [r["id"] for r in resp2.json()["data"]]
    assert d["id"] in ids


@pytest.mark.asyncio
async def test_create_no_auth(client: AsyncClient):
    resp = await client.post(ADMIN_URL, json=_jr_payload())
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_create_user_token(client: AsyncClient):
    """普通用户 token 不能创建门槛"""
    from app.services.auth_service import _fallback_store

    await client.post("/api/auth/send-code", json={
        "account": "13800000099", "code_type": "register",
    })
    code = _fallback_store["13800000099"][0]
    resp = await client.post("/api/auth/register", json={
        "register_type": "phone", "account": "13800000099",
        "password": "pass1234", "code": code,
    })
    user_token = resp.json()["data"]["access_token"]

    resp = await client.post(
        ADMIN_URL, json=_jr_payload(),
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert resp.status_code == 401


# ------------------------------------------------------------------
# PUT /api/admin/job-requirements/{id} 更新
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_update_success(client: AsyncClient):
    created = await _create_jr(client)
    admin_token = await _ensure_admin()

    resp = await client.put(
        f"{ADMIN_URL}/{created['id']}",
        json={"position_name": "高级后端工程师", "company_tier": "中厂"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["position_name"] == "高级后端工程师"
    assert data["data"]["company_tier"] == "中厂"
    assert data["data"]["direction"] == "后端"


@pytest.mark.asyncio
async def test_update_not_found(client: AsyncClient):
    admin_token = await _ensure_admin()
    resp = await client.put(
        f"{ADMIN_URL}/99999",
        json={"position_name": "不存在"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.json()["code"] == 40401


@pytest.mark.asyncio
async def test_update_no_auth(client: AsyncClient):
    resp = await client.put(f"{ADMIN_URL}/1", json={"position_name": "test"})
    assert resp.status_code == 403


# ------------------------------------------------------------------
# DELETE /api/admin/job-requirements/{id} 删除
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_delete_success(client: AsyncClient):
    created = await _create_jr(client, position_name="待删除岗位")
    admin_token = await _ensure_admin()

    resp = await client.delete(
        f"{ADMIN_URL}/{created['id']}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.json()["code"] == 0
    assert resp.json()["message"] == "门槛数据已删除"

    # 删除后公开接口不可见
    resp2 = await client.get(f"{LIST_URL}/{created['id']}")
    assert resp2.json()["code"] == 40401

    # 列表也不包含已删除数据
    resp3 = await client.get(LIST_URL)
    ids = [r["id"] for r in resp3.json()["data"]]
    assert created["id"] not in ids


@pytest.mark.asyncio
async def test_delete_not_found(client: AsyncClient):
    admin_token = await _ensure_admin()
    resp = await client.delete(
        f"{ADMIN_URL}/99999",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.json()["code"] == 40401


@pytest.mark.asyncio
async def test_delete_no_auth(client: AsyncClient):
    resp = await client.delete(f"{ADMIN_URL}/1")
    assert resp.status_code == 403
