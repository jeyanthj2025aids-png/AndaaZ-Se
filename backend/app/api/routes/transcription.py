"""Endpoints for starting and inspecting speech-to-text transcription jobs."""

from fastapi import APIRouter, BackgroundTasks, Body, Depends, status

from app.api.dependencies import (
    enforce_ai_rate_limit,
    get_current_verified_user,
    get_transcription_service,
    verify_csrf_for_cookie_request,
)
from app.schemas.auth import AuthenticatedUser
from app.schemas.transcription import (
    StartTranscriptionRequest,
    TranscriptionResponse,
)
from app.services.transcription_service import TranscriptionService

router = APIRouter(prefix="/videos", tags=["transcription"])


@router.post(
    "/{video_id}/transcribe",
    response_model=TranscriptionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(verify_csrf_for_cookie_request),
        Depends(enforce_ai_rate_limit),
    ],
    summary="Start speech-to-text transcription for extracted audio",
)
def start_video_transcription(
    video_id: str,
    background_tasks: BackgroundTasks,
    payload: StartTranscriptionRequest | None = Body(default=None),
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    transcription_service: TranscriptionService = Depends(get_transcription_service),
) -> TranscriptionResponse:
    """Queue asynchronous Amazon Transcribe job using the extracted WAV audio."""
    request_payload = payload or StartTranscriptionRequest()
    return transcription_service.start_transcription(
        video_id,
        user_id=current_user.user_id,
        language_mode=request_payload.language_mode,
        background_tasks=background_tasks,
    )


@router.get(
    "/{video_id}/transcription",
    response_model=TranscriptionResponse,
    summary="Get speech-to-text transcription status and transcript",
)
def get_video_transcription(
    video_id: str,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    transcription_service: TranscriptionService = Depends(get_transcription_service),
) -> TranscriptionResponse:
    """Return persisted transcription status, transcript, segments, and errors."""
    return transcription_service.get_transcription_status(
        video_id, user_id=current_user.user_id
    )
