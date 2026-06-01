"""用户模块单元测试"""

import io
import os
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image

PROFILE_URL = "/api/user/profile"
MASKED_URL = "/api/user/profile/masked"
AVATAR_URL = "/api/user/avatar"
REGISTER_URL = "/api/auth/register"
SEND_CODE_URL = "/api/auth/send-code"
LOGIN_URL = "/api/auth/login"

TEST_PHONE = "13800000001"
TEST_EMAIL = "usertest@example.com"
TEST_PASSWORD = "pass1234"


# ---- helpers ----
from app.services.auth_service import _fallback_store


def _get_code(account: str) -> str:
    entry = _fallback_store.get(account)
    assert entry, f"未找到 {account} 的验证码"
    return entry[0]


async def _register_and_login(client: AsyncClient, phone: str, password: str) -> str:
    """注册新用户并返回 token"""
    await client.post(SEND_CODE_URL, json={"account": phone, "code_type": "register"})
    code = _get_code(phone)
    await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": phone,
        "password": password, "code": code,
    })
    resp = await client.post(LOGIN_URL, json={"account": phone, "password": password})
    return resp.json()["data"]["access_token"]


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _make_image(size_kb: int = 10, fmt: str = "JPEG") -> bytes:
    """生成指定大小的测试图片"""
    w, h = 100, 100
    buf = io.BytesIO()
    img = Image.new("RGB", (w, h), color=(66, 133, 244))
    img.save(buf, format=fmt)
    if fmt == "JPEG":
        img.save(buf, format="JPEG")
    while buf.tell() < size_kb * 1024:
        img.save(buf, format=fmt)
    return buf.getvalue()


# ------------------------------------------------------------------
# GET /api/user/profile
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_get_profile_empty(client: AsyncClient):
    """新用户获取资料，所有字段应为空"""
    token = await _register_and_login(client, TEST_PHONE, TEST_PASSWORD)
    resp = await client.get(PROFILE_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    d = data["data"]
    assert d["phone"] == TEST_PHONE
    assert d["name"] is None
    assert d["school"] is None
    assert d["internship_count"] == 0
    assert d["avatar_url"] is None


@pytest.mark.asyncio
async def test_get_profile_no_auth(client: AsyncClient):
    """未登录获取资料应返回 403"""
    resp = await client.get(PROFILE_URL)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_get_profile_invalid_token(client: AsyncClient):
    """无效 token 获取资料应返回 401"""
    resp = await client.get(PROFILE_URL, headers=_auth_header("invalid.token.here"))
    assert resp.status_code == 401


# ------------------------------------------------------------------
# PUT /api/user/profile
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_update_profile_full(client: AsyncClient):
    """更新全部个人资料字段"""
    token = await _register_and_login(client, "13800000002", TEST_PASSWORD)
    resp = await client.put(PROFILE_URL, json={
        "name": "张三",
        "school": "清华大学",
        "school_tier": "985",
        "degree": "硕士",
        "major": "计算机科学",
        "graduation_year": "2026",
        "target_position": "后端开发",
        "target_city": "北京",
        "target_company_tier": "大厂",
        "internship_count": 2,
    }, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert data["message"] == "资料已更新"
    d = data["data"]
    assert d["name"] == "张三"
    assert d["school"] == "清华大学"
    assert d["school_tier"] == "985"
    assert d["degree"] == "硕士"
    assert d["major"] == "计算机科学"
    assert d["graduation_year"] == "2026"
    assert d["target_position"] == "后端开发"
    assert d["target_city"] == "北京"
    assert d["target_company_tier"] == "大厂"
    assert d["internship_count"] == 2

    # 确认持久化
    resp = await client.get(PROFILE_URL, headers=_auth_header(token))
    d = resp.json()["data"]
    assert d["name"] == "张三"


@pytest.mark.asyncio
async def test_update_profile_partial(client: AsyncClient):
    """只更新姓名，其他字段不变"""
    token = await _register_and_login(client, "13800000003", TEST_PASSWORD)

    # 先设全部
    await client.put(PROFILE_URL, json={
        "name": "李四", "school": "北京大学",
        "degree": "本科", "major": "软件工程",
    }, headers=_auth_header(token))

    # 只改名字
    resp = await client.put(PROFILE_URL, json={"name": "李四改名"}, headers=_auth_header(token))
    d = resp.json()["data"]
    assert d["name"] == "李四改名"
    assert d["school"] == "北京大学"  # 没改
    assert d["degree"] == "本科"       # 没改
    assert d["major"] == "软件工程"     # 没改


@pytest.mark.asyncio
async def test_update_profile_no_auth(client: AsyncClient):
    """未登录更新资料应返回 403"""
    resp = await client.put(PROFILE_URL, json={"name": "test"})
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_update_profile_ignore_invalid_field(client: AsyncClient):
    """未知字段应被忽略"""
    token = await _register_and_login(client, "13800000005", TEST_PASSWORD)
    resp = await client.put(PROFILE_URL, json={
        "name": "王五",
        "not_a_field": "should_be_ignored",
    }, headers=_auth_header(token))
    assert resp.json()["code"] == 0
    assert resp.json()["data"]["name"] == "王五"


# ------------------------------------------------------------------
# GET /api/user/profile/masked
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_get_masked_profile(client: AsyncClient):
    """获取脱敏资料：手机号、邮箱、姓名应被脱敏"""
    token = await _register_and_login(client, "13800000006", TEST_PASSWORD)
    # 更新资料
    await client.put(PROFILE_URL, json={
        "name": "赵六", "school": "浙江大学",
    }, headers=_auth_header(token))

    resp = await client.get(MASKED_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    d = data["data"]
    # 姓名脱敏
    assert d["name"] != "赵六" and "*" in d["name"]
    # 手机号脱敏
    assert d["phone"] != "13800000006" and "*" in d["phone"]
    # 非敏感字段不变
    assert d["school"] == "浙江大学"


@pytest.mark.asyncio
async def test_get_masked_profile_no_email(client: AsyncClient):
    """仅手机号注册的用户，email 脱敏返回 None"""
    token = await _register_and_login(client, "13800000007", TEST_PASSWORD)
    resp = await client.get(MASKED_URL, headers=_auth_header(token))
    d = resp.json()["data"]
    assert d["email"] is None


@pytest.mark.asyncio
async def test_get_masked_profile_no_auth(client: AsyncClient):
    """未登录获取脱敏资料应返回 403"""
    resp = await client.get(MASKED_URL)
    assert resp.status_code == 403


# ------------------------------------------------------------------
# POST /api/user/avatar
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_upload_avatar_jpg(client: AsyncClient):
    """上传 JPG 头像成功"""
    token = await _register_and_login(client, "13800000008", TEST_PASSWORD)
    img_bytes = _make_image(fmt="JPEG")

    resp = await client.post(AVATAR_URL,
        files={"file": ("avatar.jpg", img_bytes, "image/jpeg")},
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["avatar_url"].startswith("/static/avatars/")

    # 确认 profile 中 avatar_url 已更新
    resp2 = await client.get(PROFILE_URL, headers=_auth_header(token))
    assert resp2.json()["data"]["avatar_url"] == data["data"]["avatar_url"]


@pytest.mark.asyncio
async def test_upload_avatar_png(client: AsyncClient):
    """上传 PNG 头像成功"""
    token = await _register_and_login(client, "13800000009", TEST_PASSWORD)
    img_bytes = _make_image(fmt="PNG")

    resp = await client.post(AVATAR_URL,
        files={"file": ("avatar.png", img_bytes, "image/png")},
        headers=_auth_header(token),
    )
    assert resp.json()["code"] == 0


@pytest.mark.asyncio
async def test_upload_avatar_invalid_format(client: AsyncClient):
    """上传非图片格式应返回 400"""
    token = await _register_and_login(client, "13800000010", TEST_PASSWORD)

    resp = await client.post(AVATAR_URL,
        files={"file": ("evil.exe", b"I am a virus", "application/x-msdownload")},
        headers=_auth_header(token),
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_upload_avatar_no_auth(client: AsyncClient):
    """未登录上传头像应返回 403"""
    img_bytes = _make_image()
    resp = await client.post(AVATAR_URL,
        files={"file": ("avatar.jpg", img_bytes, "image/jpeg")},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_upload_avatar_too_large(client: AsyncClient):
    """上传超过 2MB 的头像应返回 400"""
    token = await _register_and_login(client, "13800000011", TEST_PASSWORD)
    img_bytes = _make_image(size_kb=3 * 1024)  # 3MB

    resp = await client.post(AVATAR_URL,
        files={"file": ("large.jpg", img_bytes, "image/jpeg")},
        headers=_auth_header(token),
    )
    assert resp.status_code == 400
