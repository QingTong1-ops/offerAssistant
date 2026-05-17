"""岗位门槛库接口：门槛数据查询与管理"""

from fastapi import APIRouter

router = APIRouter(prefix="/job-requirements", tags=["岗位门槛库"])

admin_router = APIRouter(prefix="/admin/job-requirements", tags=["管理-门槛库"])


@router.get("")
async def list_job_requirements():
    ...


@router.get("/{requirement_id}")
async def get_job_requirement(requirement_id: int):
    ...


@admin_router.post("")
async def create_job_requirement():
    ...


@admin_router.put("/{requirement_id}")
async def update_job_requirement(requirement_id: int):
    ...


@admin_router.delete("/{requirement_id}")
async def delete_job_requirement(requirement_id: int):
    ...
