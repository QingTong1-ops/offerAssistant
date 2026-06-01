"""面试答题训练接口：框架评估、表达评分"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.services.mock_answer_service import MockAnswerService

router = APIRouter(prefix="/mock-answer", tags=["面试答题训练"])


class EvaluateRequest(BaseModel):
    question: str
    framework: str
    answer: str


@router.get("/frameworks")
async def list_frameworks(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取答题框架列表"""
    service = MockAnswerService(db)
    return await service.list_frameworks()


@router.post("/evaluate")
async def evaluate_answer(
    req: EvaluateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """AI评估回答的框架完整度"""
    service = MockAnswerService(db)
    try:
        result = await service.evaluate(
            current_user.id, req.question, req.framework, req.answer
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/history")
async def history(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取历史模拟答题记录"""
    service = MockAnswerService(db)
    return await service.history(current_user.id)


@router.get("/growth-curve")
async def growth_curve(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """获取成长曲线"""
    service = MockAnswerService(db)
    return await service.growth_curve(current_user.id)