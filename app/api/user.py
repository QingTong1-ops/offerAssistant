"""用户接口：个人资料查询与修改"""

from fastapi import APIRouter

router = APIRouter(prefix="/user", tags=["用户"])


@router.get("/profile")
async def get_profile():
    ...


@router.put("/profile")
async def update_profile():
    ...


@router.get("/profile/masked")
async def get_profile_masked():
    ...
