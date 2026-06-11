"""社区接口：帖子、评论、点赞、分类"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user, get_current_admin
from app.models.user import User
from app.models.admin import Admin
from app.schemas.common import ApiResponse
from app.schemas.community import (
    CategoryCreateRequest,
    CategoryUpdateRequest,
    PostCreateRequest,
    PostUpdateRequest,
    CommentCreateRequest,
    AdminDeleteRequest,
)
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
    """所有分类"""
    service = CommunityService(db)
    result = await service.list_categories()
    return ApiResponse.ok(data=result)


# ═══════════════════════════════════════════
# 帖子
# ═══════════════════════════════════════════

@router.post("/posts", response_model=ApiResponse)
async def create_post(
    req: PostCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """发帖"""
    service = CommunityService(db)
    try:
        result = await service.create_post(current_user.id, req)
        return ApiResponse.ok(data=result, message="发帖成功")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/posts", response_model=ApiResponse)
async def list_posts(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    category_id: int | None = Query(None),
    sort: str = Query("latest", pattern="^(latest|hot)$"),
    keyword: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """帖子列表（支持分类、排序、搜索）"""
    service = CommunityService(db)
    items, total = await service.list_posts(
        page=page,
        size=size,
        category_id=category_id,
        sort=sort,
        keyword=keyword,
    )
    return ApiResponse.ok(data={
        "items": items,
        "total": total,
        "page": page,
        "size": size,
    })


@router.get("/posts/my", response_model=ApiResponse)
async def list_my_posts(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """我的发帖列表"""
    service = CommunityService(db)
    items, total = await service.list_my_posts(current_user.id, page, size)
    return ApiResponse.ok(data={
        "items": items,
        "total": total,
        "page": page,
        "size": size,
    })


@router.get("/posts/{post_id}", response_model=ApiResponse)
async def get_post_detail(
    post_id: int,
    db: AsyncSession = Depends(get_db),
):
    """帖子详情"""
    service = CommunityService(db)
    post = await service.get_post_detail(post_id)
    if not post:
        raise HTTPException(status_code=404, detail="帖子不存在")
    return ApiResponse.ok(data=post)


@router.put("/posts/{post_id}", response_model=ApiResponse)
async def update_post(
    post_id: int,
    req: PostUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """编辑帖子"""
    service = CommunityService(db)
    try:
        result = await service.update_post(post_id, current_user.id, req)
        return ApiResponse.ok(data=result, message="编辑成功")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/posts/{post_id}", response_model=ApiResponse)
async def delete_post(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除帖子（软删除）"""
    service = CommunityService(db)
    try:
        await service.delete_post(post_id, current_user.id)
        return ApiResponse.ok(message="帖子已删除")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/posts/{post_id}/like", response_model=ApiResponse)
async def toggle_like(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """点赞/取消点赞"""
    service = CommunityService(db)
    try:
        result = await service.toggle_like(post_id, current_user.id)
        return ApiResponse.ok(data=result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ═══════════════════════════════════════════
# 评论
# ═══════════════════════════════════════════

@router.post("/posts/{post_id}/comments", response_model=ApiResponse)
async def create_comment(
    post_id: int,
    req: CommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """发表评论"""
    service = CommunityService(db)
    try:
        result = await service.create_comment(post_id, current_user.id, req)
        return ApiResponse.ok(data=result, message="评论发表成功")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/posts/{post_id}/comments", response_model=ApiResponse)
async def list_comments(
    post_id: int,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """评论列表（嵌套树结构）"""
    service = CommunityService(db)
    items, total = await service.list_comments(post_id, page, size)
    return ApiResponse.ok(data={
        "items": items,
        "total": total,
        "page": page,
        "size": size,
    })


@router.delete("/comments/{comment_id}", response_model=ApiResponse)
async def delete_comment(
    comment_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除评论（软删除）"""
    service = CommunityService(db)
    try:
        await service.delete_comment(comment_id, current_user.id)
        return ApiResponse.ok(message="评论已删除")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ═══════════════════════════════════════════
# 管理端
# ═══════════════════════════════════════════

@admin_router.post("/categories", response_model=ApiResponse)
async def admin_create_category(
    req: CategoryCreateRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """创建分类"""
    service = CommunityService(db)
    try:
        result = await service.create_category(req)
        return ApiResponse.ok(data=result, message="分类创建成功")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.put("/categories/{category_id}", response_model=ApiResponse)
async def admin_update_category(
    category_id: int,
    req: CategoryUpdateRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """编辑分类"""
    service = CommunityService(db)
    try:
        result = await service.update_category(category_id, req)
        return ApiResponse.ok(data=result, message="分类更新成功")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.delete("/categories/{category_id}", response_model=ApiResponse)
async def admin_delete_category(
    category_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """删除分类"""
    service = CommunityService(db)
    try:
        await service.delete_category(category_id)
        return ApiResponse.ok(message="分类已删除")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.delete("/posts/{post_id}", response_model=ApiResponse)
async def admin_delete_post(
    post_id: int,
    req: AdminDeleteRequest,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """删除帖子-强制"""
    service = CommunityService(db)
    try:
        await service.admin_delete_post(post_id, req.reason)
        return ApiResponse.ok(message="帖子已强制删除")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.put("/posts/{post_id}/pin", response_model=ApiResponse)
async def admin_pin_post(
    post_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """置顶/取消置顶"""
    service = CommunityService(db)
    try:
        result = await service.pin_post(post_id)
        return ApiResponse.ok(data=result, message="置顶状态已切换")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.put("/posts/{post_id}/essence", response_model=ApiResponse)
async def admin_essence_post(
    post_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """精华/取消精华"""
    service = CommunityService(db)
    try:
        result = await service.essence_post(post_id)
        return ApiResponse.ok(data=result, message="精华状态已切换")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@admin_router.get("/posts", response_model=ApiResponse)
async def admin_list_posts(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    is_deleted: bool | None = Query(None),
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """全部帖子（含已删除）"""
    service = CommunityService(db)
    items, total = await service.list_all_posts(page, size, is_deleted)
    return ApiResponse.ok(data={
        "items": items,
        "total": total,
        "page": page,
        "size": size,
    })


@admin_router.delete("/comments/{comment_id}", response_model=ApiResponse)
async def admin_delete_comment(
    comment_id: int,
    current_admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """删除评论-强制"""
    service = CommunityService(db)
    try:
        await service.delete_comment(comment_id, user_id=None)
        return ApiResponse.ok(message="评论已强制删除")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
