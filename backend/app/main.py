from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core_infra.config import get_settings
from app.core_infra.database import ensure_schemas_exist, get_engine
from app.modules.accountant.router import accountant_router
from app.modules.core.router import auth_router, core_router
from app.modules.his.router import his_router
from app.modules.hr.router import hr_router
from app.modules.lis.router import lis_router
from app.modules.pharmacy.router import pharmacy_router
from app.shared import model_registry  # noqa: F401
from app.shared.exceptions import register_exception_handlers


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Verify schemas exist on startup."""
    engine = get_engine()
    await ensure_schemas_exist(engine)
    yield


def create_app() -> FastAPI:
    """Build the FastAPI Modular Monolith application."""
    settings = get_settings()
    title = (
        "Saitech Pharmacy API"
        if settings.saitech_app_mode == "pharmacy"
        else "Saitech HIS & Accountant API"
    )
    app = FastAPI(
        title=title,
        version="0.1.0",
        description="White-label Healthcare ERP, LIS Middleware, Pharmacy & Accounting API",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)

    @app.get("/health", tags=["Health"])
    async def healthcheck() -> dict[str, str]:
        return {
            "status": "ok",
            "mode": settings.saitech_app_mode,
            "environment": settings.saitech_environment,
        }

    api_prefix = "/api/v1"
    app.include_router(auth_router, prefix=api_prefix)
    app.include_router(core_router, prefix=api_prefix)
    app.include_router(pharmacy_router, prefix=api_prefix)
    app.include_router(accountant_router, prefix=api_prefix)
    if settings.saitech_app_mode == "his":
        app.include_router(his_router, prefix=api_prefix)
        app.include_router(lis_router, prefix=api_prefix)
        app.include_router(hr_router, prefix=api_prefix)

    return app


app = create_app()
