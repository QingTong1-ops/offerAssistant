"""数据看板接口：成长曲线、训练统计、路径进度"""

from fastapi import APIRouter

router = APIRouter(prefix="/dashboard", tags=["数据看板"])


@router.get("/growth-curve")
async def growth_curve():
    ...


@router.get("/training-stats")
async def training_stats():
    ...


@router.get("/path-progress")
async def path_progress():
    ...
