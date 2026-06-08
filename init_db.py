"""数据库初始化脚本：安全建表（仅新增表和列，不删除已有数据）"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from sqlalchemy import inspect, text
from app.database import engine, Base
from app.config import settings

# 导入所有 Model，确保它们注册到 Base.metadata
from app.models import admin, community, dashboard, diagnosis, feedback  # noqa: F401
from app.models import interview, job_requirement, learning_path, mock_answer  # noqa: F401
from app.models import question, resume, user, user_interview_profile  # noqa: F401


async def init_db():
    """安全初始化：不存在的表 CREATE，已存在的表 ALTER 补充新列"""
    print(f"连接数据库: {settings.DATABASE_URL[:80]}...")

    async with engine.begin() as conn:
        # 获取数据库中已存在的表
        existing_tables = await conn.run_sync(
            lambda sync_conn: inspect(sync_conn).get_table_names()
        )
        print(f"已存在 {len(existing_tables)} 张表: {existing_tables}")

        # 创建不存在的表
        tables_to_create = [
            table for table in Base.metadata.sorted_tables
            if table.name not in existing_tables
        ]
        if tables_to_create:
            await conn.run_sync(
                lambda sync_conn: Base.metadata.create_all(
                    sync_conn, tables=tables_to_create
                )
            )
            print(f"新建了 {len(tables_to_create)} 张表: {[t.name for t in tables_to_create]}")
        else:
            print("无需新建表。")

        # 对已存在的表，检查并补充缺失的列
        altered = []
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue

            existing_columns = await conn.run_sync(
                lambda sync_conn, tn=table.name: [
                    col["name"] for col in inspect(sync_conn).get_columns(tn)
                ]
            )

            for column in table.columns:
                if column.name not in existing_columns:
                    col_type = column.type.compile(engine.dialect)
                    nullable = "NULL" if column.nullable else "NOT NULL"
                    default = ""
                    if column.server_default is not None:
                        default = f" DEFAULT {column.server_default.arg}"

                    alter_sql = (
                        f"ALTER TABLE `{table.name}` "
                        f"ADD COLUMN `{column.name}` {col_type} {nullable}{default}"
                    )
                    await conn.execute(text(alter_sql))
                    altered.append(f"{table.name}.{column.name}")

        if altered:
            print(f"新增了 {len(altered)} 个列: {altered}")
        else:
            print("所有表结构已是最新，无需修改。")

    await engine.dispose()
    print("初始化完成。")


if __name__ == "__main__":
    asyncio.run(init_db())
