"""
AI 面试官后端服务启动器
"""
import uvicorn
from core.config import Config
from core.app import app


if __name__ == "__main__":
    uvicorn.run(
        "core.app:app",
        host=Config.HOST,
        port=Config.PORT,
        reload=True,
    )
