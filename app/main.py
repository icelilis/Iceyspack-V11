from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.admin import router as admin_router
from app.routes.auth import router as auth_router
from app.routes.mobile import router as mobile_router
from app.routes.health import router as health_router
from app.routes.public import legacy_router as legacy_public_router, router as public_router
from app.routes.tracking import router as tracking_router
from app.routes.webhook import api_router as message_api_router, router as webhook_router
from app.settings import get_settings
from app.storage.repository import ensure_runtime_dirs
from app.services.operations_sync import trigger_operations_autosync


def create_app() -> FastAPI:
    settings = get_settings()
    ensure_runtime_dirs()
    app = FastAPI(title=settings.app_name, version='0.5.0')

    allow_origins = settings.allowed_origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=True,
        allow_methods=['*'],
        allow_headers=['*'],
    )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(mobile_router)
    app.include_router(public_router)
    app.include_router(legacy_public_router)
    app.include_router(message_api_router)
    app.include_router(webhook_router)
    app.include_router(admin_router)
    app.include_router(tracking_router)

    @app.on_event('startup')
    def _startup_sync() -> None:
        trigger_operations_autosync('startup')

    return app


app = create_app()
