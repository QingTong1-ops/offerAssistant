"""认证相关 Schema：注册、登录、验证码"""

from pydantic import BaseModel


class SendCodeRequest(BaseModel):
    account: str
    code_type: str = "register"  # "register" | "login" | "bind_phone" | "bind_email" | "rebind_phone"


class CodeLoginRequest(BaseModel):
    account: str
    code: str
