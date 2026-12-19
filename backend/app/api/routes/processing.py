"""Endpoints for starting and inspecting FFmpeg/FFprobe media processing."""

from fastapi import APIRouter, BackgroundTasks, Depends, status

from app.api.dependencies import (
    get_current_verified_user,
    get_media_processing_service,
    verify_csrf_for_cookie_request,
)
from app.schemas.auth import AuthenticatedUser
from app.schemas.media import MediaProcessingResponse
from app.services.processing_service import MediaProcessingService

router = APIRouter(prefix="/videos", tags=["processing"])


@router.post(
    "/{video_id}/process",
    response_model=MediaProcessingResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_csrf_for_cookie_request)],
    summary="Start media metadata, audio extraction, and frame sampling",
)
def start_video_processing(
    video_id: str,
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    processing_service: MediaProcessingService = Depends(get_media_processing_service),
) -> MediaProcessingResponse:
    """Queue media processing for a user-owned video."""
    return processing_service.start_processing(
        video_id, background_tasks, user_id=current_user.user_id
    )


@router.get(
    "/{video_id}/processing",
    response_model=MediaProcessingResponse,
    summary="Get current media processing status and extracted outputs",
)
def get_video_processing_status(
    video_id: str,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    processing_service: MediaProcessingService = Depends(get_media_processing_service),
) -> MediaProcessingResponse:
    """Return persisted processing state, metadata, audio status, and frame count."""
    return processing_service.get_processing_status(
        video_id, user_id=current_user.user_id
    )
