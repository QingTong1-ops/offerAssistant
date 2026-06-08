"""用户反馈接口：提交反馈、查看历史；管理员处理反馈"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user, get_current_admin
from app.models.user import User
from app.models.admin import Admin
from app.schemas.common import ApiResponse
from app.services.feedback_service import FeedbackService

router = APIRouter(prefix="/feedback", tags=["用户反馈"])

admin_router = APIRouter(prefix="/admin/feedback", tags=["管理-反馈"])


# ═══════════════════════════════════════════
# 用户端
# ═══════════════════════════════════════════

@router.post("", response_model=ApiResponse)
async def create_feedback(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """提交反馈（待实现）"""
    # TODO: 实现反馈创建逻辑
    return ApiResponse.ok(data=None, message="功能开发中")


@router.get("", response_model=ApiResponse)
async def list_my_feedbacks(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    feedback_type: str | None = Query(None, alias="type"),
    status: str | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """我的反馈列表（待实现）"""
    # TODO: 实现用户反馈列表
    return ApiResponse.ok(data={"items": [], "total": 0, "page": page, "size": size})


@router.get("/{feedback_id}", response_model=ApiResponse)
async def get_feedback(
    feedback_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """反馈详情（待实现）"""
    # TODO: 实现反馈详情
    raise HTTPException(status_code=404, detail="功能开发中")


# ═══════════════════════════════════════════
# 管理端
# ═══════════════════════════════════════════

@admin_router.get("", response_model=ApiResponse)
async def admin_list_feedbacks(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    feedback_type: str | None = Query(None, alias="type"),
    status: str | None = Query(None),
    keyword: str | None = Query(None),
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """全部反馈列表（待实现）"""
    # TODO: 实现管理员反馈列表
    return ApiResponse.ok(data={"items": [], "total": 0, "page": page, "size": size})


@admin_router.get("/{feedback_id}", response_model=ApiResponse)
async def admin_get_feedback(
    feedback_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """反馈详情（待实现）"""
    # TODO: 实现管理员查看反馈详情
    raise HTTPException(status_code=404, detail="功能开发中")


@admin_router.put("/{feedback_id}/status", response_model=ApiResponse)
async def update_feedback_status(
    feedback_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """更新反馈状态（待实现）"""
    # TODO: 实现状态更新
    return ApiResponse.ok(message="功能开发中")


@admin_router.put("/{feedback_id}/reply", response_model=ApiResponse)
async def reply_feedback(
    feedback_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """回复反馈（待实现）"""
    # TODO: 实现管理员回复
    return ApiResponse.ok(message="功能开发中")


@admin_router.get("/stats/summary", response_model=ApiResponse)
async def feedback_stats(
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """反馈统计（待实现）"""
    # TODO: 实现反馈统计
    return ApiResponse.ok(data={"total": 0, "pending": 0, "reviewing": 0, "resolved": 0, "declined": 0, "by_type": {}})
