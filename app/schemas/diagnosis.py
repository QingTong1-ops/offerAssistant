"""自诊模块 Schema：测评提交、报告响应、差距分析"""

from pydantic import BaseModel


class DimensionScore(BaseModel):
    dimension: str  # computer_basic / coding / project / architecture / soft_skill
    sub_dimension: str
    score: int  # 1-10


class DiagnosisSubmitRequest(BaseModel):
    target_position: str
    target_company_tier: str
    dimensions: list[DimensionScore]


class GapDetail(BaseModel):
    dimension: str
    sub_dimension: str
    user_score: int
    target_score: int
    gap: int
    is_changable: bool


class ImprovementItem(BaseModel):
    dimension: str
    suggestion: str
    priority: str  # high / medium / low


class DiagnosisReportResponse(BaseModel):
    id: int
    overall_score: int
    gap_count_critical: int
    gap_count_moderate: int
    suggested_weeks: int | None = None
    details: list[GapDetail] = []
    changable_items: list[str] = []
    unchangable_items: list[str] = []
    improvement_plan: list[ImprovementItem] = []
