"""Google Gemini AI recipe recommendation adapter reusing shared Gemini client."""

import json

from google import genai

from app.core.config import Settings
from app.core.gemini import (
    create_gemini_client,
    generate_structured_with_gemini,
    validate_gemini_configuration,
)
from app.schemas.recommendations import (
    CulinaryPreferences,
    GeminiRecommendationBatchDraft,
)

_RECOMMENDATION_SYSTEM_INSTRUCTION = (
    "You are an expert culinary advisor for Andaaz Se. Generate structured, "
    "personalized cooking dish recommendations strictly grounded in the supplied "
    "USER_ACTIVITY_JSON (all analyzed videos, completed recipes, confirmed ingredients, "
    "in-app search queries, and optional saved dietary preferences).\n"
    "Strict rules:\n"
    "1. NEVER invent historical videos, video_ids, recipe_ids, or searches not present in USER_ACTIVITY_JSON.\n"
    "2. ALWAYS reference real source_video_ids from USER_ACTIVITY_JSON and set related_recipe_id "
    "to an existing recipe_id from USER_ACTIVITY_JSON when relating to a historical dish (or null).\n"
    "3. Suggest GENUINELY NEW or complementary dishes — NEVER simply repeat an existing dish_title "
    "as a new suggestion.\n"
    "4. Clearly separate matched_historical_ingredients (ONLY ingredients confirmed in the user's "
    "videos/recipes) from suggested_dish_ingredients (new dish recipe ideas). Never pretend suggested "
    "ingredients were detected in a video.\n"
    "5. Consider ALL analyzed videos collectively rather than only the most recent video, plus "
    "recurring ingredients and recent in-app search queries (if any exist).\n"
    "6. Explain clearly in 'reason' WHICH real user dishes (by dish_title, never raw video_id or "
    "recipe_id UUID strings), ingredients, or searches inspired the suggestion.\n"
    "7. STRICT DIETARY COMPLIANCE: Respect every item in preferences.dietary_tags, "
    "preferences.excluded_ingredients, and preferences.preferred_cuisines. Never assume unstated "
    "allergies or diets. Set exclusions_verified=true ONLY if every ingredient in the dish avoids "
    "every item in preferences.excluded_ingredients (including derived forms/derivatives). "
    "Do not output a dish if unsure whether it violates an exclusion.\n"
    "8. For scope='dashboard', include diverse categories across 'recommended_for_you', "
    "'ingredient_based', and 'related_history'. For video-anchored scope, focus on 'similar_recipe' and 'related_history'."
)


class GeminiRecommendationAdapter:
    """Generates structured activity-driven dish recommendations via Gemini."""

    provider_name = "gemini"

    def __init__(
        self,
        settings: Settings,
        *,
        client: genai.Client | None = None,
        retry_delays: tuple[float, ...] = (1.5, 3.0),
    ) -> None:
        self.settings = settings
        self.model_name = settings.gemini_model
        self._client = client
        self._retry_delays = retry_delays

    def validate_configuration(self) -> None:
        """Ensure GEMINI_API_KEY is configured before requesting AI recommendations."""
        validate_gemini_configuration(self.settings, client=self._client)

    def _get_client(self) -> genai.Client:
        if self._client is not None:
            return self._client
        self._client = create_gemini_client(self.settings)
        return self._client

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
        """Invoke Gemini to generate grounded, preference-compliant recommendations."""
        context_bundle = {
            "scope": scope,
            "focus_video_id": focus_video_id,
            "usable_analyzed_videos_count": len(usable_history),
            "analyzed_videos_history": usable_history,
            "recurring_confirmed_ingredients": recurring_ingredients,
            "recorded_in_app_searches": recent_searches,
            "explicit_user_preferences": {
                "dietary_tags": preferences.dietary_tags,
                "excluded_ingredients": preferences.excluded_ingredients,
                "preferred_cuisines": preferences.preferred_cuisines,
            },
        }

        target_instruction = (
            "Generate 3 to 5 recommendations anchored specifically to focus_video_id using categories "
            "'similar_recipe' and 'related_history', while leveraging cross-video patterns and searches."
            if focus_video_id
            else "Generate 4 to 6 workspace recommendations across 'recommended_for_you', "
            "'ingredient_based', and 'related_history' based collectively on ALL analyzed videos, "
            "recurring ingredients, recorded searches, and saved preferences."
        )

        prompt = (
            f"{target_instruction}\n"
            "Do not repeat existing dish_title values verbatim. "
            "Only cite video_id/recipe_id/ingredients actually present in USER_ACTIVITY_JSON.\n\n"
            f"USER_ACTIVITY_JSON:\n{json.dumps(context_bundle, ensure_ascii=False)}"
        )

        return generate_structured_with_gemini(
            client=self._get_client(),
            model_name=self.model_name,
            prompt=prompt,
            system_instruction=_RECOMMENDATION_SYSTEM_INSTRUCTION,
            schema_cls=GeminiRecommendationBatchDraft,
            temperature=0.25,
            retry_delays=self._retry_delays,
            context_label=f"recipe recommendations ({scope})",
            action_label="recipe recommendations",
        )
