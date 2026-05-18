"""OfferAssistant 应用主包"""

import json

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import Response

from app.api import routers


def create_app() -> FastAPI:
    """FastAPI 应用工厂"""
    app = FastAPI(title="Offer指南针 API", version="1.0.0")

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 请求/响应日志中间件
    @app.middleware("http")
    async def log_middleware(request: Request, call_next):
        body = None
        if request.method in ("POST", "PUT", "PATCH"):
            try:
                body_bytes = await request.body()
                body = body_bytes.decode("utf-8")[:500]
            except Exception:
                body = "(无法读取)"

        print(f"\n{'='*60}")
        print(f" 请求: {request.method} {request.url.path}")
        if body:
            print(f" 请求体: {body}")

        response: Response = await call_next(request)

        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type:
            try:
                # 读取响应体
                resp_body = response.body.decode("utf-8")[:500]
                print(f" 响应 [{response.status_code}]: {resp_body}")
            except Exception:
                pass

        print(f"{'='*60}\n")
        return response

    # 注册所有路由
    for router in routers:
        app.include_router(router, prefix="/api")

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "OfferAssistant Backend"}

    return app


app = create_app()
