"""Dependency wiring for storage, repositories, and services."""

import hmac

from fastapi import Depends, Request, status

from app.adapters.email import EmailAdapter, SMTPEmailAdapter
from app.adapters.recipe import GeminiRecipeAdapter, RecipeSynthesisAdapter
from app.adapters.recommendations import (
    GeminiRecommendationAdapter,
    RecommendationAdapter,
)
from app.adapters.repository import (
    PostgresVideoRepository,
    SQLiteVideoRepository,
    VideoRepository,
)
from app.adapters.storage import LocalStorageAdapter, S3StorageAdapter, StorageAdapter
from app.adapters.transcription import (
    AmazonTranscribeAdapter,
    AssemblyAITranscribeAdapter,
    TranscriptionAdapter,
)
from app.adapters.vision import (
    CloudflareVisionAdapter,
    GeminiVisionAdapter,
    GroqVisionAdapter,
    VisionAdapter,
)
from app.core.config import (
    AIProvider,
    RepositoryBackend,
    STTProvider,
    Settings,
    StorageBackend,
    VisionProvider,
    get_settings,
)
from app.core.exceptions import AppError
from app.core.security import PersistentRateLimiter, hash_rate_limit_identifier
from app.schemas.auth import AuthenticatedUser
from app.services.auth_service import AuthService
from app.services.dashboard_service import DashboardService
from app.services.processing_service import MediaProcessingService
from app.services.recipe_service import RecipeSynthesisService
from app.services.recommendation_service import RecommendationService
from app.services.transcription_service import TranscriptionService
from app.services.upload_service import VideoUploadService
from app.services.vision_service import VisualAnalysisService


def get_storage_adapter(settings: Settings = Depends(get_settings)) -> StorageAdapter:
    """Resolve the configured StorageAdapter implementation."""
    if settings.storage_backend == StorageBackend.LOCAL:
        return LocalStorageAdapter(
            base_dir=settings.local_storage_dir,
            processing_dir=settings.processing_storage_dir,
        )
    if settings.storage_backend in {StorageBackend.S3, StorageBackend.R2}:
        return S3StorageAdapter(settings=settings)
    raise AppError(
        f"Storage backend '{settings.storage_backend.value}' is not yet implemented.",
        code="unsupported_storage_backend",
        status_code=501,
    )


def get_video_repository(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> VideoRepository:
    """Resolve the configured VideoRepository implementation."""
    if settings.repository_backend == RepositoryBackend.SQLITE:
        repository = SQLiteVideoRepository(db_path=settings.sqlite_db_path)
        repository.initialize()
        return repository
    if settings.repository_backend == RepositoryBackend.POSTGRESQL:
        repository = getattr(request.app.state, "postgres_repository", None)
        if repository is None:
            repository = PostgresVideoRepository(dsn=settings.effective_database_url)
            repository.initialize()
            request.app.state.postgres_repository = repository
        return repository
    raise AppError(
        f"Repository backend '{settings.repository_backend.value}' is not yet implemented.",
        code="unsupported_repository_backend",
        status_code=501,
    )


def get_video_upload_service(
    storage: StorageAdapter = Depends(get_storage_adapter),
    repository: VideoRepository = Depends(get_video_repository),
    settings: Settings = Depends(get_settings),
) -> VideoUploadService:
    """Construct VideoUploadService with injected storage and repository adapters."""
    return VideoUploadService(
        storage=storage,
        repository=repository,
        settings=settings,
    )


def get_media_processing_service(
    storage: StorageAdapter = Depends(get_storage_adapter),
    repository: VideoRepository = Depends(get_video_repository),
    settings: Settings = Depends(get_settings),
) -> MediaProcessingService:
    """Construct MediaProcessingService with injected storage and repository adapters."""
    return MediaProcessingService(
        storage=storage,
        repository=repository,
        settings=settings,
    )


def get_transcription_adapter(
    settings: Settings = Depends(get_settings),
) -> TranscriptionAdapter:
    """Resolve the configured TranscriptionAdapter implementation."""
    if settings.stt_provider == STTProvider.AWS_TRANSCRIBE:
        return AmazonTranscribeAdapter(settings=settings)
    if settings.stt_provider == STTProvider.ASSEMBLYAI:
        return AssemblyAITranscribeAdapter(settings=settings)
    raise AppError(
        f"Speech-to-text provider '{settings.stt_provider.value}' is not supported.",
        code="unsupported_stt_provider",
        status_code=501,
    )


def get_transcription_service(
    storage: StorageAdapter = Depends(get_storage_adapter),
    repository: VideoRepository = Depends(get_video_repository),
    adapter: TranscriptionAdapter = Depends(get_transcription_adapter),
    settings: Settings = Depends(get_settings),
) -> TranscriptionService:
    """Construct TranscriptionService with injected repository, storage, and STT adapter."""
    return TranscriptionService(
        repository=repository,
        adapter=adapter,
        settings=settings,
        storage=storage,
    )


def get_vision_adapter(settings: Settings = Depends(get_settings)) -> VisionAdapter:
    """Resolve the configured VisionAdapter implementation."""
    if settings.vision_provider == VisionProvider.GEMINI:
        return GeminiVisionAdapter(settings=settings)
    if settings.vision_provider == VisionProvider.GROQ:
        return GroqVisionAdapter(settings=settings)
    if settings.vision_provider == VisionProvider.CLOUDFLARE:
        return CloudflareVisionAdapter(settings=settings)
    raise AppError(
        f"Vision provider '{settings.vision_provider.value}' is not supported for vision analysis.",
        code="unsupported_vision_provider",
        status_code=501,
    )


def get_visual_analysis_service(
    storage: StorageAdapter = Depends(get_storage_adapter),
    repository: VideoRepository = Depends(get_video_repository),
    adapter: VisionAdapter = Depends(get_vision_adapter),
    settings: Settings = Depends(get_settings),
) -> VisualAnalysisService:
    """Construct VisualAnalysisService with injected repository, storage, and vision adapter."""
    return VisualAnalysisService(
        repository=repository,
        adapter=adapter,
        settings=settings,
        storage=storage,
    )


def get_recipe_synthesis_adapter(
    settings: Settings = Depends(get_settings),
) -> RecipeSynthesisAdapter:
    """Resolve the configured RecipeSynthesisAdapter implementation."""
    if settings.ai_provider == AIProvider.GEMINI:
        return GeminiRecipeAdapter(settings=settings)
    raise AppError(
        f"AI provider '{settings.ai_provider.value}' is not supported for recipe synthesis.",
        code="unsupported_ai_provider",
        status_code=501,
    )


def get_recipe_synthesis_service(
    repository: VideoRepository = Depends(get_video_repository),
    adapter: RecipeSynthesisAdapter = Depends(get_recipe_synthesis_adapter),
    settings: Settings = Depends(get_settings),
) -> RecipeSynthesisService:
    """Construct RecipeSynthesisService with injected repository and synthesis adapter."""
    return RecipeSynthesisService(
        repository=repository,
        adapter=adapter,
        settings=settings,
    )


def get_dashboard_service(
    storage: StorageAdapter = Depends(get_storage_adapter),
    repository: VideoRepository = Depends(get_video_repository),
    settings: Settings = Depends(get_settings),
) -> DashboardService:
    """Construct DashboardService with injected repository, storage, and settings."""
    return DashboardService(repository=repository, settings=settings, storage=storage)


def get_recommendation_adapter(
    settings: Settings = Depends(get_settings),
) -> RecommendationAdapter:
    """Resolve the configured RecommendationAdapter implementation."""
    if settings.ai_provider == AIProvider.GEMINI:
        return GeminiRecommendationAdapter(settings=settings)
    raise AppError(
        f"AI provider '{settings.ai_provider.value}' is not supported for recommendations.",
        code="unsupported_ai_provider",
        status_code=501,
    )


def get_recommendation_service(
    repository: VideoRepository = Depends(get_video_repository),
    adapter: RecommendationAdapter = Depends(get_recommendation_adapter),
    settings: Settings = Depends(get_settings),
) -> RecommendationService:
    """Construct RecommendationService with injected repository and AI adapter."""
    return RecommendationService(
        repository=repository,
        adapter=adapter,
        settings=settings,
    )


ACCESS_COOKIE_NAME = "andaaz_access"
REFRESH_COOKIE_NAME = "andaaz_refresh"
CSRF_COOKIE_NAME = "andaaz_csrf"


def get_email_adapter(settings: Settings = Depends(get_settings)) -> EmailAdapter:
    """Resolve the configured EmailAdapter implementation."""
    return SMTPEmailAdapter(settings=settings)


def get_auth_rate_limiter(
    repository: VideoRepository = Depends(get_video_repository),
    settings: Settings = Depends(get_settings),
) -> PersistentRateLimiter:
    """Provide a shared DB-backed rate limiter across workers for auth routes."""
    return PersistentRateLimiter(
        repository=repository,
        max_attempts=settings.auth_login_max_attempts,
        window_seconds=settings.auth_login_window_seconds,
    )


def get_auth_service(
    repository: VideoRepository = Depends(get_video_repository),
    email_adapter: EmailAdapter = Depends(get_email_adapter),
    settings: Settings = Depends(get_settings),
    rate_limiter: PersistentRateLimiter = Depends(get_auth_rate_limiter),
) -> AuthService:
    """Construct AuthService with injected repository, email adapter, and shared rate limiter."""
    return AuthService(
        repository=repository,
        email_adapter=email_adapter,
        settings=settings,
        rate_limiter=rate_limiter,
    )


def _extract_access_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization") or ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
    return cookie_token.strip() if cookie_token else None


def verify_csrf_for_cookie_request(request: Request) -> None:
    """Require double-submit CSRF token when browser cookies carry session credentials."""
    has_auth_cookie = bool(
        request.cookies.get(ACCESS_COOKIE_NAME)
        or request.cookies.get(REFRESH_COOKIE_NAME)
    )
    if not has_auth_cookie:
        return
    cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME) or ""
    header_csrf = request.headers.get("X-CSRF-Token") or ""
    if (
        not cookie_csrf
        or not header_csrf
        or not hmac.compare_digest(cookie_csrf, header_csrf)
    ):
        raise AppError(
            "CSRF validation failed for cookie-authenticated request.",
            code="csrf_validation_failed",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def get_current_user(
    request: Request,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthenticatedUser:
    """Resolve authenticated user from HttpOnly cookie or Bearer JWT (session active check)."""
    raw_token = _extract_access_token(request)
    if not raw_token:
        raise AppError(
            "Authentication required. Please sign in.",
            code="unauthorized",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return auth_service.authenticate_access_token(raw_token, require_verified=False)


def get_current_verified_user(
    request: Request,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthenticatedUser:
    """Resolve authenticated user and enforce verified email ownership."""
    raw_token = _extract_access_token(request)
    if not raw_token:
        raise AppError(
            "Authentication required. Please sign in.",
            code="unauthorized",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return auth_service.authenticate_access_token(raw_token, require_verified=True)


def enforce_upload_rate_limit(
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    repository: VideoRepository = Depends(get_video_repository),
    settings: Settings = Depends(get_settings),
) -> None:
    """Enforce shared persistent rate limiting on video upload requests per user."""
    limiter = PersistentRateLimiter(
        repository=repository,
        max_attempts=settings.upload_rate_limit_max_requests,
        window_seconds=settings.upload_rate_limit_window_seconds,
    )
    hashed_user = hash_rate_limit_identifier(
        current_user.user_id,
        pepper=settings.effective_auth_token_pepper,
    )
    allowed, retry_after = limiter.consume(f"upload:user:{hashed_user}")
    if not allowed:
        retry = max(1, int(retry_after or 1))
        raise AppError(
            "Too many upload requests. Please wait briefly before uploading another video.",
            code="rate_limit_exceeded",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"retry_after_seconds": retry},
            headers={"Retry-After": str(retry)},
        )


def enforce_ai_rate_limit(
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    repository: VideoRepository = Depends(get_video_repository),
    settings: Settings = Depends(get_settings),
) -> None:
    """Enforce shared persistent rate limiting on expensive AI & STT endpoints per user."""
    limiter = PersistentRateLimiter(
        repository=repository,
        max_attempts=settings.ai_rate_limit_max_requests,
        window_seconds=settings.ai_rate_limit_window_seconds,
    )
    hashed_user = hash_rate_limit_identifier(
        current_user.user_id,
        pepper=settings.effective_auth_token_pepper,
    )
    allowed, retry_after = limiter.consume(f"ai:user:{hashed_user}")
    if not allowed:
        retry = max(1, int(retry_after or 1))
        raise AppError(
            "Too many AI analysis requests. Please wait briefly and try again.",
            code="rate_limit_exceeded",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"retry_after_seconds": retry},
            headers={"Retry-After": str(retry)},
        )
