"""Provider-agnostic AI recipe recommendation adapter contract."""

from typing import Protocol

from app.schemas.recommendations import (
    CulinaryPreferences,
    GeminiRecommendationBatchDraft,
)


class RecommendationAdapter(Protocol):
    """Contract for AI providers generating activity-grounded dish recommendations."""

    provider_name: str
    model_name: str

    def validate_configuration(self) -> None:
        """Verify API credentials and model configuration."""
        ...

    def generate_recommendations(
        self,
        *,
        scope: str,
        usable_history: list[dict],
        recurring_ingredients: list[dict],
        recent_searches: list[dict],
        preferences: CulinaryPreferences,
        focus_video_id: str | None = None,
    ) -> GeminiRecommendationBatchDraft:
        """Generate structured dish recommendations strictly grounded in real activity context."""
        ...
