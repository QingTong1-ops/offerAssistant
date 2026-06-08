"""社区接口：帖子、评论、点赞、分类"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user, get_current_admin
from app.models.user import User
from app.models.admin import Admin
from app.schemas.common import ApiResponse
from app.services.community_service import CommunityService

router = APIRouter(prefix="/community", tags=["社区"])

admin_router = APIRouter(prefix="/admin/community", tags=["管理-社区"])


# ═══════════════════════════════════════════
# 分类
# ═══════════════════════════════════════════

@router.get("/categories", response_model=ApiResponse)
async def list_categories(
    db: AsyncSession = Depends(get_db),
):
    """所有分类（待实现）"""
    # TODO: 实现分类列表
    return ApiResponse.ok(data=[])


# ═══════════════════════════════════════════
# 帖子
# ═══════════════════════════════════════════

@router.post("/posts", response_model=ApiResponse)
async def create_post(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """发帖（待实现）"""
    # TODO: 实现发帖逻辑
    return ApiResponse.ok(data=None, message="功能开发中")


@router.get("/posts", response_model=ApiResponse)
async def list_posts(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    category_id: int | None = Query(None),
    sort: str = Query("latest", pattern="^(latest|hot)$"),
    keyword: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """帖子列表（待实现）"""
    # TODO: 实现帖子列表（支持分类、排序、搜索）
    return ApiResponse.ok(data={"items": [], "total": 0, "page": page, "size": size})


@router.get("/posts/{post_id}", response_model=ApiResponse)
async def get_post_detail(
    post_id: int,
    db: AsyncSession = Depends(get_db),
):
    """帖子详情（待实现）"""
    # TODO: 实现帖子详情
    raise HTTPException(status_code=404, detail="功能开发中")


@router.put("/posts/{post_id}", response_model=ApiResponse)
async def update_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """编辑帖子（待实现）"""
    # TODO: 实现帖子编辑
    return ApiResponse.ok(message="功能开发中")


@router.delete("/posts/{post_id}", response_model=ApiResponse)
async def delete_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除帖子（待实现）"""
    # TODO: 实现帖子软删除
    return ApiResponse.ok(message="功能开发中")


@router.post("/posts/{post_id}/like", response_model=ApiResponse)
async def toggle_like(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """点赞/取消点赞（待实现）"""
    # TODO: 实现点赞 toggle
    return ApiResponse.ok(data={"liked": False, "like_count": 0}, message="功能开发中")


# ═══════════════════════════════════════════
# 评论
# ═══════════════════════════════════════════

@router.post("/posts/{post_id}/comments", response_model=ApiResponse)
async def create_comment(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """发表评论（待实现）"""
    # TODO: 实现评论创建
    return ApiResponse.ok(data=None, message="功能开发中")


@router.get("/posts/{post_id}/comments", response_model=ApiResponse)
async def list_comments(
    post_id: int,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """评论列表（待实现）"""
    # TODO: 实现评论列表
    return ApiResponse.ok(data={"items": [], "total": 0, "page": page, "size": size})


@router.delete("/comments/{comment_id}", response_model=ApiResponse)
async def delete_comment(
    comment_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除评论（待实现）"""
    # TODO: 实现评论软删除
    return ApiResponse.ok(message="功能开发中")


# ═══════════════════════════════════════════
# 管理端
# ═══════════════════════════════════════════

@admin_router.post("/categories", response_model=ApiResponse)
async def admin_create_category(
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """创建分类（待实现）"""
    # TODO: 实现分类创建
    return ApiResponse.ok(message="功能开发中")


@admin_router.put("/categories/{category_id}", response_model=ApiResponse)
async def admin_update_category(
    category_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """编辑分类（待实现）"""
    # TODO: 实现分类编辑
    return ApiResponse.ok(message="功能开发中")


@admin_router.delete("/categories/{category_id}", response_model=ApiResponse)
async def admin_delete_category(
    category_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """删除分类（待实现）"""
    # TODO: 实现分类删除
    return ApiResponse.ok(message="功能开发中")


@admin_router.delete("/posts/{post_id}", response_model=ApiResponse)
async def admin_delete_post(
    post_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """删除帖子-强制（待实现）"""
    # TODO: 实现管理员强制删除帖子
    return ApiResponse.ok(message="功能开发中")


@admin_router.put("/posts/{post_id}/pin", response_model=ApiResponse)
async def admin_pin_post(
    post_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """置顶/取消置顶（待实现）"""
    # TODO: 实现置顶 toggle
    return ApiResponse.ok(message="功能开发中")


@admin_router.put("/posts/{post_id}/essence", response_model=ApiResponse)
async def admin_essence_post(
    post_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """精华/取消精华（待实现）"""
    # TODO: 实现精华 toggle
    return ApiResponse.ok(message="功能开发中")


@admin_router.get("/posts", response_model=ApiResponse)
async def admin_list_posts(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    is_deleted: bool | None = Query(None),
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """全部帖子（含已删，待实现）"""
    # TODO: 实现管理员查看全部帖子
    return ApiResponse.ok(data={"items": [], "total": 0, "page": page, "size": size})


@admin_router.delete("/comments/{comment_id}", response_model=ApiResponse)
async def admin_delete_comment(
    comment_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """删除评论-强制（待实现）"""
    # TODO: 实现管理员强制删除评论
    return ApiResponse.ok(message="功能开发中")
