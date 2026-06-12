"""学习路径接口：路径生成、任务管理、学习资源查询与推荐"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.learning_path import LearningPathResponse, LearningResourceResponse
from app.services.learning_path_service import LearningPathService, ServiceException

router = APIRouter(prefix="/learning-paths", tags=["路径规划"])
resource_router = APIRouter(prefix="/learning-resources", tags=["学习资源"])


class LearningPathListData(BaseModel):
    """路径列表响应体"""
    code: int = 0
    message: str = "ok"
    data: list[dict] = []


class LearningResourceListData(BaseModel):
    """学习资源列表响应体"""
    code: int = 0
    message: str = "ok"
    data: list[dict] = []


# ==================================================================
# 路径生成
# ==================================================================
@router.post("/generate", response_model=ApiResponse)
async def generate_path(
    diagnosis_id: int = Query(None, description="诊断报告ID，不传则使用最新的诊断报告"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """基于诊断报告 AI 生成主路径 + 2~3 条备选方案"""
    try:
        paths = await LearningPathService(db).generate_path(
            current_user.id, diagnosis_id
        )
        return ApiResponse.ok(data=paths, message="路径已生成")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)
    except Exception:
        return ApiResponse.fail(code=50000, message="路径生成失败，请稍后重试")


# ==================================================================
# 路径列表
# ==================================================================
@router.get("", response_model=LearningPathListData)
async def list_paths(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取当前用户所有路径列表"""
    items = await LearningPathService(db).list_paths(current_user.id)
    return LearningPathListData(data=items)


# ==================================================================
# 路径详情
# ==================================================================
@router.get("/{path_id}", response_model=ApiResponse)
async def get_path(
    path_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取路径详情（含周任务分解）"""
    path = await LearningPathService(db).get_path(current_user.id, path_id)
    if not path:
        return ApiResponse.fail(code=40401, message="路径不存在")
    return ApiResponse.ok(data=path)


# ==================================================================
# 任务完成标记
# ==================================================================
@router.put("/{path_id}/tasks/{task_id}/complete", response_model=ApiResponse)
async def complete_task(
    path_id: int,
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """标记路径中的某个任务为已完成"""
    ok = await LearningPathService(db).complete_task(
        current_user.id, path_id, task_id
    )
    if not ok:
        return ApiResponse.fail(code=40401, message="路径或任务不存在")
    return ApiResponse.ok(message="任务已标记完成")


# ==================================================================
# 路径删除
# ==================================================================
@router.delete("/{path_id}", response_model=ApiResponse)
async def delete_path(
    path_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """删除指定路径（软删除）"""
    ok = await LearningPathService(db).delete_path(current_user.id, path_id)
    if not ok:
        return ApiResponse.fail(code=40401, message="路径不存在")
    return ApiResponse.ok(message="路径已删除")


# ==================================================================
# 学习资源列表（公开）
# ==================================================================
@resource_router.get("", response_model=LearningResourceListData)
async def list_resources(
    direction: str | None = Query(None, description="方向: 后端/前端/算法/通用"),
    topic: str | None = Query(None, description="主题: Redis/Kafka/算法等"),
    db: AsyncSession = Depends(get_db),
):
    """查询学习资源列表，支持按方向和主题筛选"""
    items = await LearningPathService(db).list_resources(direction, topic)
    return LearningResourceListData(data=items)


# ==================================================================
# AI 个性化资源推荐
# ==================================================================
@resource_router.get("/recommend", response_model=ApiResponse)
async def recommend_resources(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """基于用户最新诊断报告，AI 个性化推荐学习资源"""
    try:
        items = await LearningPathService(db).recommend_resources(current_user.id)
        return ApiResponse.ok(data=items, message=f"推荐 {len(items)} 个学习资源")
    except Exception:
        return ApiResponse.fail(code=50000, message="资源推荐失败，请稍后重试")
