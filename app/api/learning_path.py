"""学习路径接口：路径生成、任务管理、资源推荐"""

from fastapi import APIRouter

router = APIRouter(tags=["路径规划"])


@router.post("/learning-paths/generate")
async def generate_path():
    ...


@router.get("/learning-paths")
async def list_paths():
    ...


@router.get("/learning-paths/{path_id}")
async def get_path(path_id: int):
    ...


@router.put("/learning-paths/{path_id}/tasks/{task_id}/complete")
async def complete_task(path_id: int, task_id: int):
    ...


@router.get("/learning-resources")
async def list_resources():
    ...


@router.get("/learning-resources/recommend")
async def recommend_resources():
    ...
