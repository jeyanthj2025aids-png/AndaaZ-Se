"""FastAPI application entrypoint and factory."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.repository import PostgresVideoRepository, SQLiteVideoRepository
from app.api.router import api_router
from app.core.config import (
    AppEnvironment,
    RepositoryBackend,
    Settings,
    StorageBackend,
    get_settings,
)
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.services.reliability import recover_startup_jobs


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)
    logger = get_logger(__name__)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.started_at = datetime.now(timezone.utc)
        postgres_repo: PostgresVideoRepository | None = None
        active_repo = None
        if resolved_settings.storage_backend == StorageBackend.LOCAL:
            resolved_settings.local_storage_dir.mkdir(parents=True, exist_ok=True)
            resolved_settings.processing_storage_dir.mkdir(parents=True, exist_ok=True)
            if resolved_settings.app_env == AppEnvironment.PRODUCTION:
                logger.warning(
                    "Running in production with local filesystem storage "
                    "(uploads=%s, processed=%s). Without a persistent volume, "
                    "uploaded video files and extracted frames are ephemeral across container restarts.",
                    resolved_settings.local_storage_dir,
                    resolved_settings.processing_storage_dir,
                )
        if resolved_settings.repository_backend == RepositoryBackend.SQLITE:
            sqlite_repo = SQLiteVideoRepository(db_path=resolved_settings.sqlite_db_path)
            sqlite_repo.initialize()
            active_repo = sqlite_repo
        elif resolved_settings.repository_backend == RepositoryBackend.POSTGRESQL:
            postgres_repo = PostgresVideoRepository(
                dsn=resolved_settings.effective_database_url
            )
            postgres_repo.initialize()
            application.state.postgres_repository = postgres_repo
            active_repo = postgres_repo
        if active_repo is not None:
            recover_startup_jobs(active_repo, resolved_settings)
        logger.info(
            "Starting %s v%s in %s mode",
            resolved_settings.app_name,
            resolved_settings.app_version,
            resolved_settings.app_env.value,
        )
        try:
            yield
        finally:
            if postgres_repo is not None:
                postgres_repo.close()
                application.state.postgres_repository = None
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
        expose_headers=["Retry-After", "X-CSRF-Token"],
    )

    application.dependency_overrides[get_settings] = lambda: resolved_settings
    register_exception_handlers(application)
    application.include_router(api_router)

    return application


app = create_app()
