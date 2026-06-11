"""数据看板 Schema：成长曲线、训练统计、进度"""

from pydantic import BaseModel


class DataPoint(BaseModel):
    date: str
    value: int


class GrowthCurveResponse(BaseModel):
    metric_type: str
    data_points: list[DataPoint] = []


class TrainingStatsResponse(BaseModel):
    total_questions: int = 0
    completed_questions: int = 0
    weekly_completed: int = 0
    completion_rate: float = 0.0
    mock_interview_count: int = 0
    resume_draft_count: int = 0
    resume_finalized: bool = False


class PathProgressResponse(BaseModel):
    current_path_id: int | None = None
    current_week: int = 0
    total_weeks: int = 0
    completed_tasks: int = 0
    total_tasks: int = 0
