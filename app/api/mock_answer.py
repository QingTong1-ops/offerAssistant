"""面试答题训练接口：框架评估、表达评分"""

from fastapi import APIRouter

router = APIRouter(prefix="/mock-answer", tags=["面试答题训练"])


@router.get("/frameworks")
async def list_frameworks():
    ...


@router.post("/evaluate")
async def evaluate_answer():
    ...


@router.get("/history")
async def history():
    ...


@router.get("/growth-curve")
async def growth_curve():
    ...
