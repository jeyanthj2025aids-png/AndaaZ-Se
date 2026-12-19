"""Endpoints for Dashboard overview metrics, activity history, and video thumbnails."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from app.api.dependencies import get_current_verified_user, get_dashboard_service
from app.schemas.auth import AuthenticatedUser
from app.schemas.dashboard import DashboardResponse
from app.services.dashboard_service import DashboardService

router = APIRouter(tags=["dashboard"])


@router.get(
    "/dashboard",
    response_model=DashboardResponse,
    summary="Retrieve workspace statistics and paginated cooking video activity history",
)
def get_dashboard(
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=120),
    status: str | None = Query(default=None, max_length=30),
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    dashboard_service: DashboardService = Depends(get_dashboard_service),
) -> DashboardResponse:
    """Return real summary metrics and paginated video analysis history for the current user."""
    return dashboard_service.get_dashboard(
        user_id=current_user.user_id,
        limit=limit,
        offset=offset,
        search=search,
        status_filter=status,
    )


@router.get(
    "/videos/{video_id}/thumbnail",
    summary="Serve first extracted cooking frame JPEG as a video thumbnail",
)
def get_video_thumbnail(
    video_id: str,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    dashboard_service: DashboardService = Depends(get_dashboard_service),
) -> FileResponse:
    """Stream an existing extracted JPEG frame owned by current_user."""
    thumb_path = dashboard_service.resolve_thumbnail_path(
        video_id, user_id=current_user.user_id
    )
    return FileResponse(path=thumb_path, media_type="image/jpeg")
