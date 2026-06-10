"""用户信息 Schema：资料、脱敏响应"""

from pydantic import BaseModel


class RegisterRequest(BaseModel):
    account: str  # 邮箱
    password: str
    code: str  # 邮箱验证码
    phone: str | None = None  # 可选手机号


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


class BindPhoneRequest(BaseModel):
    phone: str
    code: str  # 发送到用户邮箱的验证码


class BindEmailRequest(BaseModel):
    email: str
    code: str  # 发送到新邮箱的验证码


class RebindPhoneRequest(BaseModel):
    new_phone: str
    code: str  # 发送到用户邮箱的验证码


class SendBindCodeRequest(BaseModel):
    target: str  # "phone" | "email"
    account: str | None = None  # target=email 时需提供新邮箱地址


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
