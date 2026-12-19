"""Top-level API router aggregating all versioned/domain routes."""

from fastapi import APIRouter

from app.api.routes.auth import router as auth_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.health import router as health_router
from app.api.routes.processing import router as processing_router
from app.api.routes.recipes import router as recipes_router
from app.api.routes.recommendations import router as recommendations_router
from app.api.routes.transcription import router as transcription_router
from app.api.routes.uploads import router as uploads_router
from app.api.routes.vision import router as vision_router

api_router = APIRouter(prefix="/api")
api_router.include_router(auth_router)
api_router.include_router(health_router)
api_router.include_router(dashboard_router)
api_router.include_router(uploads_router)
api_router.include_router(processing_router)
api_router.include_router(transcription_router)
api_router.include_router(vision_router)
api_router.include_router(recipes_router)
api_router.include_router(recommendations_router)
