"""管理后台 Schema：登录、用户统计、用户列表、面板概览"""

from pydantic import BaseModel


class AdminLoginRequest(BaseModel):
    username: str
    password: str


class AdminLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserStatsResponse(BaseModel):
    total_users: int = 0
    active_users_today: int = 0
    new_users_this_week: int = 0


class UserListItem(BaseModel):
    id: int
    phone: str | None = None
    email: str | None = None
    is_active: bool = True
    created_at: str | None = None
    name: str | None = None
    school: str | None = None
    target_position: str | None = None


class AdminDashboardResponse(BaseModel):
    total_users: int = 0
    active_users_today: int = 0
    new_users_this_week: int = 0
    total_interview_records: int = 0
    total_diagnosis_records: int = 0
    total_questions: int = 0


class SemesterUpdateRequest(BaseModel):
    semester: str
