"""Video upload and metadata endpoints."""

from fastapi import APIRouter, Depends, File, UploadFile, status

from app.api.dependencies import (
    enforce_upload_rate_limit,
    get_current_verified_user,
    get_video_upload_service,
    verify_csrf_for_cookie_request,
)
from app.schemas.auth import AuthenticatedUser
from app.schemas.video import VideoUploadResponse
from app.services.upload_service import VideoUploadService

router = APIRouter(prefix="/videos", tags=["videos"])


@router.post(
    "/upload",
    response_model=VideoUploadResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(verify_csrf_for_cookie_request),
        Depends(enforce_upload_rate_limit),
    ],
    summary="Upload and validate a cooking video",
)
async def upload_video(
    file: UploadFile = File(..., description="Cooking video file (MP4, MOV, or WebM)."),
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    upload_service: VideoUploadService = Depends(get_video_upload_service),
) -> VideoUploadResponse:
    """Validate an uploaded video by content and size, store it, and persist metadata."""
    return await upload_service.upload_video(file, user_id=current_user.user_id)


@router.get(
    "/{video_id}",
    response_model=VideoUploadResponse,
    summary="Retrieve uploaded video metadata",
)
def get_video_metadata(
    video_id: str,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    upload_service: VideoUploadService = Depends(get_video_upload_service),
) -> VideoUploadResponse:
    """Return stored metadata for a user-owned video without exposing internal paths."""
    return upload_service.get_video(video_id, user_id=current_user.user_id)


@router.delete(
    "/{video_id}",
    dependencies=[Depends(verify_csrf_for_cookie_request)],
    summary="Delete a user-owned cooking video and its generated artifacts",
)
def delete_video(
    video_id: str,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    upload_service: VideoUploadService = Depends(get_video_upload_service),
) -> dict[str, str]:
    """Delete video metadata, raw upload, and processed files for the authenticated owner."""
    return upload_service.delete_video(video_id, user_id=current_user.user_id)
