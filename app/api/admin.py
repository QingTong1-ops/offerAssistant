"""管理后台接口：登录、用户管理、内容更新"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin
from app.database import get_db
from app.models.admin import Admin
from app.schemas.admin import (
    AdminLoginRequest,
    SemesterUpdateRequest,
)
from app.schemas.common import ApiResponse, PageResponse
from app.services.admin_service import AdminService

router = APIRouter(prefix="/admin", tags=["管理后台"])


@router.post("/login")
async def admin_login(
    req: AdminLoginRequest,
    db: AsyncSession = Depends(get_db),
):
    svc = AdminService(db)
    result = await svc.login(req.username, req.password)
    if not result:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return ApiResponse.ok(data=result.model_dump())


@router.get("/users/stats")
async def user_stats(
    admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    svc = AdminService(db)
    data = await svc.user_stats()
    return ApiResponse.ok(data=data.model_dump())


@router.get("/users")
async def list_users(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    keyword: str | None = Query(None, description="手机号/邮箱/姓名模糊搜索"),
    admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    svc = AdminService(db)
    items, total = await svc.list_users(page, size, keyword)
    return ApiResponse.ok(data=PageResponse(
        items=[item.model_dump() for item in items],
        total=total,
        page=page,
        size=size,
    ).model_dump())


@router.get("/dashboard")
async def admin_dashboard(
    admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    svc = AdminService(db)
    data = await svc.dashboard()
    return ApiResponse.ok(data=data.model_dump())


@router.put("/content/semester")
async def update_semester(
    req: SemesterUpdateRequest,
    admin: Admin = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    svc = AdminService(db)
    updated = await svc.update_semester(req.semester)
    return ApiResponse.ok(data={"updated_count": updated}, message="学期更新成功")
