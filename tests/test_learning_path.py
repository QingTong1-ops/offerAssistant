"""路径规划模块单元测试：路径生成、任务管理、学习资源查询与推荐"""

import json
from unittest.mock import MagicMock, patch

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select

from app.models.diagnosis import DiagnosisDetail, DiagnosisRecord
from app.models.learning_path import LearningPath, LearningResource, PathTask
from app.models.user import User
from app.security import create_access_token, hash_password
from app.services.auth_service import _fallback_store
from app.services.learning_path_service import LearningPathService, ServiceException
from tests.conftest import get_test_session

# ------------------------------------------------------------------
# 常量
# ------------------------------------------------------------------
GENERATE_URL = "/api/learning-paths/generate"
PATHS_URL = "/api/learning-paths"
RESOURCES_URL = "/api/learning-resources"
RECOMMEND_URL = "/api/learning-resources/recommend"

MOCK_AI_PATH_RESULT = {
    "main_path": {
        "title": "冲刺字节跳动后端开发 8 周路径",
        "description": "基于你的诊断报告，制定从当前水平到满足大厂后端门槛的完整学习计划，重点补强算法和计算机基础短板。",
        "total_weeks": 8,
        "weeks": [
            {
                "week": 1,
                "title": "算法基础强化",
                "tasks": [
                    {"title": "完成 LeetCode Hot 100 第 1-20 题", "description": "重点练习数组、链表、栈队列"},
                    {"title": "复习排序算法", "description": "手写快排、归并、堆排序，分析时间/空间复杂度"},
                    {"title": "学习算法复杂度分析", "description": "掌握大O表示法，能分析常见代码的时间空间复杂度"},
                ],
            },
            {
                "week": 2,
                "title": "计算机基础补强",
                "tasks": [
                    {"title": "操作系统核心概念复习", "description": "进程线程、死锁、内存管理、文件系统"},
                    {"title": "计算机网络基础", "description": "TCP/IP、HTTP/HTTPS、DNS、CDN"},
                    {"title": "数据库原理", "description": "索引原理、事务隔离级别、SQL优化"},
                ],
            },
        ],
    },
    "alternative_paths": [
        {
            "title": "降级策略：转投中厂/独角兽",
            "description": "降低企业梯度要求，先拿offer积累经验，再内部晋升或跳槽大厂。",
            "total_weeks": 4,
            "weeks": [
                {
                    "week": 1,
                    "title": "调整求职策略",
                    "tasks": [
                        {"title": "梳理中厂目标清单", "description": "列出20家中厂和独角兽公司"},
                        {"title": "针对性优化简历", "description": "根据不同公司特点调整简历侧重点"},
                    ],
                },
            ],
        },
        {
            "title": "深造路径：考研提升学历",
            "description": "通过读研提升学历背景和专业技能，为长期职业发展打基础。",
            "total_weeks": 12,
            "weeks": [
                {
                    "week": 1,
                    "title": "考研准备启动",
                    "tasks": [
                        {"title": "确定目标院校和专业", "description": "了解408考试内容和分数线"},
                        {"title": "购买复习资料", "description": "王道考研系列、历年真题"},
                    ],
                },
            ],
        },
    ],
}

MOCK_AI_RECOMMEND_RESULT = {
    "recommended_resource_ids": [1, 3, 5],
    "reason": "根据您的薄弱维度推荐相关资源",
}


# ------------------------------------------------------------------
# 辅助函数
# ------------------------------------------------------------------
def _make_mock_llm(json_result: dict):
    """创建模拟的 LLM 实例"""
    mock_llm = MagicMock()
    mock_response = MagicMock()
    mock_response.content = json.dumps(json_result, ensure_ascii=False)
    mock_llm.invoke.return_value = mock_response
    return mock_llm


async def _register_and_get_token(
    client: AsyncClient, phone: str = "13800001001"
) -> str:
    """注册用户并返回 access_token"""
    await client.post("/api/auth/send-code", json={
        "account": phone, "code_type": "register",
    })
    code = _fallback_store[phone][0]
    resp = await client.post("/api/auth/register", json={
        "register_type": "phone", "account": phone,
        "password": "pass1234", "code": code,
    })
    return resp.json()["data"]["access_token"]


async def _create_diagnosis(user_id: int, **overrides) -> int:
    """直接创建诊断报告，返回 diagnosis_id"""
    async with get_test_session() as db:
        record = DiagnosisRecord(
            user_id=user_id,
            target_position=overrides.get("target_position", "后端开发工程师"),
            target_company_tier=overrides.get("target_company_tier", "大厂"),
            overall_score=overrides.get("overall_score", 62),
            gap_count_critical=overrides.get("gap_count_critical", 2),
            gap_count_moderate=overrides.get("gap_count_moderate", 1),
            suggested_weeks=overrides.get("suggested_weeks", 8),
            report_json=overrides.get("report_json", json.dumps({
                "overall_summary": "测试诊断报告",
                "improvement_plan": [
                    {"dimension": "coding", "suggestion": "刷算法题", "priority": "high"},
                    {"dimension": "computer_basic", "suggestion": "学操作系统", "priority": "medium"},
                ],
            })),
        )
        db.add(record)
        await db.flush()

        # 添加诊断详情
        details_data = overrides.get("details", [
            {"dimension": "coding", "sub_dimension": "算法能力", "user_score": 5, "target_score": 8, "gap": 3, "is_changable": True},
            {"dimension": "computer_basic", "sub_dimension": "操作系统", "user_score": 4, "target_score": 8, "gap": 4, "is_changable": True},
            {"dimension": "soft_skill", "sub_dimension": "学校档次", "user_score": 3, "target_score": 6, "gap": 3, "is_changable": False},
        ])
        for d in details_data:
            detail = DiagnosisDetail(
                record_id=record.id,
                dimension=d["dimension"],
                sub_dimension=d["sub_dimension"],
                user_score=d["user_score"],
                target_score=d["target_score"],
                gap=d["gap"],
                is_changable=d["is_changable"],
            )
            db.add(detail)

        await db.commit()
        return record.id


async def _create_resource(**overrides) -> int:
    """直接创建学习资源，返回 resource_id"""
    async with get_test_session() as db:
        resource = LearningResource(
            direction=overrides.get("direction", "后端"),
            topic=overrides.get("topic", "Redis"),
            title=overrides.get("title", "Redis 从入门到精通"),
            url=overrides.get("url", "https://example.com/redis"),
            resource_type=overrides.get("resource_type", "免费课程"),
            cost=overrides.get("cost", "免费"),
            difficulty=overrides.get("difficulty", "中级"),
            is_active=True,
        )
        db.add(resource)
        await db.commit()
        await db.refresh(resource)
        return resource.id


async def _create_user_in_db(phone: str = "13800001099") -> tuple[str, int]:
    """直接在数据库中创建用户，返回 (token, user_id)"""
    async with get_test_session() as db:
        user = User(
            phone=phone,
            password_hash=hash_password("pass1234"),
            is_active=True,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        token = create_access_token({"sub": str(user.id)})
        return token, user.id


# ==================================================================
# API 层测试：POST /api/learning-paths/generate 路径生成
# ==================================================================
@pytest.mark.asyncio
async def test_generate_success(client: AsyncClient):
    """正常生成路径：传入 diagnosis_id，返回主路径 + 备选路径"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        token, user_id = await _create_user_in_db("13800001101")
        diag_id = await _create_diagnosis(user_id)

        resp = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    assert data["code"] == 0, data
    assert data["message"] == "路径已生成"
    paths = data["data"]
    assert len(paths) == 3  # 1 主路径 + 2 备选

    main_path = paths[0]
    assert main_path["path_type"] == "main"
    assert main_path["title"] == "冲刺字节跳动后端开发 8 周路径"
    assert main_path["total_weeks"] == 8
    assert main_path["target_position"] == "后端开发工程师"
    assert len(main_path["tasks"]) > 0
    # 验证 week 1 有 3 个任务
    week1_tasks = [t for t in main_path["tasks"] if t["week_number"] == 1]
    assert len(week1_tasks) == 3

    alt_paths = [p for p in paths if p["path_type"] == "alternative"]
    assert len(alt_paths) == 2


@pytest.mark.asyncio
async def test_generate_no_auth(client: AsyncClient):
    """未认证无法生成路径"""
    resp = await client.post(f"{GENERATE_URL}?diagnosis_id=1")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_generate_diagnosis_not_found(client: AsyncClient):
    """诊断报告不存在时返回错误"""
    token = await _register_and_get_token(client, "13800001102")
    resp = await client.post(
        f"{GENERATE_URL}?diagnosis_id=99999",
        headers={"Authorization": f"Bearer {token}"},
    )
    data = resp.json()
    assert data["code"] == 40401
    assert "不存在" in data["message"]


@pytest.mark.asyncio
async def test_generate_wrong_user_diagnosis(client: AsyncClient):
    """不能基于其他用户的诊断报告生成路径"""
    token_a, user_a_id = await _create_user_in_db("13800001103")
    token_b, user_b_id = await _create_user_in_db("13800001104")
    diag_id = await _create_diagnosis(user_a_id)

    # 用户 B 尝试基于用户 A 的诊断生成路径
    resp = await client.post(
        f"{GENERATE_URL}?diagnosis_id={diag_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    data = resp.json()
    assert data["code"] == 40401


@pytest.mark.asyncio
async def test_generate_ai_fallback(client: AsyncClient):
    """AI 调用失败时走降级路径，仍能正常生成"""
    with patch("app.services.learning_path_service.get_llm") as mock_get_llm:
        mock_get_llm.side_effect = Exception("LLM 服务不可用")

        token, user_id = await _create_user_in_db("13800001105")
        diag_id = await _create_diagnosis(user_id)

        resp = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    assert data["code"] == 0, data
    paths = data["data"]
    assert len(paths) == 3  # 降级路径也生成 3 条
    for path in paths:
        assert len(path["tasks"]) > 0
        assert path["total_weeks"] > 0


@pytest.mark.asyncio
async def test_generate_with_empty_ai_result(client: AsyncClient):
    """AI 返回空结果时返回错误"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm({})):
        token, user_id = await _create_user_in_db("13800001106")
        diag_id = await _create_diagnosis(user_id)

        resp = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    # AI 返回空 → 走降级（仍成功）
    assert data["code"] == 0, data


# ==================================================================
# API 层测试：GET /api/learning-paths 路径列表
# ==================================================================
@pytest.mark.asyncio
async def test_list_paths_empty(client: AsyncClient):
    """新用户路径列表为空"""
    token = await _register_and_get_token(client, "13800001201")
    resp = await client.get(
        PATHS_URL,
        headers={"Authorization": f"Bearer {token}"},
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_list_paths_with_data(client: AsyncClient):
    """生成路径后能在列表中看到"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        token, user_id = await _create_user_in_db("13800001202")
        diag_id = await _create_diagnosis(user_id)

        # 先生成路径
        await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

        # 再查询列表
        resp = await client.get(
            PATHS_URL,
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    assert data["code"] == 0
    items = data["data"]
    assert len(items) == 3

    # 验证主路径字段（不依赖列表排序，用 path_type 查找）
    main_paths = [p for p in items if p["path_type"] == "main"]
    assert len(main_paths) == 1
    assert main_paths[0]["title"] == "冲刺字节跳动后端开发 8 周路径"
    assert main_paths[0]["target_position"] == "后端开发工程师"

    # 验证备选路径
    alt_paths = [p for p in items if p["path_type"] == "alternative"]
    assert len(alt_paths) == 2


@pytest.mark.asyncio
async def test_list_paths_isolated_by_user(client: AsyncClient):
    """用户只能看到自己的路径"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        token_a, user_a_id = await _create_user_in_db("13800001203")
        token_b, user_b_id = await _create_user_in_db("13800001204")

        diag_a = await _create_diagnosis(user_a_id, target_position="用户A的岗位")
        diag_b = await _create_diagnosis(user_b_id, target_position="用户B的岗位")

        await client.post(f"{GENERATE_URL}?diagnosis_id={diag_a}",
                          headers={"Authorization": f"Bearer {token_a}"})
        await client.post(f"{GENERATE_URL}?diagnosis_id={diag_b}",
                          headers={"Authorization": f"Bearer {token_b}"})

        resp_a = await client.get(PATHS_URL, headers={"Authorization": f"Bearer {token_a}"})
        resp_b = await client.get(PATHS_URL, headers={"Authorization": f"Bearer {token_b}"})

    assert len(resp_a.json()["data"]) == 3
    assert len(resp_b.json()["data"]) == 3


# ==================================================================
# API 层测试：GET /api/learning-paths/{id} 路径详情
# ==================================================================
@pytest.mark.asyncio
async def test_get_path_found(client: AsyncClient):
    """获取存在的路径详情"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        token, user_id = await _create_user_in_db("13800001301")
        diag_id = await _create_diagnosis(user_id)

        gen_resp = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        path_id = gen_resp.json()["data"][0]["id"]

        resp = await client.get(
            f"{PATHS_URL}/{path_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    assert data["code"] == 0
    path = data["data"]
    assert path["id"] == path_id
    assert path["path_type"] == "main"
    assert len(path["tasks"]) > 0
    # 验证 tasks 包含必要字段
    for task in path["tasks"]:
        assert "id" in task
        assert "week_number" in task
        assert "order_in_week" in task
        assert "title" in task
        assert "is_completed" in task


@pytest.mark.asyncio
async def test_get_path_not_found(client: AsyncClient):
    """获取不存在的路径"""
    token = await _register_and_get_token(client, "13800001302")
    resp = await client.get(
        f"{PATHS_URL}/99999",
        headers={"Authorization": f"Bearer {token}"},
    )
    data = resp.json()
    assert data["code"] == 40401


@pytest.mark.asyncio
async def test_get_path_wrong_user(client: AsyncClient):
    """不能获取其他用户的路径"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        token_a, user_a_id = await _create_user_in_db("13800001303")
        token_b, user_b_id = await _create_user_in_db("13800001304")

        diag_a = await _create_diagnosis(user_a_id)
        gen_resp = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_a}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        path_id = gen_resp.json()["data"][0]["id"]

        # 用户 B 尝试获取用户 A 的路径
        resp = await client.get(
            f"{PATHS_URL}/{path_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        data = resp.json()

    assert data["code"] == 40401


@pytest.mark.asyncio
async def test_get_path_no_auth(client: AsyncClient):
    """未认证无法查看路径详情"""
    resp = await client.get(f"{PATHS_URL}/1")
    assert resp.status_code == 403


# ==================================================================
# API 层测试：PUT /api/learning-paths/{id}/tasks/{tid}/complete 完成任务
# ==================================================================
@pytest.mark.asyncio
async def test_complete_task_success(client: AsyncClient):
    """正常标记任务完成"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        token, user_id = await _create_user_in_db("13800001401")
        diag_id = await _create_diagnosis(user_id)

        gen_resp = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        path_id = gen_resp.json()["data"][0]["id"]

        # 获取路径详情，找到第一个任务
        detail_resp = await client.get(
            f"{PATHS_URL}/{path_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        tasks = detail_resp.json()["data"]["tasks"]
        assert len(tasks) > 0
        task_id = tasks[0]["id"]
        assert tasks[0]["is_completed"] is False

        # 标记完成
        resp = await client.put(
            f"{PATHS_URL}/{path_id}/tasks/{task_id}/complete",
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    assert data["code"] == 0
    assert "完成" in data["message"]

    # 再次查询确认状态变更
    detail_resp2 = await client.get(
        f"{PATHS_URL}/{path_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    updated_task = [t for t in detail_resp2.json()["data"]["tasks"] if t["id"] == task_id][0]
    assert updated_task["is_completed"] is True


@pytest.mark.asyncio
async def test_complete_task_not_found(client: AsyncClient):
    """标记不存在的任务"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        token, user_id = await _create_user_in_db("13800001402")
        diag_id = await _create_diagnosis(user_id)

        gen_resp = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        path_id = gen_resp.json()["data"][0]["id"]

        resp = await client.put(
            f"{PATHS_URL}/{path_id}/tasks/99999/complete",
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    assert data["code"] == 40401


@pytest.mark.asyncio
async def test_complete_task_wrong_user(client: AsyncClient):
    """不能操作其他用户的路径任务"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        token_a, user_a_id = await _create_user_in_db("13800001403")
        token_b, user_b_id = await _create_user_in_db("13800001404")

        diag_a = await _create_diagnosis(user_a_id)
        gen_resp = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_a}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        path_id = gen_resp.json()["data"][0]["id"]

        # 获取第一个任务 ID
        detail_resp = await client.get(
            f"{PATHS_URL}/{path_id}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        task_id = detail_resp.json()["data"]["tasks"][0]["id"]

        # 用户 B 尝试标记任务
        resp = await client.put(
            f"{PATHS_URL}/{path_id}/tasks/{task_id}/complete",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        data = resp.json()

    assert data["code"] == 40401


@pytest.mark.asyncio
async def test_complete_task_no_auth(client: AsyncClient):
    """未认证无法标记任务"""
    resp = await client.put(f"{PATHS_URL}/1/tasks/1/complete")
    assert resp.status_code == 403


# ==================================================================
# API 层测试：DELETE /api/learning-paths/{id} 删除路径
# ==================================================================
@pytest.mark.asyncio
async def test_delete_path_success(client: AsyncClient):
    """正常删除路径（软删除）"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        token, user_id = await _create_user_in_db("13800001411")
        diag_id = await _create_diagnosis(user_id)

        gen_resp = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        path_id = gen_resp.json()["data"][0]["id"]

        # 删除路径
        resp = await client.delete(
            f"{PATHS_URL}/{path_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    assert data["code"] == 0
    assert "已删除" in data["message"]

    # 再次查询列表，已删除的路径不出现
    list_resp = await client.get(
        PATHS_URL,
        headers={"Authorization": f"Bearer {token}"},
    )
    remaining = list_resp.json()["data"]
    remaining_ids = [p["id"] for p in remaining]
    assert path_id not in remaining_ids


@pytest.mark.asyncio
async def test_delete_path_not_found(client: AsyncClient):
    """删除不存在的路径"""
    token = await _register_and_get_token(client, "13800001412")
    resp = await client.delete(
        f"{PATHS_URL}/99999",
        headers={"Authorization": f"Bearer {token}"},
    )
    data = resp.json()
    assert data["code"] == 40401
    assert "不存在" in data["message"]


@pytest.mark.asyncio
async def test_delete_path_wrong_user(client: AsyncClient):
    """不能删除其他用户的路径"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        token_a, user_a_id = await _create_user_in_db("13800001413")
        token_b, user_b_id = await _create_user_in_db("13800001414")

        diag_a = await _create_diagnosis(user_a_id)
        gen_resp = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_a}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        path_id = gen_resp.json()["data"][0]["id"]

        # 用户 B 尝试删除用户 A 的路径
        resp = await client.delete(
            f"{PATHS_URL}/{path_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        data = resp.json()

    assert data["code"] == 40401


@pytest.mark.asyncio
async def test_delete_path_no_auth(client: AsyncClient):
    """未认证无法删除路径"""
    resp = await client.delete(f"{PATHS_URL}/1")
    assert resp.status_code == 403


# ==================================================================
# API 层测试：路径生成时的路径覆盖
# ==================================================================
@pytest.mark.asyncio
async def test_generate_overwrites_old_paths(client: AsyncClient):
    """重新生成路径时，旧同类型路径被停用（路径覆盖）"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        token, user_id = await _create_user_in_db("13800001421")
        diag_id = await _create_diagnosis(user_id)

        # 第一次生成
        gen1 = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        paths1 = gen1.json()["data"]
        old_main_id = paths1[0]["id"]
        assert paths1[0]["path_type"] == "main"

        # 第二次生成（同一用户，另一份诊断）
        diag2 = await _create_diagnosis(user_id, target_position="前端开发工程师")
        gen2 = await client.post(
            f"{GENERATE_URL}?diagnosis_id={diag2}",
            headers={"Authorization": f"Bearer {token}"},
        )
        paths2 = gen2.json()["data"]
        new_main_id = paths2[0]["id"]
        assert paths2[0]["path_type"] == "main"

        # 新主路径 ID 与旧主路径不同（是新创建的）
        assert new_main_id != old_main_id

        # 查询列表：旧路径已被覆盖（is_active=False），只显示新路径
        list_resp = await client.get(
            PATHS_URL,
            headers={"Authorization": f"Bearer {token}"},
        )
        active_paths = list_resp.json()["data"]
        active_ids = [p["id"] for p in active_paths]

        # 旧主路径不在活跃列表中
        assert old_main_id not in active_ids
        # 新主路径在活跃列表中
        assert new_main_id in active_ids
        # 总共仍然只有 3 条活跃路径（1 主 + 2 备选）
        assert len(active_paths) == 3


# ==================================================================
# API 层测试：GET /api/learning-resources 资源列表
# ==================================================================
@pytest.mark.asyncio
async def test_list_resources_empty(client: AsyncClient):
    """资源库为空时返回空列表"""
    resp = await client.get(RESOURCES_URL)
    data = resp.json()
    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_list_resources_with_data(client: AsyncClient):
    """有资源时正常返回"""
    await _create_resource(title="Redis 入门", direction="后端", topic="Redis")
    await _create_resource(title="React 实战", direction="前端", topic="React")

    resp = await client.get(RESOURCES_URL)
    data = resp.json()
    assert data["code"] == 0
    items = data["data"]
    assert len(items) >= 2
    for item in items:
        assert "id" in item
        assert "direction" in item
        assert "topic" in item
        assert "title" in item
        assert "resource_type" in item


@pytest.mark.asyncio
async def test_list_resources_filter_direction(client: AsyncClient):
    """按方向筛选资源"""
    await _create_resource(title="后端资源", direction="后端", topic="Go")
    await _create_resource(title="前端资源", direction="前端", topic="Vue")

    resp = await client.get(f"{RESOURCES_URL}?direction=后端")
    items = resp.json()["data"]
    assert all(r["direction"] == "后端" for r in items)
    assert len(items) >= 1


@pytest.mark.asyncio
async def test_list_resources_filter_topic(client: AsyncClient):
    """按主题筛选资源"""
    await _create_resource(title="Kafka 指南", topic="Kafka")
    await _create_resource(title="Redis 指南", topic="Redis")

    resp = await client.get(f"{RESOURCES_URL}?topic=Redis")
    items = resp.json()["data"]
    assert all(r["topic"] == "Redis" for r in items)


@pytest.mark.asyncio
async def test_list_resources_combined_filter(client: AsyncClient):
    """同时按方向和主题筛选"""
    await _create_resource(title="后端-Redis", direction="后端", topic="Redis")
    await _create_resource(title="后端-Kafka", direction="后端", topic="Kafka")
    await _create_resource(title="前端-Redis", direction="前端", topic="Redis")

    resp = await client.get(f"{RESOURCES_URL}?direction=后端&topic=Redis")
    items = resp.json()["data"]
    for r in items:
        assert r["direction"] == "后端"
        assert r["topic"] == "Redis"


@pytest.mark.asyncio
async def test_list_resources_no_auth_required(client: AsyncClient):
    """资源列表不需要认证（公开接口）"""
    await _create_resource()
    resp = await client.get(RESOURCES_URL)
    assert resp.json()["code"] == 0


# ==================================================================
# API 层测试：GET /api/learning-resources/recommend 资源推荐
# ==================================================================
@pytest.mark.asyncio
async def test_recommend_success(client: AsyncClient):
    """正常 AI 个性化推荐"""
    # 创建资源并记录 ID
    r1_id = await _create_resource(title="算法学习指南", direction="后端", topic="算法",
                                   resource_type="文档", difficulty="中级")
    r3_id = await _create_resource(title="操作系统精讲", direction="后端", topic="操作系统",
                                   resource_type="付费课程", difficulty="高级")
    await _create_resource(title="Go语言实战", direction="后端", topic="Go",
                           resource_type="书籍", difficulty="初级")

    # 使用真实资源 ID 构造 mock 结果
    mock_result = {"recommended_resource_ids": [r1_id, r3_id], "reason": "匹配薄弱维度"}

    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(mock_result)):
        token, user_id = await _create_user_in_db("13800001501")
        await _create_diagnosis(user_id)

        resp = await client.get(
            RECOMMEND_URL,
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    assert data["code"] == 0, data
    assert "推荐" in data["message"]
    items = data["data"]
    # 推荐了 r1 和 r3
    assert len(items) >= 1


@pytest.mark.asyncio
async def test_recommend_no_diagnosis(client: AsyncClient):
    """没有诊断报告时返回空"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_RECOMMEND_RESULT)):
        token = await _register_and_get_token(client, "13800001502")
        resp = await client.get(
            RECOMMEND_URL,
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_recommend_no_resources(client: AsyncClient):
    """资源库为空时返回空"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_RECOMMEND_RESULT)):
        token, user_id = await _create_user_in_db("13800001503")
        await _create_diagnosis(user_id)

        resp = await client.get(
            RECOMMEND_URL,
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_recommend_ai_fallback(client: AsyncClient):
    """AI 推荐失败时走关键词降级匹配"""
    await _create_resource(title="算法从入门到精通", direction="后端", topic="算法", cost="免费")
    await _create_resource(title="操作系统深入浅出", direction="后端", topic="操作系统", cost="免费")

    with patch("app.services.learning_path_service.get_llm") as mock_get_llm:
        mock_get_llm.side_effect = Exception("LLM 不可用")

        token, user_id = await _create_user_in_db("13800001504")
        await _create_diagnosis(user_id)  # 薄弱维度: 算法、操作系统

        resp = await client.get(
            RECOMMEND_URL,
            headers={"Authorization": f"Bearer {token}"},
        )
        data = resp.json()

    assert data["code"] == 0, data
    items = data["data"]
    # 降级匹配：算法和操作系统关键词命中了资源
    assert len(items) >= 1


@pytest.mark.asyncio
async def test_recommend_no_auth(client: AsyncClient):
    """未认证无法获取推荐"""
    resp = await client.get(RECOMMEND_URL)
    assert resp.status_code == 403


# ==================================================================
# Service 层测试：内部方法
# ==================================================================

class TestLearningPathServiceInternals:
    """直接测试 LearningPathService 的内部方法"""

    @pytest_asyncio.fixture
    async def service(self):
        """创建带数据库会话的 service 实例"""
        async with get_test_session() as db:
            yield LearningPathService(db)

    # ------------------------------------------------------------------
    # _parse_ai_response
    # ------------------------------------------------------------------
    def test_parse_json_code_block(self, service):
        """解析 ```json...``` 包裹的响应"""
        content = '```json\n{"key": "value", "num": 42}\n```'
        result = service._parse_ai_response(content)
        assert result == {"key": "value", "num": 42}

    def test_parse_json_plain(self, service):
        """解析纯 JSON 响应"""
        content = '{"key": "value", "num": 42}'
        result = service._parse_ai_response(content)
        assert result == {"key": "value", "num": 42}

    def test_parse_json_with_text_around(self, service):
        """解析混杂文字的 JSON"""
        content = '这是路径规划：\n{"key": "value"}\n希望对你有帮助'
        result = service._parse_ai_response(content)
        assert result == {"key": "value"}

    def test_parse_json_invalid(self, service):
        """无效 JSON 返回空字典"""
        result = service._parse_ai_response("这不是JSON")
        assert result == {}

    def test_parse_json_nested(self, service):
        """解析嵌套复杂 JSON"""
        content = json.dumps(MOCK_AI_PATH_RESULT, ensure_ascii=False)
        result = service._parse_ai_response(content)
        assert result["main_path"]["total_weeks"] == 8
        assert len(result["alternative_paths"]) == 2

    # ------------------------------------------------------------------
    # _fallback_paths
    # ------------------------------------------------------------------
    def test_fallback_paths_has_main_and_alternatives(self, service):
        """降级路径包含主路径和备选"""
        result = service._fallback_paths()
        assert "main_path" in result
        assert "alternative_paths" in result
        assert len(result["alternative_paths"]) >= 2

    def test_fallback_paths_have_tasks(self, service):
        """降级路径每条都有任务"""
        result = service._fallback_paths()
        main_weeks = result["main_path"]["weeks"]
        assert len(main_weeks) >= 2
        for week in main_weeks:
            assert len(week["tasks"]) > 0

        for alt in result["alternative_paths"]:
            assert len(alt["weeks"]) > 0
            assert len(alt["weeks"][0]["tasks"]) > 0

    # ------------------------------------------------------------------
    # _path_to_dict
    # ------------------------------------------------------------------
    @pytest.mark.asyncio
    async def test_path_to_dict(self, service):
        """ORM 对象转字典格式正确"""
        # 在数据库中创建一条路径
        async with get_test_session() as db:
            user = User(phone="13800001901", password_hash=hash_password("pass1234"))
            db.add(user)
            await db.flush()

            path = LearningPath(
                user_id=user.id,
                path_type="main",
                title="测试路径",
                description="测试描述",
                total_weeks=4,
            )
            db.add(path)
            await db.flush()

            task = PathTask(
                path_id=path.id,
                week_number=1,
                order_in_week=1,
                title="测试任务",
                description="任务描述",
                is_completed=False,
            )
            db.add(task)
            await db.commit()

            # 重新加载
            result = await db.execute(
                select(LearningPath).where(LearningPath.id == path.id)
            )
            path = result.scalar_one()
            # 手动加载 tasks
            await db.refresh(path, ["tasks"])

        d = service._path_to_dict(path)
        assert d["id"] == path.id
        assert d["path_type"] == "main"
        assert d["title"] == "测试路径"
        assert d["total_weeks"] == 4
        assert d["target_position"] is None  # 没有关联诊断
        assert len(d["tasks"]) == 1
        assert d["tasks"][0]["title"] == "测试任务"
        assert d["tasks"][0]["is_completed"] is False

    # ------------------------------------------------------------------
    # _build_diagnosis_summary
    # ------------------------------------------------------------------
    @pytest.mark.asyncio
    async def test_build_diagnosis_summary(self, service):
        """诊断摘要包含关键信息"""
        async with get_test_session() as db:
            user = User(phone="13800001902", password_hash=hash_password("pass1234"))
            db.add(user)
            await db.flush()

            record = DiagnosisRecord(
                user_id=user.id,
                target_position="后端开发工程师",
                target_company_tier="大厂",
                overall_score=62,
                gap_count_critical=2,
                gap_count_moderate=1,
                suggested_weeks=8,
                report_json=json.dumps({"overall_summary": "测试总结"}),
            )
            db.add(record)
            await db.flush()

            detail = DiagnosisDetail(
                record_id=record.id,
                dimension="coding",
                sub_dimension="算法能力",
                user_score=5,
                target_score=8,
                gap=3,
                is_changable=True,
            )
            db.add(detail)
            await db.commit()
            await db.refresh(record, ["details"])

        summary = service._build_diagnosis_summary(record)
        assert "后端开发工程师" in summary
        assert "大厂" in summary
        assert "62%" in summary
        assert "算法能力" in summary
        assert "可改变" in summary

    # ------------------------------------------------------------------
    # _fallback_recommend
    # ------------------------------------------------------------------
    def test_fallback_recommend_keyword_match(self, service):
        """降级推荐：关键词匹配成功"""
        resources = [
            {"id": 1, "direction": "后端", "topic": "Redis", "title": "Redis高级", "cost": "免费", "resource_type": "文档", "url": "", "difficulty": "高级"},
            {"id": 2, "direction": "前端", "topic": "React", "title": "React入门", "cost": "付费", "resource_type": "课程", "url": "", "difficulty": "初级"},
            {"id": 3, "direction": "后端", "topic": "算法", "title": "算法导论", "cost": "免费", "resource_type": "书籍", "url": "", "difficulty": "高级"},
        ]
        weak_dims = [
            {"dimension": "算法", "sub_dimension": "刷题", "gap": 3},
        ]
        result = service._fallback_recommend(resources, weak_dims)
        assert len(result) >= 1
        # 算法相关的应该排前面（resource id=3 的 topic 是"算法"，直接匹配）
        assert result[0]["id"] == 3


# ==================================================================
# Service 层测试：核心业务流程
# ==================================================================
@pytest.mark.asyncio
async def test_service_generate_and_list_paths():
    """Service 直接调用：生成路径 → 列表查询完整流程"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        async with get_test_session() as db:
            # 创建用户
            user = User(phone="13800001951", password_hash=hash_password("pass1234"))
            db.add(user)
            await db.flush()

            # 创建诊断
            record = DiagnosisRecord(
                user_id=user.id,
                target_position="后端开发工程师",
                target_company_tier="大厂",
                overall_score=62,
                gap_count_critical=2,
                gap_count_moderate=1,
            )
            db.add(record)
            await db.flush()

            detail = DiagnosisDetail(
                record_id=record.id,
                dimension="coding",
                sub_dimension="算法能力",
                user_score=5,
                target_score=8,
                gap=3,
                is_changable=True,
            )
            db.add(detail)
            await db.commit()

            service = LearningPathService(db)

            # 生成路径
            paths = await service.generate_path(user.id, record.id)
            assert len(paths) == 3
            assert paths[0]["path_type"] == "main"

            # 列表查询
            path_list = await service.list_paths(user.id)
            assert len(path_list) == 3


@pytest.mark.asyncio
async def test_service_complete_task_flow():
    """Service 直接调用：任务完成标记流程"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        async with get_test_session() as db:
            user = User(phone="13800001952", password_hash=hash_password("pass1234"))
            db.add(user)
            await db.flush()

            record = DiagnosisRecord(
                user_id=user.id,
                target_position="前端开发工程师",
                target_company_tier="中厂",
                overall_score=70,
            )
            db.add(record)
            await db.flush()

            detail = DiagnosisDetail(
                record_id=record.id,
                dimension="coding",
                sub_dimension="JavaScript",
                user_score=6,
                target_score=7,
                gap=1,
                is_changable=True,
            )
            db.add(detail)
            await db.commit()

            service = LearningPathService(db)
            paths = await service.generate_path(user.id, record.id)
            main_path = paths[0]
            assert len(main_path["tasks"]) > 0

            # 标记第一个任务完成
            task = main_path["tasks"][0]
            assert task["is_completed"] is False

            ok = await service.complete_task(user.id, main_path["id"], task["id"])
            assert ok is True

            # 确认状态
            path_detail = await service.get_path(user.id, main_path["id"])
            completed_tasks = [t for t in path_detail["tasks"] if t["id"] == task["id"]]
            assert completed_tasks[0]["is_completed"] is True

            # 重复标记也成功
            ok2 = await service.complete_task(user.id, main_path["id"], task["id"])
            assert ok2 is True


@pytest.mark.asyncio
async def test_service_complete_task_wrong_user():
    """不能标记其他用户的任务"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        async with get_test_session() as db:
            user_a = User(phone="13800001953", password_hash=hash_password("pass1234"))
            user_b = User(phone="13800001954", password_hash=hash_password("pass1234"))
            db.add_all([user_a, user_b])
            await db.flush()

            record = DiagnosisRecord(
                user_id=user_a.id,
                target_position="算法工程师",
                target_company_tier="大厂",
                overall_score=50,
            )
            db.add(record)
            await db.flush()

            detail = DiagnosisDetail(
                record_id=record.id,
                dimension="coding",
                sub_dimension="Python",
                user_score=4,
                target_score=8,
                gap=4,
                is_changable=True,
            )
            db.add(detail)
            await db.commit()

            service = LearningPathService(db)
            paths = await service.generate_path(user_a.id, record.id)
            task = paths[0]["tasks"][0]

            # 用户 B 尝试标记用户 A 的任务
            ok = await service.complete_task(user_b.id, paths[0]["id"], task["id"])
            assert ok is False


@pytest.mark.asyncio
async def test_service_delete_path_success():
    """Service 直接调用：正常删除路径"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        async with get_test_session() as db:
            user = User(phone="13800001961", password_hash=hash_password("pass1234"))
            db.add(user)
            await db.flush()

            record = DiagnosisRecord(
                user_id=user.id,
                target_position="算法工程师",
                target_company_tier="大厂",
                overall_score=50,
            )
            db.add(record)
            await db.flush()

            detail = DiagnosisDetail(
                record_id=record.id,
                dimension="coding",
                sub_dimension="Python",
                user_score=4,
                target_score=8,
                gap=4,
                is_changable=True,
            )
            db.add(detail)
            await db.commit()

            service = LearningPathService(db)
            paths = await service.generate_path(user.id, record.id)
            path_id = paths[0]["id"]

            # 删除路径
            ok = await service.delete_path(user.id, path_id)
            assert ok is True

            # 再次查询该路径，返回 None
            path = await service.get_path(user.id, path_id)
            assert path is None

            # 重复删除返回 False
            ok2 = await service.delete_path(user.id, path_id)
            assert ok2 is False


@pytest.mark.asyncio
async def test_service_delete_path_wrong_user():
    """Service 直接调用：不能删除其他用户的路径"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        async with get_test_session() as db:
            user_a = User(phone="13800001962", password_hash=hash_password("pass1234"))
            user_b = User(phone="13800001963", password_hash=hash_password("pass1234"))
            db.add_all([user_a, user_b])
            await db.flush()

            record = DiagnosisRecord(
                user_id=user_a.id,
                target_position="前端开发工程师",
                target_company_tier="中厂",
                overall_score=60,
            )
            db.add(record)
            await db.flush()

            detail = DiagnosisDetail(
                record_id=record.id,
                dimension="coding",
                sub_dimension="JavaScript",
                user_score=5,
                target_score=7,
                gap=2,
                is_changable=True,
            )
            db.add(detail)
            await db.commit()

            service = LearningPathService(db)
            paths = await service.generate_path(user_a.id, record.id)
            path_id = paths[0]["id"]

            # 用户 B 尝试删除用户 A 的路径
            ok = await service.delete_path(user_b.id, path_id)
            assert ok is False

            # 用户 A 仍然可以访问该路径
            path = await service.get_path(user_a.id, path_id)
            assert path is not None


@pytest.mark.asyncio
async def test_service_generate_overwrites_old_paths():
    """Service 直接调用：重新生成路径时旧同类型路径被停用"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_PATH_RESULT)):
        async with get_test_session() as db:
            user = User(phone="13800001964", password_hash=hash_password("pass1234"))
            db.add(user)
            await db.flush()

            record = DiagnosisRecord(
                user_id=user.id,
                target_position="后端开发工程师",
                target_company_tier="大厂",
                overall_score=62,
            )
            db.add(record)
            await db.flush()

            detail = DiagnosisDetail(
                record_id=record.id,
                dimension="coding",
                sub_dimension="算法",
                user_score=5,
                target_score=8,
                gap=3,
                is_changable=True,
            )
            db.add(detail)
            await db.commit()

            service = LearningPathService(db)

            # 第一次生成
            paths1 = await service.generate_path(user.id, record.id)
            old_main_id = paths1[0]["id"]
            old_alt_ids = [p["id"] for p in paths1 if p["path_type"] == "alternative"]

            # 第二次生成（同一用户，新的诊断）
            record2 = DiagnosisRecord(
                user_id=user.id,
                target_position="前端开发工程师",
                target_company_tier="中厂",
                overall_score=55,
            )
            db.add(record2)
            await db.flush()

            detail2 = DiagnosisDetail(
                record_id=record2.id,
                dimension="coding",
                sub_dimension="JavaScript",
                user_score=4,
                target_score=7,
                gap=3,
                is_changable=True,
            )
            db.add(detail2)
            await db.commit()

            paths2 = await service.generate_path(user.id, record2.id)
            new_main_id = paths2[0]["id"]
            new_alt_ids = [p["id"] for p in paths2 if p["path_type"] == "alternative"]

            # 新旧路径 ID 不同
            assert new_main_id != old_main_id
            for old_id in old_alt_ids:
                assert old_id not in new_alt_ids

            # 列表查询只返回新的活跃路径
            active_paths = await service.list_paths(user.id)
            assert len(active_paths) == 3
            active_ids = [p["id"] for p in active_paths]
            assert old_main_id not in active_ids
            assert new_main_id in active_ids


@pytest.mark.asyncio
async def test_service_list_resources_empty():
    """空资源库返回空列表"""
    async with get_test_session() as db:
        service = LearningPathService(db)
        result = await service.list_resources()
    assert result == []


@pytest.mark.asyncio
async def test_service_list_resources_with_filters():
    """资源过滤功能"""
    async with get_test_session() as db:
        # 插入测试资源
        r1 = LearningResource(direction="后端", topic="Go", title="Go语言实战",
                              resource_type="书籍", is_active=True)
        r2 = LearningResource(direction="前端", topic="React", title="React入门",
                              resource_type="课程", is_active=True)
        r3 = LearningResource(direction="后端", topic="Go", title="Go高级编程",
                              resource_type="文档", is_active=False)
        db.add_all([r1, r2, r3])
        await db.commit()

        service = LearningPathService(db)

        # 全量查询
        all_res = await service.list_resources()
        assert len(all_res) == 2  # 排除 is_active=False

        # 按方向
        backend = await service.list_resources(direction="后端")
        assert len(backend) == 1
        assert backend[0]["direction"] == "后端"

        # 按主题
        go_res = await service.list_resources(topic="Go")
        assert len(go_res) == 1
        assert go_res[0]["title"] == "Go语言实战"


@pytest.mark.asyncio
async def test_service_recommend_resources():
    """AI 推荐资源"""
    with patch("app.services.learning_path_service.get_llm",
               return_value=_make_mock_llm(MOCK_AI_RECOMMEND_RESULT)):
        async with get_test_session() as db:
            user = User(phone="13800001955", password_hash=hash_password("pass1234"))
            db.add(user)
            await db.flush()

            record = DiagnosisRecord(
                user_id=user.id,
                target_position="后端开发工程师",
                target_company_tier="大厂",
                overall_score=55,
            )
            db.add(record)
            await db.flush()

            detail = DiagnosisDetail(
                record_id=record.id,
                dimension="coding",
                sub_dimension="算法",
                user_score=3,
                target_score=8,
                gap=5,
                is_changable=True,
            )
            db.add(detail)

            # 插入资源
            for i in range(5):
                db.add(LearningResource(
                    direction="后端" if i % 2 == 0 else "前端",
                    topic=f"Topic{i}",
                    title=f"资源标题{i}",
                    resource_type="文档",
                    is_active=True,
                ))
            await db.commit()

            service = LearningPathService(db)
            result = await service.recommend_resources(user.id)
            assert len(result) <= 10


@pytest.mark.asyncio
async def test_service_exception():
    """测试 ServiceException"""
    exc = ServiceException(40001, "测试错误")
    assert exc.code == 40001
    assert exc.message == "测试错误"


@pytest.mark.asyncio
async def test_learning_path_model_relationships():
    """测试数据模型：路径-任务关联"""
    async with get_test_session() as db:
        user = User(phone="13800001956", password_hash=hash_password("pass1234"))
        db.add(user)
        await db.flush()

        path = LearningPath(
            user_id=user.id,
            path_type="alternative",
            title="备选路径",
            total_weeks=2,
        )
        db.add(path)
        await db.flush()

        t1 = PathTask(path_id=path.id, week_number=1, order_in_week=1,
                      title="任务1", description="描述1")
        t2 = PathTask(path_id=path.id, week_number=1, order_in_week=2,
                      title="任务2", description="描述2")
        db.add_all([t1, t2])
        await db.commit()

        # 验证关联加载
        result = await db.execute(
            select(LearningPath).where(LearningPath.id == path.id)
        )
        loaded = result.scalar_one()
        await db.refresh(loaded, ["tasks"])
        assert len(loaded.tasks) == 2
        assert loaded.tasks[0].title == "任务1"
        assert loaded.tasks[1].title == "任务2"
