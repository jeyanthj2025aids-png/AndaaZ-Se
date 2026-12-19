"""AI recommendation provider adapters."""

from app.adapters.recommendations.base import RecommendationAdapter
from app.adapters.recommendations.gemini_recommendations import (
    GeminiRecommendationAdapter,
)

__all__ = ["RecommendationAdapter", "GeminiRecommendationAdapter"]
