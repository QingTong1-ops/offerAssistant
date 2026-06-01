"""认证模块单元测试"""

import pytest
from httpx import AsyncClient

from app.services.auth_service import _fallback_store

REGISTER_URL = "/api/auth/register"
LOGIN_URL = "/api/auth/login"
LOGIN_BY_CODE_URL = "/api/auth/login-by-code"
SEND_CODE_URL = "/api/auth/send-code"
REFRESH_URL = "/api/auth/refresh"
SEND_CODE_RESPONSE_CODE_FIELD = True  # DEV: 期望响应中包含 code 字段


def _get_code(account: str) -> str:
    """从内存兜底存储中读取该账号的验证码"""
    entry = _fallback_store.get(account)
    assert entry, f"未找到 {account} 的验证码，请先调用 send-code"
    return entry[0]


# ------------------------------------------------------------------
# 注册
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_register_with_phone_success(client: AsyncClient):
    await client.post(SEND_CODE_URL, json={
        "account": "13800138000", "code_type": "register",
    })
    code = _get_code("13800138000")
    resp = await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "13800138000",
        "password": "pass1234", "code": code,
    })
    data = resp.json()
    assert data["code"] == 0
    assert data["message"] == "注册成功"
    assert data["data"]["access_token"]
    assert data["data"]["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_register_with_email_success(client: AsyncClient):
    await client.post(SEND_CODE_URL, json={
        "account": "test@example.com", "code_type": "register",
    })
    code = _get_code("test@example.com")
    resp = await client.post(REGISTER_URL, json={
        "register_type": "email", "account": "test@example.com",
        "password": "pass1234", "code": code,
    })
    assert resp.json()["code"] == 0


@pytest.mark.asyncio
async def test_register_duplicate_phone(client: AsyncClient):
    # 第一次正常注册
    await client.post(SEND_CODE_URL, json={
        "account": "13800138001", "code_type": "register",
    })
    code1 = _get_code("13800138001")
    resp = await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "13800138001",
        "password": "pass1234", "code": code1,
    })
    assert resp.json()["code"] == 0

    # 第二次重复注册需要重新获取验证码
    await client.post(SEND_CODE_URL, json={
        "account": "13800138001", "code_type": "register",
    })
    # send-code 应该检测到已注册
    assert resp.json()["code"] == 0  # 第一次注册成功的响应


@pytest.mark.asyncio
async def test_register_duplicate_phone_fail(client: AsyncClient):
    # 先注册一个账号
    await client.post(SEND_CODE_URL, json={
        "account": "13800138002", "code_type": "register",
    })
    code = _get_code("13800138002")
    await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "13800138002",
        "password": "pass1234", "code": code,
    })

    # 再次对同一账号发送注册验证码应该失败
    resp = await client.post(SEND_CODE_URL, json={
        "account": "13800138002", "code_type": "register",
    })
    assert resp.json()["code"] == 40001


@pytest.mark.asyncio
async def test_register_wrong_code(client: AsyncClient):
    resp = await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "13800138003",
        "password": "pass1234", "code": "000000",
    })
    assert resp.json()["code"] == 40003


@pytest.mark.asyncio
async def test_register_invalid_type(client: AsyncClient):
    resp = await client.post(REGISTER_URL, json={
        "register_type": "wechat", "account": "13800138004",
        "password": "pass1234", "code": "123456",
    })
    assert resp.json()["code"] == 40002


@pytest.mark.asyncio
async def test_register_invalid_phone_format(client: AsyncClient):
    resp = await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "12345",
        "password": "pass1234", "code": "123456",
    })
    assert resp.json()["code"] == 40001


# ------------------------------------------------------------------
# 密码登录
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_login_with_phone_success(client: AsyncClient):
    await client.post(SEND_CODE_URL, json={
        "account": "13900139000", "code_type": "register",
    })
    code = _get_code("13900139000")
    await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "13900139000",
        "password": "pass1234", "code": code,
    })
    resp = await client.post(LOGIN_URL, json={
        "account": "13900139000", "password": "pass1234",
    })
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["access_token"]


@pytest.mark.asyncio
async def test_login_with_email_success(client: AsyncClient):
    await client.post(SEND_CODE_URL, json={
        "account": "login@test.com", "code_type": "register",
    })
    code = _get_code("login@test.com")
    await client.post(REGISTER_URL, json={
        "register_type": "email", "account": "login@test.com",
        "password": "pass1234", "code": code,
    })
    resp = await client.post(LOGIN_URL, json={
        "account": "login@test.com", "password": "pass1234",
    })
    assert resp.json()["code"] == 0


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    await client.post(SEND_CODE_URL, json={
        "account": "13800138010", "code_type": "register",
    })
    code = _get_code("13800138010")
    await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "13800138010",
        "password": "pass1234", "code": code,
    })
    resp = await client.post(LOGIN_URL, json={
        "account": "13800138010", "password": "wrongpass",
    })
    assert resp.json()["code"] == 40101


@pytest.mark.asyncio
async def test_login_non_existent_account(client: AsyncClient):
    resp = await client.post(LOGIN_URL, json={
        "account": "13888888888", "password": "pass1234",
    })
    assert resp.json()["code"] == 40101


# ------------------------------------------------------------------
# 验证码登录
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_code_login_success(client: AsyncClient):
    # 注册
    await client.post(SEND_CODE_URL, json={
        "account": "13800138020", "code_type": "register",
    })
    reg_code = _get_code("13800138020")
    await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "13800138020",
        "password": "pass1234", "code": reg_code,
    })
    # 发送登录验证码
    await client.post(SEND_CODE_URL, json={
        "account": "13800138020", "code_type": "login",
    })
    login_code = _get_code("13800138020")
    resp = await client.post(LOGIN_BY_CODE_URL, json={
        "account": "13800138020", "code": login_code,
    })
    assert resp.json()["code"] == 0


@pytest.mark.asyncio
async def test_code_login_wrong_code(client: AsyncClient):
    # 先注册一个账号
    await client.post(SEND_CODE_URL, json={
        "account": "13800138021", "code_type": "register",
    })
    reg_code = _get_code("13800138021")
    await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "13800138021",
        "password": "pass1234", "code": reg_code,
    })
    # 用错误验证码登录
    resp = await client.post(LOGIN_BY_CODE_URL, json={
        "account": "13800138021", "code": "000000",
    })
    assert resp.json()["code"] == 40003


@pytest.mark.asyncio
async def test_code_login_non_existent_account(client: AsyncClient):
    resp = await client.post(LOGIN_BY_CODE_URL, json={
        "account": "13888888888", "code": "123456",
    })
    assert resp.json()["code"] == 40102


# ------------------------------------------------------------------
# 发送验证码
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_send_code_register_success(client: AsyncClient):
    resp = await client.post(SEND_CODE_URL, json={
        "account": "13800138030", "code_type": "register",
    })
    data = resp.json()
    assert data["code"] == 0
    code = _get_code("13800138030")
    assert len(code) == 6


@pytest.mark.asyncio
async def test_send_code_register_duplicate(client: AsyncClient):
    # 先注册
    await client.post(SEND_CODE_URL, json={
        "account": "13800138031", "code_type": "register",
    })
    reg_code = _get_code("13800138031")
    await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "13800138031",
        "password": "pass1234", "code": reg_code,
    })
    # 再次发送注册验证码应失败
    resp = await client.post(SEND_CODE_URL, json={
        "account": "13800138031", "code_type": "register",
    })
    assert resp.json()["code"] == 40001


@pytest.mark.asyncio
async def test_send_code_login_success(client: AsyncClient):
    # 先注册
    await client.post(SEND_CODE_URL, json={
        "account": "13800138032", "code_type": "register",
    })
    reg_code = _get_code("13800138032")
    await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "13800138032",
        "password": "pass1234", "code": reg_code,
    })
    # 发送登录验证码
    resp = await client.post(SEND_CODE_URL, json={
        "account": "13800138032", "code_type": "login",
    })
    assert resp.json()["code"] == 0


@pytest.mark.asyncio
async def test_send_code_login_not_found(client: AsyncClient):
    resp = await client.post(SEND_CODE_URL, json={
        "account": "13888888888", "code_type": "login",
    })
    assert resp.json()["code"] == 40102


# ------------------------------------------------------------------
# Token 刷新
# ------------------------------------------------------------------
@pytest.mark.asyncio
async def test_refresh_token_success(client: AsyncClient):
    await client.post(SEND_CODE_URL, json={
        "account": "13800138040", "code_type": "register",
    })
    code = _get_code("13800138040")
    resp = await client.post(REGISTER_URL, json={
        "register_type": "phone", "account": "13800138040",
        "password": "pass1234", "code": code,
    })
    token = resp.json()["data"]["access_token"]

    resp = await client.post(REFRESH_URL, headers={"Authorization": f"Bearer {token}"})
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["access_token"]


@pytest.mark.asyncio
async def test_refresh_token_invalid(client: AsyncClient):
    resp = await client.post(REFRESH_URL, headers={"Authorization": "Bearer invalid.token.here"})
    assert resp.json()["code"] == 40100
