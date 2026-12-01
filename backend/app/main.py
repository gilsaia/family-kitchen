from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import agent, feedback, household, meal_plans, pantry, recipes, shopping, users
from app.core.config import get_settings
from app.core.database import verify_database_connection


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await verify_database_connection()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Family Kitchen API",
        version="0.1.0",
        description="家庭厨房助手小程序后端（PostgreSQL 16 + DeepSeek Agent）",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(users.router)
    app.include_router(household.router)
    app.include_router(recipes.router)
    app.include_router(meal_plans.router)
    app.include_router(shopping.router)
    app.include_router(pantry.router)
    app.include_router(agent.router)
    app.include_router(feedback.router)

    @app.get("/health")
    async def health() -> dict[str, str]:
        await verify_database_connection()
        return {"status": "ok", "env": settings.app_env}

    return app


app = create_app()
