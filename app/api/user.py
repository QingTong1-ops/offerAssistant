"""用户接口：个人资料查询与修改、头像上传、绑定管理"""

import os
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.user import (
    BindEmailRequest,
    BindPhoneRequest,
    RebindPhoneRequest,
    SendBindCodeRequest,
    UserProfileUpdateRequest,
)
from app.services.auth_service import ServiceException
from app.services.user_service import UserService

router = APIRouter(prefix="/user", tags=["用户"])

AVATAR_DIR = Path(__file__).resolve().parent.parent.parent / "static" / "avatars"
AVATAR_MAX_SIZE = 2 * 1024 * 1024  # 2MB


def _profile_to_response(user: User) -> dict:
    """将 User + UserProfile 转为前端响应格式"""
    profile = user.profile
    return {
        "phone": user.phone,
        "email": user.email,
        "name": profile.name if profile else None,
        "school": profile.school if profile else None,
        "school_tier": profile.school_tier if profile else None,
        "degree": profile.degree if profile else None,
        "major": profile.major if profile else None,
        "graduation_year": profile.graduation_year if profile else None,
        "target_position": profile.target_position if profile else None,
        "target_city": profile.target_city if profile else None,
        "target_company_tier": profile.target_company_tier if profile else None,
        "internship_count": profile.internship_count if profile else 0,
        "avatar_url": profile.avatar_url if profile else None,
    }


# ------------------------------------------------------------------
# 资料查询与更新
# ------------------------------------------------------------------
@router.get("/profile", response_model=ApiResponse)
async def get_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user = await UserService(db).get_profile(current_user.id)
    return ApiResponse.ok(data=_profile_to_response(user) if user else {})


@router.put("/profile", response_model=ApiResponse)
async def update_profile(
    req: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user = await UserService(db).update_profile(current_user.id, req)
    if not user:
        return ApiResponse.fail(code=40400, message="用户不存在")
    return ApiResponse.ok(data=_profile_to_response(user), message="资料已更新")


@router.post("/avatar", response_model=ApiResponse)
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """上传用户头像"""
    if file.content_type not in ("image/jpeg", "image/png", "image/gif", "image/webp"):
        raise HTTPException(status_code=400, detail="仅支持 JPG/PNG/GIF/WebP 格式的图片")

    contents = await file.read()
    if len(contents) > AVATAR_MAX_SIZE:
        raise HTTPException(status_code=400, detail="头像文件不能超过 2MB")

    AVATAR_DIR.mkdir(parents=True, exist_ok=True)

    ext = os.path.splitext(file.filename or ".jpg")[1] or ".jpg"
    filename = f"{current_user.id}{ext}"
    filepath = AVATAR_DIR / filename
    filepath.write_bytes(contents)

    avatar_url = f"/static/avatars/{filename}"
    await UserService(db).update_avatar(current_user.id, avatar_url)

    return ApiResponse.ok(data={"avatar_url": avatar_url}, message="头像已更新")


@router.get("/profile/masked", response_model=ApiResponse)
async def get_profile_masked(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取脱敏后的用户资料（用于对外展示）"""
    data = await UserService(db).get_masked_profile(current_user.id)
    if not data:
        return ApiResponse.fail(code=40400, message="用户不存在")
    return ApiResponse.ok(data=data)


# ------------------------------------------------------------------
# 绑定管理
# ------------------------------------------------------------------
@router.post("/send-bind-code", response_model=ApiResponse)
async def send_bind_code(
    req: SendBindCodeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """发送绑定/改绑操作的验证码（需已登录）"""
    try:
        data = await UserService(db).send_bind_code(current_user, req)
        return ApiResponse.ok(data=data, message="验证码已发送")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)


@router.post("/bind-phone", response_model=ApiResponse)
async def bind_phone(
    req: BindPhoneRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """绑定手机号"""
    try:
        user = await UserService(db).bind_phone(current_user, req)
        return ApiResponse.ok(data=_profile_to_response(user), message="手机号绑定成功")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)


@router.post("/bind-email", response_model=ApiResponse)
async def bind_email(
    req: BindEmailRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """绑定/换绑邮箱"""
    try:
        user = await UserService(db).bind_email(current_user, req)
        return ApiResponse.ok(data=_profile_to_response(user), message="邮箱绑定成功")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)


@router.post("/rebind-phone", response_model=ApiResponse)
async def rebind_phone(
    req: RebindPhoneRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """换绑手机号"""
    try:
        user = await UserService(db).rebind_phone(current_user, req)
        return ApiResponse.ok(data=_profile_to_response(user), message="手机号换绑成功")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)
