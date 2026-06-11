"""面试答题训练接口：框架评估、表达评分"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.interview import MockAnswerEvaluateRequest, QuestionGenerateRequest
from app.services.mock_answer_service import MockAnswerService

router = APIRouter(prefix="/mock-answer", tags=["面试答题训练"])


# ------------------------------------------------------------------
# 公开接口（无需认证）
# ------------------------------------------------------------------
@router.get("/frameworks", response_model=ApiResponse)
async def list_frameworks(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取答题框架列表"""
    items = await MockAnswerService(db).list_frameworks()
    return ApiResponse.ok(data=items)


# ------------------------------------------------------------------
# 需认证的用户接口
# ------------------------------------------------------------------
@router.post("/evaluate", response_model=ApiResponse)
async def evaluate_answer(
    req: MockAnswerEvaluateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """AI 评估回答的框架完整度"""
    try:
        result = await MockAnswerService(db).evaluate(
            current_user.id, req.question, req.framework, req.answer
        )
        return ApiResponse.ok(data=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/generate-question", response_model=ApiResponse)
async def generate_question(
    req: QuestionGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """AI 根据框架和用户要求生成面试题"""
    try:
        result = await MockAnswerService(db).generate_question(
            req.framework, req.requirements
        )
        return ApiResponse.ok(data=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/history", response_model=ApiResponse)
async def history(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取历史模拟答题记录"""
    items = await MockAnswerService(db).history(current_user.id)
    return ApiResponse.ok(data=items)


@router.get("/growth-curve", response_model=ApiResponse)
async def growth_curve(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取表达完整度成长曲线"""
    data = await MockAnswerService(db).growth_curve(current_user.id)
    return ApiResponse.ok(data=data)

