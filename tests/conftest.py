"""测试基础设施：本地 MySQL + AsyncClient（异步模式）"""

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import app
from app.database import Base, get_db
from app.config import settings

# ── 本地 MySQL ─────────────────────────────────────────────
LOCAL_DB_URL = settings.DATABASE_URL  # 从 .env.local 读取
# 异步引擎（给 app 用）
from app.database import engine as app_engine
# 同步引擎（给 DDL 用）
SYNC_DB_URL = LOCAL_DB_URL.replace("mysql+asyncmy", "mysql+pymysql")
_sync_engine = create_engine(SYNC_DB_URL, echo=False, pool_pre_ping=True)

print(f"[conftest] 数据库: {LOCAL_DB_URL[:70]}...")

# 复用 app 的异步会话工厂（连本地 MySQL）
AsyncTestSessionLocal = async_sessionmaker(
    app_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

# test_auth.py 等已有测试用的别名
get_test_session = AsyncTestSessionLocal


# ── 覆盖依赖 ─────────────────────────────────────────────
async def override_get_db():
    async with AsyncTestSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


app.dependency_overrides[get_db] = override_get_db


# ── fixtures ──────────────────────────────────────────────
@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    """每次测试前确保表存在（不删除已有数据）"""
    _sync_engine.connect().close()  # ping
    Base.metadata.create_all(_sync_engine)
    yield


@pytest_asyncio.fixture
async def client():
    """异步 HTTP 测试客户端"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
