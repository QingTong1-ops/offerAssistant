"""OfferAssistant 应用主包"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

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

    # 注册所有路由
    for router in routers:
        app.include_router(router, prefix="/api")

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "OfferAssistant Backend"}

    return app


app = create_app()
