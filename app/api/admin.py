"""管理后台接口：登录、用户管理、内容更新"""

from fastapi import APIRouter

router = APIRouter(prefix="/admin", tags=["管理后台"])


@router.post("/login")
async def admin_login():
    ...


@router.get("/users/stats")
async def user_stats():
    ...


@router.get("/users")
async def list_users():
    ...


@router.get("/dashboard")
async def admin_dashboard():
    ...


@router.put("/content/semester")
async def update_semester():
    ...
