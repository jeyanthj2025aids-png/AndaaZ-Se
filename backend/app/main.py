"""FastAPI application entrypoint and factory."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.repository import SQLiteVideoRepository
from app.api.router import api_router
from app.core.config import RepositoryBackend, Settings, StorageBackend, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)
    logger = get_logger(__name__)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.started_at = datetime.now(timezone.utc)
        if resolved_settings.storage_backend == StorageBackend.LOCAL:
            resolved_settings.local_storage_dir.mkdir(parents=True, exist_ok=True)
            resolved_settings.processing_storage_dir.mkdir(parents=True, exist_ok=True)
        if resolved_settings.repository_backend == RepositoryBackend.SQLITE:
            SQLiteVideoRepository(db_path=resolved_settings.sqlite_db_path).initialize()
        logger.info(
            "Starting %s v%s in %s mode",
            resolved_settings.app_name,
            resolved_settings.app_version,
            resolved_settings.app_env.value,
        )
        yield
        logger.info("Shutting down %s", resolved_settings.app_name)

    application = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        docs_url=None if resolved_settings.is_production else "/docs",
        redoc_url=None if resolved_settings.is_production else "/redoc",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    application.dependency_overrides[get_settings] = lambda: resolved_settings
    register_exception_handlers(application)
    application.include_router(api_router)

    return application


app = create_app()
