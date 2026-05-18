"""用户接口：个人资料查询与修改、头像上传"""

import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.user import UserProfileResponse, UserProfileUpdateRequest
from app.services.user_service import UserService

router = APIRouter(prefix="/user", tags=["用户"])

AVATAR_DIR = Path("static/avatars")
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


@router.get("/profile", response_model=ApiResponse[UserProfileResponse])
async def get_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user = await UserService(db).get_profile(current_user.id)
    return ApiResponse.ok(data=_profile_to_response(user) if user else {})


@router.put("/profile", response_model=ApiResponse[UserProfileResponse])
async def update_profile(
    req: UserProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user = await UserService(db).update_profile(current_user.id, req)
    if not user:
        return ApiResponse.fail(code=40400, message="用户不存在")
    return ApiResponse.ok(data=_profile_to_response(user), message="资料已更新")


@router.post("/avatar", response_model=ApiResponse[dict])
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

    # 删除旧头像
    user = await UserService(db).get_profile(current_user.id)
    if user and user.profile and user.profile.avatar_url:
        old_path = Path(user.profile.avatar_url.lstrip("/"))
        if old_path.exists():
            old_path.unlink()

    ext = os.path.splitext(file.filename)[1] or ".jpg"
    filename = f"{current_user.id}_{uuid.uuid4().hex[:8]}{ext}"
    filepath = AVATAR_DIR / filename
    filepath.write_bytes(contents)

    avatar_url = f"/static/avatars/{filename}"
    await UserService(db).update_avatar(current_user.id, avatar_url)

    return ApiResponse.ok(data={"avatar_url": avatar_url}, message="头像已更新")


@router.get("/profile/masked", response_model=ApiResponse[dict])
async def get_profile_masked(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取脱敏后的用户资料（用于对外展示）"""
    data = await UserService(db).get_masked_profile(current_user.id)
    if not data:
        return ApiResponse.fail(code=40400, message="用户不存在")
    return ApiResponse.ok(data=data)
