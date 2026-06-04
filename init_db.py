"""数据库初始化脚本：创建所有 ORM 表"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.database import engine, Base
from app.config import settings

# 导入所有 Model，确保它们注册到 Base.metadata
from app.models import admin, dashboard, diagnosis, interview  # noqa: F401
from app.models import job_requirement, learning_path, mock_answer  # noqa: F401
from app.models import question, resume, user  # noqa: F401


async def init_db():
    print(f"连接数据库: {settings.DATABASE_URL[:80]}...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("所有表创建完成。")
    await engine.dispose()


async def drop_all():
    """危险操作：删除所有表"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    print("所有表已删除。")
    await engine.dispose()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "create"
    if cmd == "drop":
        asyncio.run(drop_all())
    else:
        asyncio.run(init_db())
