"""管理后台 Schema：登录、用户统计"""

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
