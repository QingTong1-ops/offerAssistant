"""题库练习模块单元测试"""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.models.admin import Admin
from app.models.question import Question
from app.security import create_access_token, hash_password
from app.services.auth_service import _fallback_store
from tests.conftest import TestAsyncSessionLocal

# ── URL ────────────────────────────────────────────────────────
QUESTIONS_URL = "/api/questions"
WRONG_URL = "/api/questions/wrong"
ADMIN_QUESTIONS_URL = "/api/admin/questions"

TEST_EMAIL = "test201@test.com"
TEST_PASSWORD = "pass1234"
ADMIN_USERNAME = "test_q_admin"
ADMIN_PASSWORD = "admin123"


# ── helpers ────────────────────────────────────────────────────
async def _register_and_login(
    client: AsyncClient, email: str, password: str
) -> str:
    """注册用户并登录，返回 access_token"""
    await client.post(
        "/api/auth/send-code",
        json={"account": email, "code_type": "register"},
    )
    code = _fallback_store[email][0]
    await client.post("/api/auth/register", json={
        "register_type": "email",
        "account": email,
        "password": password,
        "code": code,
    })
    resp = await client.post(
        "/api/auth/login",
        json={"account": email, "password": password},
    )
    return resp.json()["data"]["access_token"]


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _ensure_admin() -> str:
    """在测试库中创建管理员并返回 access_token"""
    async with TestAsyncSessionLocal() as db:
        result = await db.execute(
            select(Admin).where(Admin.username == ADMIN_USERNAME)
        )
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


async def _seed_choice_question() -> int:
    """在测试库中创建一道选择题并返回 ID"""
    async with TestAsyncSessionLocal() as db:
        q = Question(
            direction="后端",
            category="Java 基础",
            question_type="choice",
            difficulty="easy",
            title="Java 中 String 是不可变的吗？",
            options='["A. 是", "B. 否"]',
            answer="A",
            score=10,
            dimension="computer_basic",
            is_active=True,
        )
        db.add(q)
        await db.commit()
        await db.refresh(q)
        return q.id


async def _seed_practice_question() -> int:
    """在测试库中创建一道实操题并返回 ID"""
    async with TestAsyncSessionLocal() as db:
        q = Question(
            direction="后端",
            category="系统设计",
            question_type="practice",
            difficulty="medium",
            title="请简述 Redis 缓存穿透的解决方案",
            options=None,
            answer="布隆过滤器 + 缓存空值 + 参数校验",
            score=20,
            dimension="architecture",
            is_active=True,
        )
        db.add(q)
        await db.commit()
        await db.refresh(q)
        return q.id


# ═══════════════════════════════════════════════════════════════
# GET /api/questions  —  题库列表
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_list_questions_empty(client: AsyncClient):
    """空题库返回空列表"""
    token = await _register_and_login(client, TEST_EMAIL, TEST_PASSWORD)
    resp = await client.get(QUESTIONS_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_list_questions_no_auth(client: AsyncClient):
    """未登录查题库应返回 403"""
    resp = await client.get(QUESTIONS_URL)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_questions_with_data(client: AsyncClient):
    """题库有数据时返回列表"""
    await _seed_choice_question()
    token = await _register_and_login(
        client, "test202@test.com", TEST_PASSWORD,
    )
    resp = await client.get(QUESTIONS_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert isinstance(data["data"], list)


@pytest.mark.asyncio
async def test_list_questions_filter_by_direction(client: AsyncClient):
    """按方向筛选题目"""
    await _seed_choice_question()
    token = await _register_and_login(
        client, "test203@test.com", TEST_PASSWORD,
    )
    resp = await client.get(
        f"{QUESTIONS_URL}?direction=后端",
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    for item in data["data"]:
        assert item["direction"] == "后端"


@pytest.mark.asyncio
async def test_list_questions_filter_by_category(client: AsyncClient):
    """按分类筛选题目"""
    await _seed_choice_question()
    token = await _register_and_login(
        client, "test204@test.com", TEST_PASSWORD,
    )
    resp = await client.get(
        f"{QUESTIONS_URL}?category=Java 基础",
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0


@pytest.mark.asyncio
async def test_list_questions_filter_by_difficulty(client: AsyncClient):
    """按难度筛选题目"""
    await _seed_choice_question()
    token = await _register_and_login(
        client, "test205@test.com", TEST_PASSWORD,
    )
    resp = await client.get(
        f"{QUESTIONS_URL}?difficulty=easy",
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0


@pytest.mark.asyncio
async def test_list_questions_pagination(client: AsyncClient):
    """分页参数正常"""
    await _seed_choice_question()
    token = await _register_and_login(
        client, "test206@test.com", TEST_PASSWORD,
    )
    resp = await client.get(
        f"{QUESTIONS_URL}?page=1&size=10",
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert len(data["data"]) <= 10


@pytest.mark.asyncio
async def test_list_questions_negative_page(client: AsyncClient):
    """page < 1 应返回 422"""
    token = await _register_and_login(
        client, "test207@test.com", TEST_PASSWORD,
    )
    resp = await client.get(
        f"{QUESTIONS_URL}?page=0",
        headers=_auth_header(token),
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_list_questions_size_exceed(client: AsyncClient):
    """size > 100 应返回 422"""
    token = await _register_and_login(
        client, "test208@test.com", TEST_PASSWORD,
    )
    resp = await client.get(
        f"{QUESTIONS_URL}?size=101",
        headers=_auth_header(token),
    )
    assert resp.status_code == 422


# ═══════════════════════════════════════════════════════════════
# GET /api/questions/{id}  —  题目详情
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_get_question_success(client: AsyncClient):
    """获取题目详情（不含答案）"""
    qid = await _seed_choice_question()
    token = await _register_and_login(
        client, "test209@test.com", TEST_PASSWORD,
    )
    resp = await client.get(
        f"{QUESTIONS_URL}/{qid}", headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["id"] == qid
    assert "answer" not in data["data"]  # 详情不含答案字段


@pytest.mark.asyncio
async def test_get_question_not_found(client: AsyncClient):
    """题目不存在应返回 404"""
    token = await _register_and_login(
        client, "test210@test.com", TEST_PASSWORD,
    )
    resp = await client.get(
        f"{QUESTIONS_URL}/99999", headers=_auth_header(token),
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_question_no_auth(client: AsyncClient):
    """未登录查题目详情应返回 403"""
    resp = await client.get(f"{QUESTIONS_URL}/1")
    assert resp.status_code == 403


# ═══════════════════════════════════════════════════════════════
# POST /api/questions/{id}/answer  —  提交答案
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_submit_answer_choice_correct(client: AsyncClient):
    """选择题回答正确"""
    qid = await _seed_choice_question()
    token = await _register_and_login(
        client, "test211@test.com", TEST_PASSWORD,
    )
    resp = await client.post(
        f"{QUESTIONS_URL}/{qid}/answer",
        json={"answer": "A"},
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["is_correct"] is True
    assert data["data"]["score_earned"] == 10
    assert "explanation" in data["data"]


@pytest.mark.asyncio
async def test_submit_answer_choice_incorrect(client: AsyncClient):
    """选择题回答错误"""
    qid = await _seed_choice_question()
    token = await _register_and_login(
        client, "test212@test.com", TEST_PASSWORD,
    )
    resp = await client.post(
        f"{QUESTIONS_URL}/{qid}/answer",
        json={"answer": "B"},
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["is_correct"] is False
    assert data["data"]["score_earned"] == 0


@pytest.mark.asyncio
async def test_submit_answer_not_found(client: AsyncClient):
    """题目不存在应返回 400"""
    token = await _register_and_login(
        client, "test213@test.com", TEST_PASSWORD,
    )
    resp = await client.post(
        f"{QUESTIONS_URL}/99999/answer",
        json={"answer": "A"},
        headers=_auth_header(token),
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_submit_answer_no_auth(client: AsyncClient):
    """未登录提交答案应返回 403"""
    resp = await client.post(
        f"{QUESTIONS_URL}/1/answer", json={"answer": "A"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_submit_answer_practice_skip_ai(client: AsyncClient):
    """实操题提交 —— 无法连接 LLM 时走兜底逻辑（score_earned=0）"""
    qid = await _seed_practice_question()
    token = await _register_and_login(
        client, "test214@test.com", TEST_PASSWORD,
    )
    resp = await client.post(
        f"{QUESTIONS_URL}/{qid}/answer",
        json={"answer": "用布隆过滤器就行"},
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert "is_correct" in data["data"]
    assert "score_earned" in data["data"]


@pytest.mark.asyncio
async def test_submit_answer_empty(client: AsyncClient):
    """提交空答案"""
    qid = await _seed_choice_question()
    token = await _register_and_login(
        client, "test215@test.com", TEST_PASSWORD,
    )
    resp = await client.post(
        f"{QUESTIONS_URL}/{qid}/answer",
        json={"answer": ""},
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["is_correct"] is False


# ═══════════════════════════════════════════════════════════════
# GET /api/questions/wrong  —  错题本
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_wrong_list_empty(client: AsyncClient):
    """新用户错题本为空"""
    token = await _register_and_login(
        client, "test216@test.com", TEST_PASSWORD,
    )
    resp = await client.get(WRONG_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert data["data"] == []


@pytest.mark.asyncio
async def test_wrong_list_has_wrong(client: AsyncClient):
    """答错后错题本有记录"""
    qid = await _seed_choice_question()
    token = await _register_and_login(
        client, "test217@test.com", TEST_PASSWORD,
    )
    # 先答错
    await client.post(
        f"{QUESTIONS_URL}/{qid}/answer",
        json={"answer": "B"},
        headers=_auth_header(token),
    )
    resp = await client.get(WRONG_URL, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert len(data["data"]) >= 1
    item = data["data"][0]
    assert item["question_id"] == qid
    assert item["is_mastered"] is False


@pytest.mark.asyncio
async def test_wrong_list_no_auth(client: AsyncClient):
    """未登录查错题本应返回 403"""
    resp = await client.get(WRONG_URL)
    assert resp.status_code == 403


# ═══════════════════════════════════════════════════════════════
# POST /api/questions/wrong/{wrong_id}/retry  —  重做错题
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_retry_wrong_correct(client: AsyncClient):
    """重做错题正确 → 标记已掌握"""
    qid = await _seed_choice_question()
    token = await _register_and_login(
        client, "test218@test.com", TEST_PASSWORD,
    )
    # 先答错
    await client.post(
        f"{QUESTIONS_URL}/{qid}/answer",
        json={"answer": "B"},
        headers=_auth_header(token),
    )
    # 获取错题 id
    wrong_resp = await client.get(WRONG_URL, headers=_auth_header(token))
    wrong_id = wrong_resp.json()["data"][0]["id"]

    # 重做答对
    resp = await client.post(
        f"{WRONG_URL}/{wrong_id}/retry",
        json={"answer": "A"},
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["is_correct"] is True

    # 错题本应该不再显示该题
    after_resp = await client.get(WRONG_URL, headers=_auth_header(token))
    assert after_resp.json()["data"] == []


@pytest.mark.asyncio
async def test_retry_wrong_not_found(client: AsyncClient):
    """重做不存在的错题应返回 400"""
    token = await _register_and_login(
        client, "test219@test.com", TEST_PASSWORD,
    )
    resp = await client.post(
        f"{WRONG_URL}/99999/retry",
        json={"answer": "A"},
        headers=_auth_header(token),
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_retry_wrong_no_auth(client: AsyncClient):
    """未登录重做错题应返回 403"""
    resp = await client.post(
        f"{WRONG_URL}/1/retry", json={"answer": "A"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_retry_wrong_other_user(client: AsyncClient):
    """用户 A 不能重做用户 B 的错题（应返回 400）"""
    qid = await _seed_choice_question()
    # 用户 A 答错
    token_a = await _register_and_login(
        client, "test220@test.com", TEST_PASSWORD,
    )
    await client.post(
        f"{QUESTIONS_URL}/{qid}/answer",
        json={"answer": "B"},
        headers=_auth_header(token_a),
    )
    wrong_resp = await client.get(WRONG_URL, headers=_auth_header(token_a))
    wrong_id = wrong_resp.json()["data"][0]["id"]

    # 用户 B 尝试重做用户 A 的错题
    token_b = await _register_and_login(
        client, "test221@test.com", TEST_PASSWORD,
    )
    resp = await client.post(
        f"{WRONG_URL}/{wrong_id}/retry",
        json={"answer": "A"},
        headers=_auth_header(token_b),
    )
    assert resp.status_code == 400


# ═══════════════════════════════════════════════════════════════
# POST /api/admin/questions  —  创建题目（管理员）
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_admin_create_choice(client: AsyncClient):
    """管理员创建选择题成功"""
    token = await _ensure_admin()
    resp = await client.post(ADMIN_QUESTIONS_URL, json={
        "direction": "后端",
        "category": "计算机基础",
        "question_type": "choice",
        "difficulty": "medium",
        "title": "测试选择题",
        "options": '["A. 选项1", "B. 选项2"]',
        "answer": "A",
        "score": 10,
        "dimension": "computer_basic",
    }, headers=_auth_header(token))
    data = resp.json()
    assert data["code"] == 0
    assert data["data"]["id"] is not None
    assert data["message"] == "题目创建成功"


@pytest.mark.asyncio
async def test_admin_create_practice(client: AsyncClient):
    """管理员创建实操题成功"""
    token = await _ensure_admin()
    resp = await client.post(ADMIN_QUESTIONS_URL, json={
        "direction": "算法",
        "category": "算法设计",
        "question_type": "practice",
        "difficulty": "hard",
        "title": "实现一个 LRU 缓存",
        "options": None,
        "answer": "哈希表 + 双向链表",
        "score": 30,
        "dimension": "coding",
    }, headers=_auth_header(token))
    assert resp.json()["code"] == 0


@pytest.mark.asyncio
async def test_admin_create_missing_answer(client: AsyncClient):
    """创建题目缺少 answer 应返回 422"""
    token = await _ensure_admin()
    resp = await client.post(ADMIN_QUESTIONS_URL, json={
        "direction": "后端",
        "category": "测试",
        "question_type": "choice",
        "difficulty": "easy",
        "title": "无答案的题",
        "options": '["A", "B"]',
        "score": 10,
    }, headers=_auth_header(token))
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_admin_create_no_auth(client: AsyncClient):
    """普通用户不能创建题目"""
    resp = await client.post(ADMIN_QUESTIONS_URL, json={
        "direction": "后端",
        "category": "测试",
        "question_type": "choice",
        "difficulty": "easy",
        "title": "测试",
        "answer": "A",
    })
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_admin_create_user_token(client: AsyncClient):
    """普通用户 token 不能创建题目（返回 401）"""
    token = await _register_and_login(
        client, "test222@test.com", TEST_PASSWORD,
    )
    resp = await client.post(ADMIN_QUESTIONS_URL, json={
        "direction": "后端",
        "category": "测试",
        "question_type": "choice",
        "difficulty": "easy",
        "title": "测试",
        "answer": "A",
    }, headers=_auth_header(token))
    assert resp.status_code == 401


# ═══════════════════════════════════════════════════════════════
# PUT /api/admin/questions/{id}  —  更新题目（管理员）
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_admin_update_success(client: AsyncClient):
    """管理员更新题目成功"""
    qid = await _seed_choice_question()
    token = await _ensure_admin()
    resp = await client.put(
        f"{ADMIN_QUESTIONS_URL}/{qid}",
        json={"title": "更新后的标题", "score": 15},
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0


@pytest.mark.asyncio
async def test_admin_update_not_found(client: AsyncClient):
    """更新不存在的题目应返回 404"""
    token = await _ensure_admin()
    resp = await client.put(
        f"{ADMIN_QUESTIONS_URL}/99999",
        json={"title": "不存在"},
        headers=_auth_header(token),
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_admin_update_no_auth(client: AsyncClient):
    """普通用户不能更新题目"""
    resp = await client.put(
        f"{ADMIN_QUESTIONS_URL}/1", json={"title": "hack"},
    )
    assert resp.status_code == 403


# ═══════════════════════════════════════════════════════════════
# DELETE /api/admin/questions/{id}  —  删除题目（管理员）
# ═══════════════════════════════════════════════════════════════
@pytest.mark.asyncio
async def test_admin_delete_success(client: AsyncClient):
    """管理员软删除题目成功"""
    qid = await _seed_choice_question()
    token = await _ensure_admin()
    resp = await client.delete(
        f"{ADMIN_QUESTIONS_URL}/{qid}",
        headers=_auth_header(token),
    )
    data = resp.json()
    assert data["code"] == 0
    assert data["message"] == "题目已删除"

    # 删除后普通用户查不到
    user_token = await _register_and_login(
        client, "test223@test.com", TEST_PASSWORD,
    )
    detail_resp = await client.get(
        f"{QUESTIONS_URL}/{qid}", headers=_auth_header(user_token),
    )
    assert detail_resp.status_code == 404


@pytest.mark.asyncio
async def test_admin_delete_not_found(client: AsyncClient):
    """删除不存在的题目应返回 404"""
    token = await _ensure_admin()
    resp = await client.delete(
        f"{ADMIN_QUESTIONS_URL}/99999",
        headers=_auth_header(token),
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_admin_delete_no_auth(client: AsyncClient):
    """普通用户不能删除题目"""
    resp = await client.delete(f"{ADMIN_QUESTIONS_URL}/1")
    assert resp.status_code == 403
