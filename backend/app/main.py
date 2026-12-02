from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.branches import router as branches_router
from app.api.catalog import router as catalog_router
from app.api.employees import router as employees_router
from app.api.health import router as health_router
from app.api.imports import router as imports_router
from app.api.planning_config import router as planning_config_router
from app.api.schedules import router as schedules_router
from app.api.shift_templates import router as shift_templates_router
from app.config import get_settings


def create_app() -> FastAPI:
    """Construye la instancia principal de FastAPI."""
    settings = get_settings()
    app = FastAPI(
        title="ShiftFlow API",
        version="0.1.0",
        description="API para gestión y optimización de horarios laborales ShiftFlow.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api_prefix = "/api/v1"
    app.include_router(health_router, prefix=api_prefix)
    app.include_router(auth_router, prefix=api_prefix)
    app.include_router(admin_router, prefix=api_prefix)
    app.include_router(branches_router, prefix=api_prefix)
    app.include_router(catalog_router, prefix=api_prefix)
    app.include_router(employees_router, prefix=api_prefix)
    app.include_router(shift_templates_router, prefix=api_prefix)
    app.include_router(planning_config_router, prefix=api_prefix)
    app.include_router(schedules_router, prefix=api_prefix)
    app.include_router(imports_router, prefix=api_prefix)
    return app


app = create_app()
