from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.endpoints import router as api_router


app = FastAPI(title="AI 面试官 API", version="1.0.0")

# CORS（允许前端 Vite 开发服务器跨域）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册API路由
app.include_router(api_router, prefix="/api")


@app.get("/health")
def health():
    """健康检查"""
    return {"status": "ok", "service": "AI Interview Backend"}
