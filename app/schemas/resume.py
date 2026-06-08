"""简历优化 Schema：草稿、段落、润色、风险检测"""

from pydantic import BaseModel, Field


class ResumeDraftCreateRequest(BaseModel):
    version: str | None = Field(None, description="版本号，如 V1.0")


class ResumeSectionUpdateRequest(BaseModel):
    section_type: str | None = None
    star_s: str | None = None
    star_t: str | None = None
    star_a: str | None = None
    star_r: str | None = None
    original_text: str | None = None
    order_index: int | None = None


class ResumeOptimizeRequest(BaseModel):
    star_s: str | None = None
    star_t: str | None = None
    star_a: str | None = None
    star_r: str | None = None
    original_text: str


class ResumeOptimizeResponse(BaseModel):
    optimized_text: str
    suggestions: list[str] = []


class RiskItem(BaseModel):
    severity: str  # "high" | "medium" | "low"
    description: str
    suggestion: str


class ResumeRiskCheckResponse(BaseModel):
    has_risk: bool
    risk_items: list[RiskItem] = []


class ResumeSectionResponse(BaseModel):
    id: int
    section_type: str
    star_s: str | None = None
    star_t: str | None = None
    star_a: str | None = None
    star_r: str | None = None
    original_text: str | None = None
    optimized_text: str | None = None
    risk_flags: str | None = None
    order_index: int = 0

    class Config:
        from_attributes = True


class ResumeDraftResponse(BaseModel):
    id: int
    version: str | None = None
    status: str = "draft"
    sections: list[ResumeSectionResponse] = []
    created_at: str | None = None
    updated_at: str | None = None

    class Config:
        from_attributes = True
