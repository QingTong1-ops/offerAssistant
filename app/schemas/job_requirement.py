"""岗位门槛库 Schema：门槛数据请求/响应"""

from pydantic import BaseModel


class JobRequirementCreate(BaseModel):
    direction: str
    company_tier: str
    company_name: str | None = None
    position_name: str
    education_requirement: str | None = None
    skill_requirements: str | None = None
    experience_requirement: str | None = None
    bonus_items: str | None = None
    semester: str


class JobRequirementUpdate(BaseModel):
    direction: str | None = None
    company_tier: str | None = None
    company_name: str | None = None
    position_name: str | None = None
    education_requirement: str | None = None
    skill_requirements: str | None = None
    experience_requirement: str | None = None
    bonus_items: str | None = None
    semester: str | None = None
    is_active: bool | None = None


class JobRequirementResponse(BaseModel):
    id: int
    direction: str
    company_tier: str
    company_name: str | None = None
    position_name: str
    education_requirement: str | None = None
    skill_requirements: str | None = None
    experience_requirement: str | None = None
    bonus_items: str | None = None
    semester: str

    class Config:
        from_attributes = True
