"""认证接口：注册、登录、验证码发送、Token刷新"""

from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, security_scheme
from app.database import get_db
from app.schemas.auth import CodeLoginRequest, SendCodeRequest
from app.schemas.common import ApiResponse
from app.schemas.user import LoginRequest, RegisterRequest, TokenResponse
from app.services.auth_service import AuthService, ServiceException

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/register", response_model=ApiResponse[TokenResponse])
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    try:
        data = await AuthService(db).register(req)
        return ApiResponse.ok(data=data, message="注册成功")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)


@router.post("/login", response_model=ApiResponse[TokenResponse])
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    try:
        data = await AuthService(db).login(req)
        return ApiResponse.ok(data=data, message="登录成功")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)


@router.post("/login-by-code", response_model=ApiResponse[TokenResponse])
async def login_by_code(req: CodeLoginRequest, db: AsyncSession = Depends(get_db)):
    try:
        data = await AuthService(db).login_by_code(req)
        return ApiResponse.ok(data=data, message="登录成功")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)


@router.post("/send-code", response_model=ApiResponse[dict])
async def send_code(req: SendCodeRequest, db: AsyncSession = Depends(get_db)):
    try:
        data = await AuthService(db).send_code(req)
        return ApiResponse.ok(data=data, message="验证码已发送")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)


@router.post("/refresh", response_model=ApiResponse[TokenResponse])
async def refresh(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
    db: AsyncSession = Depends(get_db),
):
    try:
        data = await AuthService(db).refresh_token(credentials.credentials)
        return ApiResponse.ok(data=data, message="Token 已刷新")
    except ServiceException as e:
        return ApiResponse.fail(code=e.code, message=e.message)
