"""AI 简历优化模块单元测试"""

import pytest
from httpx import AsyncClient

from app.services.auth_service import _fallback_store

# ── URL ────────────────────────────────────────────────────────
DRAFTS_URL = "/api/resume/drafts"

TEST_PHONE = "13800000201"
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


async def _create_draft(client: AsyncClient, token: str,
                         title: str = "我的简历", version: str = "V1.0") -> dict:
    resp = await client.post(DRAFTS_URL, json={
        "title": title, "version": version,
    }, headers=_auth_header(token))
    assert resp.json()["code"] == 0
    return resp.json()["data"]


# ═══════════════════════════════════════════════════════════════
# POST /resume/drafts — 创建草稿
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_create_draft_success(client: AsyncClient):
    """创建简历草稿成功"""
    token = await _register_and_login(client, TEST_PHONE, TEST_PASSWORD)
    resp = await client.post(DRAFTS_URL, json={
        "title": "我的第一份简历", "version": "V1.0",
    }, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert data["message"] == "草稿已创建"
    d = data["data"]
    assert d["id"] > 0
    assert d["status"] == "draft"


@pytest.mark.asyncio
async def test_create_draft_no_auth(client: AsyncClient):
    """未登录创建草稿应返回 403"""
    resp = await client.post(DRAFTS_URL, json={"title": "测试"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_create_draft_multiple(client: AsyncClient):
    """同一用户可创建多个草稿"""
    token = await _register_and_login(client, "13800000202", TEST_PASSWORD)
    d1 = await _create_draft(client, token, title="草稿A")
    d2 = await _create_draft(client, token, title="草稿B", version="V2.0")
    assert d1["id"] != d2["id"]


# ═══════════════════════════════════════════════════════════════
# GET /resume/drafts — 草稿列表
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_list_drafts_empty(client: AsyncClient):
    """新用户草稿列表为空"""
    token = await _register_and_login(client, "13800000203", TEST_PASSWORD)
    resp = await client.get(DRAFTS_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_list_drafts_with_data(client: AsyncClient):
    """有草稿时列表返回对应数量"""
    token = await _register_and_login(client, "13800000204", TEST_PASSWORD)
    await _create_draft(client, token, title="A")
    await _create_draft(client, token, title="B", version="V2.0")

    resp = await client.get(DRAFTS_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert len(data["data"]) == 2
    versions = [d["version"] for d in data["data"]]
    # 两个草稿版本不同
    assert len(set(versions)) == 2


@pytest.mark.asyncio
async def test_list_drafts_no_auth(client: AsyncClient):
    """未登录查草稿列表应返回 403"""
    resp = await client.get(DRAFTS_URL)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_drafts_isolated(client: AsyncClient):
    """用户A的草稿对用户B不可见"""
    token_a = await _register_and_login(client, "13800000205", TEST_PASSWORD)
    await _create_draft(client, token_a, title="A的草稿")

    token_b = await _register_and_login(client, "13800000206", TEST_PASSWORD)
    resp = await client.get(DRAFTS_URL, headers=_auth_header(token_b))
    assert resp.json()["data"] == []


# ═══════════════════════════════════════════════════════════════
# GET /resume/drafts/{draft_id} — 草稿详情
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_get_draft_success(client: AsyncClient):
    """获取已创建的草稿详情"""
    token = await _register_and_login(client, "13800000207", TEST_PASSWORD)
    created = await _create_draft(client, token, title="详情测试")

    resp = await client.get(f"{DRAFTS_URL}/{created['id']}", headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    # ResumeDraftResponse 使用 version 字段
    assert data["data"]["id"] == created["id"]
    assert data["data"]["status"] == "draft"


@pytest.mark.asyncio
async def test_get_draft_not_found(client: AsyncClient):
    """查不存在的草稿应返回 40401"""
    token = await _register_and_login(client, "13800000208", TEST_PASSWORD)
    resp = await client.get(f"{DRAFTS_URL}/99999", headers=_auth_header(token))
    assert resp.json()["code"] == 40401


@pytest.mark.asyncio
async def test_get_draft_other_user(client: AsyncClient):
    """查其他用户的草稿应返回 40401"""
    token_a = await _register_and_login(client, "13800000209", TEST_PASSWORD)
    draft = await _create_draft(client, token_a)

    token_b = await _register_and_login(client, "13800000210", TEST_PASSWORD)
    resp = await client.get(f"{DRAFTS_URL}/{draft['id']}", headers=_auth_header(token_b))
    assert resp.json()["code"] == 40401


@pytest.mark.asyncio
async def test_get_draft_no_auth(client: AsyncClient):
    """未登录查草稿详情应返回 403"""
    resp = await client.get(f"{DRAFTS_URL}/1")
    assert resp.status_code == 403


# ═══════════════════════════════════════════════════════════════
# PUT /resume/drafts/{draft_id}/sections/{section_id}
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_create_section_with_id_zero(client: AsyncClient):
    """section_id=0 表示新建段落"""
    token = await _register_and_login(client, "13800000211", TEST_PASSWORD)
    draft = await _create_draft(client, token)

    resp = await client.put(
        f"{DRAFTS_URL}/{draft['id']}/sections/0",
        json={
            "section_type": "project",
            "star_s": "背景描述",
            "star_t": "任务描述",
            "star_a": "行动描述",
            "star_r": "结果描述",
        },
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["message"] == "段落已更新"


@pytest.mark.asyncio
async def test_create_section_no_auth(client: AsyncClient):
    """未登录创建段落应返回 403"""
    resp = await client.put(
        f"{DRAFTS_URL}/1/sections/0",
        json={"section_type": "project"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_update_section_not_found(client: AsyncClient):
    """更新不存在的段落应返回 40401"""
    token = await _register_and_login(client, "13800000212", TEST_PASSWORD)
    draft = await _create_draft(client, token)

    resp = await client.put(
        f"{DRAFTS_URL}/{draft['id']}/sections/99999",
        json={"section_type": "project"},
        headers=_auth_header(token),
    )
    assert resp.json()["code"] == 40401


# ═══════════════════════════════════════════════════════════════
# POST /resume/drafts/{draft_id}/sections/{section_id}/optimize
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_optimize_section_no_auth(client: AsyncClient):
    """未登录润色段落应返回 403"""
    resp = await client.post(
        f"{DRAFTS_URL}/1/sections/1/optimize",
        json={"original_text": "需要润色的简历内容"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_optimize_section_not_found(client: AsyncClient):
    """润色不存在的段落应返回错误"""
    token = await _register_and_login(client, "13800000213", TEST_PASSWORD)
    draft = await _create_draft(client, token)

    resp = await client.post(
        f"{DRAFTS_URL}/{draft['id']}/sections/99999/optimize",
        json={"original_text": "内容"},
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] != 0


# ═══════════════════════════════════════════════════════════════
# POST /resume/drafts/{draft_id}/sections/{section_id}/risk-check
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_risk_check_no_auth(client: AsyncClient):
    """未登录风险检测应返回 403"""
    resp = await client.post(f"{DRAFTS_URL}/1/sections/1/risk-check")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_risk_check_not_found(client: AsyncClient):
    """对不存在的段落做风险检测应返回错误"""
    token = await _register_and_login(client, "13800000214", TEST_PASSWORD)
    draft = await _create_draft(client, token)

    resp = await client.post(
        f"{DRAFTS_URL}/{draft['id']}/sections/99999/risk-check",
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] != 0


# ═══════════════════════════════════════════════════════════════
# POST /resume/drafts/{draft_id}/export
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_export_draft_not_found(client: AsyncClient):
    """导出不存在的草稿应返回 40401"""
    token = await _register_and_login(client, "13800000215", TEST_PASSWORD)
    resp = await client.post(f"{DRAFTS_URL}/99999/export", headers=_auth_header(token))
    assert resp.json()["code"] == 40401


@pytest.mark.asyncio
async def test_export_draft_no_auth(client: AsyncClient):
    """未登录导出草稿应返回 403"""
    resp = await client.post(f"{DRAFTS_URL}/1/export")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_export_draft_empty(client: AsyncClient):
    """导出只有标题无段落的草稿"""
    token = await _register_and_login(client, "13800000216", TEST_PASSWORD)
    draft = await _create_draft(client, token)

    resp = await client.post(
        f"{DRAFTS_URL}/{draft['id']}/export",
        headers=_auth_header(token),
    )
    data = resp.json()
    # 空草稿导出成功（返回文本拼接），或业务拒绝
    assert data["code"] == 0
