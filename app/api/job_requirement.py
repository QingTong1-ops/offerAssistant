"""岗位门槛库接口：门槛数据查询与管理"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin
from app.database import get_db
from app.schemas.common import ApiResponse
from app.schemas.job_requirement import (
    JobRequirementCreate,
    JobRequirementResponse,
    JobRequirementUpdate,
)
from app.services.job_requirement_service import JobRequirementService

router = APIRouter(prefix="/job-requirements", tags=["岗位门槛库"])
admin_router = APIRouter(prefix="/admin/job-requirements", tags=["管理-门槛库"])


class JobRequirementListData(BaseModel):
    """门槛列表响应体，显式声明 data 为数组类型确保 OpenAPI 契约正确"""
    code: int = 0
    message: str = "ok"
    data: list[JobRequirementResponse] = []


def _to_response(jr) -> dict:
    """ORM 对象 → 响应字典"""
    return {
        "id": jr.id,
        "direction": jr.direction,
        "company_tier": jr.company_tier,
        "company_name": jr.company_name,
        "position_name": jr.position_name,
        "education_requirement": jr.education_requirement,
        "skill_requirements": jr.skill_requirements,
        "experience_requirement": jr.experience_requirement,
        "bonus_items": jr.bonus_items,
        "semester": jr.semester,
    }


# ------------------------------------------------------------------
# 公开接口
# ------------------------------------------------------------------
@router.get("", response_model=JobRequirementListData)
async def list_job_requirements(
    direction: str | None = Query(None, description="方向: 后端/前端/算法/测试"),
    tier: str | None = Query(None, description="梯度: 大厂/中厂/小厂"),
    keyword: str | None = Query(None, description="企业名称关键词搜索"),
    db: AsyncSession = Depends(get_db),
):
    items = await JobRequirementService(db).list_requirements(direction, tier, keyword)
    return JobRequirementListData(data=[_to_response(r) for r in items])


@router.get("/{requirement_id}", response_model=ApiResponse)
async def get_job_requirement(
    requirement_id: int,
    db: AsyncSession = Depends(get_db),
):
    jr = await JobRequirementService(db).get_requirement(requirement_id)
    if not jr:
        return ApiResponse.fail(code=40401, message="门槛数据不存在")
    return ApiResponse.ok(data=_to_response(jr))


# ------------------------------------------------------------------
# 管理后台接口
# ------------------------------------------------------------------
@admin_router.post("", response_model=ApiResponse)
async def create_job_requirement(
    req: JobRequirementCreate,
    _admin=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    jr = await JobRequirementService(db).create_requirement(req)
    return ApiResponse.ok(data=_to_response(jr), message="门槛数据已创建")


@admin_router.put("/{requirement_id}", response_model=ApiResponse)
async def update_job_requirement(
    requirement_id: int,
    req: JobRequirementUpdate,
    _admin=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    jr = await JobRequirementService(db).update_requirement(requirement_id, req)
    if not jr:
        return ApiResponse.fail(code=40401, message="门槛数据不存在")
    return ApiResponse.ok(data=_to_response(jr), message="门槛数据已更新")


@admin_router.delete("/{requirement_id}", response_model=ApiResponse)
async def delete_job_requirement(
    requirement_id: int,
    _admin=Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    ok = await JobRequirementService(db).delete_requirement(requirement_id)
    if not ok:
        return ApiResponse.fail(code=40401, message="门槛数据不存在")
    return ApiResponse.ok(data=None, message="门槛数据已删除")
