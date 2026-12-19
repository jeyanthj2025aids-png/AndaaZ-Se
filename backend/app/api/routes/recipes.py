"""Endpoints for starting and retrieving Phase 6 AI recipe synthesis."""

from fastapi import APIRouter, BackgroundTasks, Depends, status

from app.api.dependencies import (
    enforce_ai_rate_limit,
    get_current_verified_user,
    get_recipe_synthesis_service,
    verify_csrf_for_cookie_request,
)
from app.schemas.auth import AuthenticatedUser
from app.schemas.recipe import (
    RecipeSynthesisResponse,
    RecipeTranslationRequest,
    RecipeTranslationResponse,
)
from app.services.recipe_service import RecipeSynthesisService

router = APIRouter(prefix="/videos", tags=["recipes"])


@router.post(
    "/{video_id}/synthesize-recipe",
    response_model=RecipeSynthesisResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(verify_csrf_for_cookie_request),
        Depends(enforce_ai_rate_limit),
    ],
    summary="Synthesize a structured recipe from completed visual and audio analysis",
)
def start_recipe_synthesis(
    video_id: str,
    background_tasks: BackgroundTasks,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    recipe_service: RecipeSynthesisService = Depends(get_recipe_synthesis_service),
) -> RecipeSynthesisResponse:
    """Validate ownership & analysis evidence and queue Gemini recipe synthesis."""
    return recipe_service.start_recipe_synthesis(
        video_id, background_tasks, user_id=current_user.user_id
    )


@router.get(
    "/{video_id}/recipe",
    response_model=RecipeSynthesisResponse,
    summary="Retrieve structured recipe synthesis status and recipe output",
)
def get_recipe(
    video_id: str,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    recipe_service: RecipeSynthesisService = Depends(get_recipe_synthesis_service),
) -> RecipeSynthesisResponse:
    """Return persisted recipe synthesis status, structured recipe, and any errors."""
    return recipe_service.get_recipe(video_id, user_id=current_user.user_id)


@router.post(
    "/{video_id}/translate-recipe",
    response_model=RecipeTranslationResponse,
    dependencies=[
        Depends(verify_csrf_for_cookie_request),
        Depends(enforce_ai_rate_limit),
    ],
    summary="Translate an existing synthesized recipe into a supported language",
)
def translate_recipe(
    video_id: str,
    payload: RecipeTranslationRequest,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
    recipe_service: RecipeSynthesisService = Depends(get_recipe_synthesis_service),
) -> RecipeTranslationResponse:
    """Translate a user-owned completed recipe with SQLite caching."""
    return recipe_service.translate_recipe(
        video_id, payload.target_language, user_id=current_user.user_id
    )
