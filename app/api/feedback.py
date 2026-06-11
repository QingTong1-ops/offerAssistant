"""用户反馈接口：提交反馈、查看历史；管理员处理反馈"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user, get_current_admin
from app.models.user import User
from app.models.admin import Admin
from app.schemas.common import ApiResponse
from app.schemas.feedback import FeedbackCreateRequest, FeedbackStatusRequest, FeedbackReplyRequest
from app.services.feedback_service import FeedbackService

router = APIRouter(prefix="/feedback", tags=["用户反馈"])

admin_router = APIRouter(prefix="/admin/feedback", tags=["管理-反馈"])


# ═══════════════════════════════════════════
# 用户端
# ═══════════════════════════════════════════

@router.post("", response_model=ApiResponse)
async def create_feedback(
    req: FeedbackCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """提交反馈"""
    service = FeedbackService(db)
    try:
        result = await service.create_feedback(current_user.id, req)
        return ApiResponse.ok(data=result, message="反馈提交成功")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=ApiResponse)
async def list_my_feedbacks(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    feedback_type: str | None = Query(None, alias="type"),
    status: str | None = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """我的反馈列表"""
    service = FeedbackService(db)
    items, total = await service.list_user_feedbacks(
        current_user.id, page, size, feedback_type, status
    )
    return ApiResponse.ok(data={
        "items": items,
        "total": total,
        "page": page,
        "size": size,
    })


@router.get("/{feedback_id}", response_model=ApiResponse)
async def get_feedback(
    feedback_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """反馈详情"""
    service = FeedbackService(db)
    feedback = await service.get_feedback(feedback_id, current_user.id)
    if not feedback:
        raise HTTPException(status_code=404, detail="反馈不存在或无权查看")
    return ApiResponse.ok(data=feedback)


@router.delete("/{feedback_id}", response_model=ApiResponse)
async def delete_feedback(
    feedback_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除自己的反馈"""
    service = FeedbackService(db)
    try:
        await service.delete_feedback(feedback_id, current_user.id)
        return ApiResponse.ok(message="反馈已删除")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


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
    """全部反馈列表（管理员）"""
    service = FeedbackService(db)
    items, total = await service.list_all_feedbacks(
        page, size, feedback_type, status, keyword
    )
    return ApiResponse.ok(data={
        "items": items,
        "total": total,
        "page": page,
        "size": size,
    })


@admin_router.get("/{feedback_id}", response_model=ApiResponse)
async def admin_get_feedback(
    feedback_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """反馈详情（管理员）"""
    service = FeedbackService(db)
    feedback = await service.get_feedback_for_admin(feedback_id)
    if not feedback:
        raise HTTPException(status_code=404, detail="反馈不存在")
    return ApiResponse.ok(data=feedback)


@admin_router.put("/{feedback_id}/status", response_model=ApiResponse)
async def update_feedback_status(
    feedback_id: int,
    req: FeedbackStatusRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """更新反馈状态"""
    service = FeedbackService(db)
    try:
        result = await service.update_status(feedback_id, req.status)
        return ApiResponse.ok(data=result, message="状态更新成功")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.put("/{feedback_id}/reply", response_model=ApiResponse)
async def reply_feedback(
    feedback_id: int,
    req: FeedbackReplyRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """回复反馈"""
    service = FeedbackService(db)
    try:
        result = await service.reply_feedback(feedback_id, current_admin.id, req.reply)
        return ApiResponse.ok(data=result, message="回复成功")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.get("/stats/summary", response_model=ApiResponse)
async def feedback_stats(
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """反馈统计"""
    service = FeedbackService(db)
    result = await service.get_stats()
    return ApiResponse.ok(data=result)
