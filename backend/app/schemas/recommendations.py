"""Pydantic schemas for AI-powered recipe recommendations, search history, and dietary preferences."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class CulinaryPreferences(BaseModel):
    """Explicit user-provided dietary tags, exclusions, and cuisine preferences."""

    dietary_tags: list[str] = Field(default_factory=list)
    excluded_ingredients: list[str] = Field(default_factory=list)
    preferred_cuisines: list[str] = Field(default_factory=list)
    updated_at: datetime | None = None


class CulinaryPreferencesUpdate(BaseModel):
    """Request body for PUT /api/preferences."""

    dietary_tags: list[str] = Field(default_factory=list, max_length=20)
    excluded_ingredients: list[str] = Field(default_factory=list, max_length=30)
    preferred_cuisines: list[str] = Field(default_factory=list, max_length=20)


class SearchHistoryRecord(BaseModel):
    """Persisted user search query recorded inside Andaaz Se."""

    user_id: str | None = None
    query: str = Field(min_length=1)
    normalized_query: str = Field(min_length=1)
    searched_at: datetime


class RecommendationCategory(str, Enum):
    """Supported recommendation groupings across Dashboard and Discover."""

    RECOMMENDED_FOR_YOU = "recommended_for_you"
    INGREDIENT_BASED = "ingredient_based"
    SIMILAR_RECIPE = "similar_recipe"
    RELATED_HISTORY = "related_history"


class GeminiRecommendedDishDraft(BaseModel):
    """Raw structured recommendation draft returned by Gemini before DB & safety verification."""

    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    category: RecommendationCategory
    matched_historical_ingredients: list[str] = Field(default_factory=list)
    suggested_dish_ingredients: list[str] = Field(default_factory=list)
    matched_search_queries: list[str] = Field(default_factory=list)
    reason: str = Field(min_length=1)
    source_video_ids: list[str] = Field(default_factory=list)
    related_recipe_id: str | None = None
    cooking_style: str | None = None
    estimated_difficulty: str | None = None
    exclusions_verified: bool = True


class GeminiRecommendationBatchDraft(BaseModel):
    """Container returned directly by Gemini JSON schema."""

    recommendations: list[GeminiRecommendedDishDraft] = Field(default_factory=list)


class RecommendedDish(BaseModel):
    """Verified, traceable dish recommendation safe for frontend rendering."""

    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    category: RecommendationCategory
    matched_historical_ingredients: list[str] = Field(default_factory=list)
    suggested_dish_ingredients: list[str] = Field(default_factory=list)
    matched_search_queries: list[str] = Field(default_factory=list)
    reason: str = Field(min_length=1)
    source_video_ids: list[str] = Field(default_factory=list)
    source_titles: list[str] = Field(default_factory=list)
    related_recipe_id: str | None = None
    cooking_style: str | None = None
    estimated_difficulty: str | None = None


class RecommendationCacheRecord(BaseModel):
    """Cached recommendation bundle keyed cleanly per user and scope in SQLite."""

    user_id: str | None = None
    cache_key: str
    scope: str
    context_hash: str
    provider: str = "gemini"
    model_name: str
    recommendations: list[RecommendedDish] = Field(default_factory=list)
    based_on_videos_count: int = Field(default=0, ge=0)
    based_on_recipes_count: int = Field(default=0, ge=0)
    based_on_ingredients_count: int = Field(default=0, ge=0)
    recent_searches_used: list[str] = Field(default_factory=list)
    preferences_applied: bool = False
    generated_at: datetime


class RecommendationsResponse(BaseModel):
    """Public API response for GET /api/recommendations and GET /api/videos/{id}/recommendations."""

    scope: str
    provider: str = "gemini"
    model_name: str | None = None
    cached: bool = False
    based_on_videos_count: int = Field(default=0, ge=0)
    based_on_recipes_count: int = Field(default=0, ge=0)
    based_on_ingredients_count: int = Field(default=0, ge=0)
    recent_searches_used: list[str] = Field(default_factory=list)
    preferences_applied: bool = False
    generated_at: datetime | None = None
    recommendations: list[RecommendedDish] = Field(default_factory=list)
    empty_reason: str | None = None
