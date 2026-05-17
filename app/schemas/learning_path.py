"""学习路径 Schema：路径、任务、学习资源"""

from pydantic import BaseModel


class PathTaskResponse(BaseModel):
    id: int
    week_number: int
    order_in_week: int
    title: str
    description: str | None = None
    is_completed: bool = False

    class Config:
        from_attributes = True


class LearningPathResponse(BaseModel):
    id: int
    path_type: str  # "main" | "alternative"
    title: str
    description: str | None = None
    total_weeks: int
    tasks: list[PathTaskResponse] = []

    class Config:
        from_attributes = True


class LearningResourceResponse(BaseModel):
    id: int
    direction: str
    topic: str
    title: str
    url: str | None = None
    resource_type: str
    cost: str = "免费"
    difficulty: str | None = None

    class Config:
        from_attributes = True
