"""Endpoints for starting and retrieving Gemini visual analysis of video frames."""

from fastapi import APIRouter, BackgroundTasks, Depends, status

from app.api.dependencies import (
    enforce_ai_rate_limit,
    get_current_verified_user,
    get_visual_analysis_service,
    verify_csrf_for_cookie_request,
)
from app.schemas.auth import AuthenticatedUser
from app.schemas.vision import VisualAnalysisResponse
from app.services.vision_service import VisualAnalysisService

router = APIRouter(prefix="/videos", tags=["visual-analysis"])


@router.post(
    "/{video_id}/analyze-visuals",
    response_model=VisualAnalysisResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(verify_csrf_for_cookie_request),
        Depends(enforce_ai_rate_limit),
    ],
    summary="Start Gemini visual analysis on extracted video frames",
)
def start_visual_analysis(
    video_id: str,
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    vision_service: VisualAnalysisService = Depends(get_visual_analysis_service),
) -> VisualAnalysisResponse:
    """Validate extracted frames & ownership and queue Gemini frame-by-frame analysis."""
    return vision_service.start_visual_analysis(
        video_id, background_tasks, user_id=current_user.user_id
    )


@router.get(
    "/{video_id}/visual-analysis",
    response_model=VisualAnalysisResponse,
    summary="Retrieve Gemini visual analysis status and structured frame results",
)
def get_visual_analysis(
    video_id: str,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    vision_service: VisualAnalysisService = Depends(get_visual_analysis_service),
) -> VisualAnalysisResponse:
    """Return persisted visual analysis status, analyzed frame count, results, and errors."""
    return vision_service.get_visual_analysis(video_id, user_id=current_user.user_id)
