"""认证接口：注册、登录、验证码发送、Token刷新"""

from fastapi import APIRouter

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/register")
async def register():
    ...


@router.post("/login")
async def login():
    ...


@router.post("/login-by-code")
async def login_by_code():
    ...


@router.post("/send-code")
async def send_code():
    ...


@router.post("/refresh")
async def refresh():
    ...
