"""用户接口：个人资料查询与修改"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.user import UserProfileResponse, UserProfileUpdateRequest
from app.services.user_service import UserService

router = APIRouter(prefix="/user", tags=["用户"])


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
