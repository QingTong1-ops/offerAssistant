"""用户信息 Schema：资料、脱敏响应"""

from pydantic import BaseModel


class RegisterRequest(BaseModel):
    register_type: str  # "phone" | "email"
    account: str
    password: str
    code: str


class LoginRequest(BaseModel):
    account: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 86400


class UserProfileResponse(BaseModel):
    phone: str | None = None
    email: str | None = None
    name: str | None = None
    school: str | None = None
    school_tier: str | None = None
    degree: str | None = None
    major: str | None = None
    graduation_year: str | None = None
    target_position: str | None = None
    target_city: str | None = None
    target_company_tier: str | None = None
    internship_count: int = 0
    avatar_url: str | None = None


class UserProfileUpdateRequest(BaseModel):
    name: str | None = None
    school: str | None = None
    school_tier: str | None = None
    degree: str | None = None
    major: str | None = None
    graduation_year: str | None = None
    target_position: str | None = None
    target_city: str | None = None
    target_company_tier: str | None = None
    internship_count: int | None = None
    avatar_url: str | None = None
