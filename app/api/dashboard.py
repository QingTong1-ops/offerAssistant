"""数据看板接口：成长曲线、训练统计、路径进度"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["数据看板"])


@router.get("/growth-curve")
async def growth_curve(
    metric_type: str | None = Query(None, description="tech_basic / interview_express / resume_score"),
    days: int = Query(90, ge=1, le=365, description="查询天数"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = DashboardService(db)
    data = await svc.growth_curve(current_user.id, metric_type, days)
    return ApiResponse.ok(data=[item.model_dump() for item in data])


@router.get("/training-stats")
async def training_stats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = DashboardService(db)
    data = await svc.training_stats(current_user.id)
    return ApiResponse.ok(data=data.model_dump())


@router.get("/path-progress")
async def path_progress(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    svc = DashboardService(db)
    data = await svc.path_progress(current_user.id)
    return ApiResponse.ok(data=data.model_dump())
