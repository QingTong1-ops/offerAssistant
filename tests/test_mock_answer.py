"""面试答题训练模块单元测试"""

import json

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.interview import InterviewFramework
from app.models.mock_answer import MockAnswerRecord
from app.services.auth_service import _fallback_store
from tests.conftest import TestAsyncSessionLocal

# ── URL ────────────────────────────────────────────────────────
FRAMEWORKS_URL = "/api/mock-answer/frameworks"
EVALUATE_URL = "/api/mock-answer/evaluate"
HISTORY_URL = "/api/mock-answer/history"
GROWTH_CURVE_URL = "/api/mock-answer/growth-curve"

TEST_PHONE = "13800000301"
TEST_PASSWORD = "pass1234"


# ── helpers ────────────────────────────────────────────────────
async def _register_and_login(client: AsyncClient, phone: str, password: str) -> str:
    """注册用户并登录，返回 access_token"""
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


async def _seed_framework(name: str = "STAR") -> int:
    """在测试库中创建答题框架并返回 ID"""
    async with TestAsyncSessionLocal() as db:
        fw = InterviewFramework(
            name=name,
            description=f"{name} 答题框架",
            steps=json.dumps(
                ["Situation（情境）", "Task（任务）", "Action（行动）", "Result（结果）"]
                if name == "STAR"
                else ["定义", "原理", "场景", "实践"]
            ),
            is_active=True,
        )
        db.add(fw)
        await db.commit()
        await db.refresh(fw)
        return fw.id


async def _seed_mock_record(user_id: int, framework_id: int) -> int:
    """创建一条答题训练记录，用于 history/growth-curve 测试"""
    async with TestAsyncSessionLocal() as db:
        record = MockAnswerRecord(
            user_id=user_id,
            framework_id=framework_id,
            question="请描述你最有挑战性的项目经历",
            answer="我做过一个电商项目，负责后端开发...",
            completeness_score=72,
            missing_parts=json.dumps(["Action", "Result"], ensure_ascii=False),
            suggestions=json.dumps(
                ["详细描述你采取了哪些具体行动", "用数据量化你的成果"]
            ),
            optimized_answer="在 XX 项目中（Situation），我负责...",
        )
        db.add(record)
        await db.commit()
        await db.refresh(record)
        return record.id


# ═══════════════════════════════════════════════════════════════
# GET /api/mock-answer/frameworks  —  答题框架列表
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_frameworks_empty(client: AsyncClient):
    """无框架时返回空列表"""
    token = await _register_and_login(client, TEST_PHONE, TEST_PASSWORD)
    resp = await client.get(FRAMEWORKS_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_frameworks_has_data(client: AsyncClient):
    """有框架时返回列表（含 id、name、description、steps）"""
    await _seed_framework("STAR")
    token = await _register_and_login(client, "13800000302", TEST_PASSWORD)
    resp = await client.get(FRAMEWORKS_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert len(data["data"]) >= 1
    fw = data["data"][0]
    assert "id" in fw
    assert "name" in fw
    assert "description" in fw
    assert "steps" in fw
    assert isinstance(fw["steps"], list)


@pytest.mark.asyncio
async def test_frameworks_multiple(client: AsyncClient):
    """多个框架时全部返回"""
    await _seed_framework("STAR")
    await _seed_framework("DPPS")
    token = await _register_and_login(client, "13800000303", TEST_PASSWORD)
    resp = await client.get(FRAMEWORKS_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert len(data["data"]) >= 2


@pytest.mark.asyncio
async def test_frameworks_inactive_hidden(client: AsyncClient):
    """非激活框架不返回"""
    async with TestAsyncSessionLocal() as db:
        fw = InterviewFramework(
            name="隐藏框架",
            description="不可见",
            steps=json.dumps(["步骤1"]),
            is_active=False,
        )
        db.add(fw)
        await db.commit()

    token = await _register_and_login(client, "13800000304", TEST_PASSWORD)
    resp = await client.get(FRAMEWORKS_URL, headers=_auth_header(token))
    data = resp.json()
    names = [f["name"] for f in data["data"]]
    assert "隐藏框架" not in names


@pytest.mark.asyncio
async def test_frameworks_no_auth(client: AsyncClient):
    """未登录查框架应返回 403"""
    resp = await client.get(FRAMEWORKS_URL)
    assert resp.status_code == 403


# ═══════════════════════════════════════════════════════════════
# POST /api/mock-answer/evaluate  —  AI 评估回答
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_evaluate_no_auth(client: AsyncClient):
    """未登录调用评估应返回 403"""
    resp = await client.post(EVALUATE_URL, json={
        "question": "测试问题",
        "framework": "STAR",
        "answer": "测试回答",
    })
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_evaluate_framework_not_found(client: AsyncClient):
    """使用不存在的框架应返回 400"""
    token = await _register_and_login(client, "13800000305", TEST_PASSWORD)
    resp = await client.post(EVALUATE_URL, json={
        "question": "测试问题",
        "framework": "不存在的框架",
        "answer": "测试回答",
    }, headers=_auth_header(token))
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_evaluate_success(client: AsyncClient):
    """使用 STAR 框架评估回答（需要 LLM）"""
    await _seed_framework("STAR")
    token = await _register_and_login(client, "13800000306", TEST_PASSWORD)
    resp = await client.post(EVALUATE_URL, json={
        "question": "请描述你最有挑战性的项目经历",
        "framework": "STAR",
        "answer": "在学校期间我参与了 XX 项目的后端开发，负责数据库设计和 API 接口实现..."
        + "最终该项目成功上线，日均 PV 超过 1 万。",
    }, headers=_auth_header(token))
    assert resp.status_code == 200
    data = resp.json()
    assert data["code"] == 0
    result = data["data"]
    assert "completeness_score" in result
    assert "missing_parts" in result
    assert "suggestions" in result
    assert "optimized_answer" in result
    assert 0 <= result["completeness_score"] <= 100


@pytest.mark.asyncio
async def test_evaluate_case_insensitive_framework(client: AsyncClient):
    """框架名称大小写不敏感匹配（需要 LLM）"""
    await _seed_framework("STAR")
    token = await _register_and_login(client, "13800000307", TEST_PASSWORD)
    resp = await client.post(EVALUATE_URL, json={
        "question": "测试问题",
        "framework": "star",  # 小写
        "answer": "小写框架名也应该匹配",
    }, headers=_auth_header(token))
    assert resp.status_code == 200


# ═══════════════════════════════════════════════════════════════
# GET /api/mock-answer/history  —  历史答题记录
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_history_empty(client: AsyncClient):
    """新用户无答题记录，返回空列表"""
    token = await _register_and_login(client, "13800000308", TEST_PASSWORD)
    resp = await client.get(HISTORY_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_history_has_data(client: AsyncClient):
    """有记录时返回历史列表（按时间倒序、含框架名）"""
    fw_id = await _seed_framework("STAR")

    # 注册用户并手动写入一条记录
    phone = "13800000309"
    token = await _register_and_login(client, phone, TEST_PASSWORD)

    # 通过 service 层用户 ID 查不到？用 API 直接写 DB
    async with TestAsyncSessionLocal() as db:
        from app.models.user import User
        user_result = await db.execute(
            select(User).where(User.phone == phone)
        )
        user = user_result.scalar_one()
        await _seed_mock_record(user.id, fw_id)

    resp = await client.get(HISTORY_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert len(data["data"]) >= 1
    record = data["data"][0]
    assert "id" in record
    assert "question" in record
    assert "framework" in record  # 框架名称（非 id）
    assert "completeness_score" in record
    assert "created_at" in record


@pytest.mark.asyncio
async def test_history_no_auth(client: AsyncClient):
    """未登录查历史应返回 403"""
    resp = await client.get(HISTORY_URL)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_history_other_user_isolated(client: AsyncClient):
    """用户 A 看不到用户 B 的记录"""
    fw_id = await _seed_framework("STAR")

    # 用户 A 写记录
    token_a = await _register_and_login(client, "13800000310", TEST_PASSWORD)
    async with TestAsyncSessionLocal() as db:
        from app.models.user import User
        user_a = (await db.execute(select(User).where(User.phone == "13800000310"))).scalar_one()
        await _seed_mock_record(user_a.id, fw_id)

    # 用户 B 查
    token_b = await _register_and_login(client, "13800000311", TEST_PASSWORD)
    resp = await client.get(HISTORY_URL, headers=_auth_header(token_b))
    data = resp.json()
    assert data["data"] == []


# ═══════════════════════════════════════════════════════════════
# GET /api/mock-answer/growth-curve  —  成长曲线
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_growth_curve_empty(client: AsyncClient):
    """新用户无成长曲线数据"""
    token = await _register_and_login(client, "13800000312", TEST_PASSWORD)
    resp = await client.get(GROWTH_CURVE_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    result = data["data"]
    assert "metric_type" in result
    assert "data_points" in result
    assert result["data_points"] == []


@pytest.mark.asyncio
async def test_growth_curve_has_data(client: AsyncClient):
    """有记录时返回按日期聚合的平均分"""
    fw_id = await _seed_framework("STAR")

    phone = "13800000313"
    token = await _register_and_login(client, phone, TEST_PASSWORD)

    async with TestAsyncSessionLocal() as db:
        from app.models.user import User
        user = (await db.execute(select(User).where(User.phone == phone))).scalar_one()
        await _seed_mock_record(user.id, fw_id)

    resp = await client.get(GROWTH_CURVE_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    result = data["data"]
    assert result["metric_type"] == "expression_completeness"
    assert len(result["data_points"]) >= 1
    point = result["data_points"][0]
    assert "date" in point
    assert "value" in point


@pytest.mark.asyncio
async def test_growth_curve_no_auth(client: AsyncClient):
    """未登录查成长曲线应返回 403"""
    resp = await client.get(GROWTH_CURVE_URL)
    assert resp.status_code == 403
