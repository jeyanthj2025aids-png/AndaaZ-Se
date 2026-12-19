"""Health-check endpoint reporting live service status and active configuration."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse

from app.adapters.repository.base import VideoRepository
from app.adapters.storage.base import StorageAdapter
from app.api.dependencies import get_storage_adapter, get_video_repository
from app.core.config import AIProvider, STTProvider, Settings, VisionProvider, get_settings
from app.core.logging import get_logger
from app.schemas.common import (
    CapabilityStatus,
    ConfiguredModules,
    HealthResponse,
    LivenessResponse,
    ReadinessResponse,
    ServiceCapabilities,
)

router = APIRouter(tags=["health"])
logger = get_logger(__name__)


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check backend service health",
)
async def get_health(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Return live service health metadata without exposing sensitive credentials."""
    now = datetime.now(timezone.utc)
    started_at: datetime = getattr(request.app.state, "started_at", now)
    uptime_seconds = max(0.0, (now - started_at).total_seconds())

    if settings.stt_provider == STTProvider.ASSEMBLYAI:
        audio_available = bool(settings.effective_assemblyai_api_key)
        audio_reason = (
            "Uses AssemblyAI speech-to-text on extracted video audio."
            if audio_available
            else "Audio analysis is temporarily unavailable because ASSEMBLYAI_API_KEY is not configured."
        )
    elif settings.stt_provider == STTProvider.AWS_TRANSCRIBE:
        audio_available = bool(
            (settings.aws_region or "").strip() and settings.effective_transcribe_bucket
        )
        audio_reason = (
            "Uses Amazon Transcribe on extracted video audio."
            if audio_available
            else "Audio analysis is temporarily unavailable because Amazon Transcribe (AWS S3 bucket and credentials) is not configured."
        )
    else:
        audio_available = False
        audio_reason = f"Speech-to-text provider '{settings.stt_provider.value}' is not enabled."

    if settings.vision_provider == VisionProvider.CLOUDFLARE:
        visual_available = bool(
            settings.effective_cloudflare_api_token
            and settings.effective_cloudflare_account_id
        )
        visual_reason = (
            f"Uses Cloudflare Workers AI ({settings.cloudflare_vision_model}) on extracted video frames to detect ingredients, utensils, and cooking actions."
            if visual_available
            else "Visual Intelligence is temporarily unavailable because CLOUDFLARE_API_TOKEN or CLOUDFLARE_ACCOUNT_ID is not configured."
        )
    elif settings.vision_provider == VisionProvider.GROQ:
        visual_available = bool(settings.effective_groq_api_key)
        visual_reason = (
            f"Uses Groq Vision ({settings.groq_vision_model}) on extracted video frames to detect ingredients, utensils, and cooking actions."
            if visual_available
            else "Visual Intelligence is temporarily unavailable because GROQ_API_KEY is not configured."
        )
    elif settings.vision_provider == VisionProvider.GEMINI:
        visual_available = settings.ai_provider == AIProvider.GEMINI
        visual_reason = (
            "Uses Gemini Vision on extracted video frames to detect ingredients, utensils, and cooking actions."
            if visual_available
            else "Visual Intelligence is currently unavailable."
        )
    else:
        visual_available = False
        visual_reason = f"Vision provider '{settings.vision_provider.value}' is not enabled."

    return HealthResponse(
        status="healthy",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env.value,
        timestamp=now,
        uptime_seconds=round(uptime_seconds, 3),
        modules=ConfiguredModules(
            storage=settings.storage_backend.value,
            repository=settings.repository_backend.value,
            ai_provider=settings.ai_provider.value,
            stt_provider=settings.stt_provider.value,
        ),
        capabilities=ServiceCapabilities(
            audio=CapabilityStatus(available=audio_available, reason=audio_reason),
            visual=CapabilityStatus(available=visual_available, reason=visual_reason),
        ),
    )


@router.get(
    "/health/live",
    response_model=LivenessResponse,
    summary="Liveness probe confirming process is running",
)
async def get_liveness(
    settings: Settings = Depends(get_settings),
) -> LivenessResponse:
    """Confirm the API process is alive without probing external dependencies."""
    return LivenessResponse(
        status="alive",
        service=settings.app_name,
        version=settings.app_version,
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe verifying database and storage dependencies",
)
def get_readiness(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    """Verify configured database and storage dependencies without exposing secrets."""
    checks: dict[str, str] = {"database": "unavailable", "storage": "unavailable"}

    try:
        repo_override = request.app.dependency_overrides.get(get_video_repository)
        repository: VideoRepository = (
            repo_override()
            if repo_override is not None
            else get_video_repository(request=request, settings=settings)
        )
        repository.ping()
        checks["database"] = "ok"
    except Exception as exc:
        logger.warning("Readiness database check failed: %s", exc.__class__.__name__)
        checks["database"] = "unavailable"

    try:
        storage_override = request.app.dependency_overrides.get(get_storage_adapter)
        storage: StorageAdapter = (
            storage_override()
            if storage_override is not None
            else get_storage_adapter(settings=settings)
        )
        storage.check_readiness()
        checks["storage"] = "ok"
    except Exception as exc:
        logger.warning("Readiness storage check failed: %s", exc.__class__.__name__)
        checks["storage"] = "unavailable"

    all_ready = all(val == "ok" for val in checks.values())
    payload = ReadinessResponse(
        status="ready" if all_ready else "not_ready",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env.value,
        timestamp=datetime.now(timezone.utc),
        checks=checks,
    )
    return JSONResponse(
        status_code=status.HTTP_200_OK if all_ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload.model_dump(mode="json"),
    )
