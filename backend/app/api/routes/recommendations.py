"""Endpoints for optional culinary preferences and activity-driven AI recommendations."""

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import (
    enforce_ai_rate_limit,
    get_current_verified_user,
    get_recommendation_service,
    verify_csrf_for_cookie_request,
)
from app.schemas.auth import AuthenticatedUser
from app.schemas.recommendations import (
    CulinaryPreferences,
    CulinaryPreferencesUpdate,
    RecommendationsResponse,
)
from app.services.recommendation_service import RecommendationService

router = APIRouter(tags=["recommendations"])


@router.get(
    "/preferences",
    response_model=CulinaryPreferences,
    summary="Retrieve optional saved culinary preferences",
)
def get_preferences(
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    recommendation_service: RecommendationService = Depends(get_recommendation_service),
) -> CulinaryPreferences:
    """Return user-provided dietary tags, excluded ingredients, and cuisine preferences."""
    return recommendation_service.get_preferences(user_id=current_user.user_id)


@router.put(
    "/preferences",
    response_model=CulinaryPreferences,
    dependencies=[Depends(verify_csrf_for_cookie_request)],
    summary="Save optional culinary preferences and exclusions",
)
def update_preferences(
    payload: CulinaryPreferencesUpdate,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    recommendation_service: RecommendationService = Depends(get_recommendation_service),
) -> CulinaryPreferences:
    """Persist user-supplied dietary tags, exclusions, and preferred cuisines."""
    return recommendation_service.update_preferences(
        payload, user_id=current_user.user_id
    )


@router.delete(
    "/preferences",
    response_model=CulinaryPreferences,
    dependencies=[Depends(verify_csrf_for_cookie_request)],
    summary="Clear all saved culinary preferences",
)
def clear_preferences(
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    recommendation_service: RecommendationService = Depends(get_recommendation_service),
) -> CulinaryPreferences:
    """Clear stored user preferences and return empty defaults."""
    return recommendation_service.clear_preferences(user_id=current_user.user_id)


@router.get(
    "/recommendations",
    response_model=RecommendationsResponse,
    dependencies=[Depends(enforce_ai_rate_limit)],
    summary="Generate or return cached activity-based AI recipe recommendations",
)
def get_dashboard_recommendations(
    refresh: bool = Query(default=False),
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    recommendation_service: RecommendationService = Depends(get_recommendation_service),
) -> RecommendationsResponse:
    """Return workspace recommendations grounded strictly in the current user's history."""
    return recommendation_service.get_dashboard_recommendations(
        user_id=current_user.user_id, refresh=refresh
    )


@router.get(
    "/videos/{video_id}/recommendations",
    response_model=RecommendationsResponse,
    dependencies=[Depends(enforce_ai_rate_limit)],
    summary="Generate or return similar and related dish recommendations for a video",
)
def get_video_recommendations(
    video_id: str,
    refresh: bool = Query(default=False),
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    recommendation_service: RecommendationService = Depends(get_recommendation_service),
) -> RecommendationsResponse:
    """Return similar recipes and related dishes anchored to a user-owned video."""
    return recommendation_service.get_video_recommendations(
        video_id, user_id=current_user.user_id, refresh=refresh
    )
