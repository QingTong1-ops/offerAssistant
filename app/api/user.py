"""用户接口：个人资料查询与修改"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.user import UserProfileResponse
from app.services.user_service import UserService

router = APIRouter(prefix="/user", tags=["用户"])


@router.get("/profile", response_model=ApiResponse[UserProfileResponse])
async def get_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user = await UserService(db).get_profile(current_user.id)
    profile = user.profile if user else None
    return ApiResponse.ok(data={
        "phone": current_user.phone,
        "email": current_user.email,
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
    })


@router.put("/profile")
async def update_profile():
    ...


@router.get("/profile/masked")
async def get_profile_masked():
    ...
