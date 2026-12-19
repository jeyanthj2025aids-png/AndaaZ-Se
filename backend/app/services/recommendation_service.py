"""Service orchestrating activity-driven, reference-grounded AI recipe recommendations."""

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import re

from fastapi import status

from app.adapters.recommendations.base import RecommendationAdapter
from app.adapters.repository.base import VideoRepository
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.schemas.recommendations import (
    CulinaryPreferences,
    CulinaryPreferencesUpdate,
    RecommendationCacheRecord,
    RecommendedDish,
    RecommendationsResponse,
)

logger = get_logger(__name__)


_UUID_PATTERN = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)


def _sanitize_reason(reason: str, title_by_video: dict[str, str]) -> str:
    """Remove internal video/recipe UUID strings and replace bare IDs with dish titles."""
    cleaned = reason.strip()
    if not cleaned:
        return cleaned

    # Remove parenthetical ID citations like "(video ID <uuid>, recipe ID <uuid>)"
    cleaned = re.sub(
        r"\(\s*(?:(?:focus\s+)?video(?:\s+|_)?id|recipe(?:\s+|_)?id)\s*[:#]?\s*[^)]*?"
        + _UUID_PATTERN.pattern
        + r"[^)]*\)",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )

    def _replace_uuid(match: re.Match[str]) -> str:
        uid = match.group(0)
        return title_by_video.get(uid) or "a previously analyzed dish"

    for vid, title in title_by_video.items():
        cleaned = re.sub(
            rf"(?:(?:focus\s+)?video(?:\s+|_)?id|recipe(?:\s+|_)?id)\s*[:#]?\s*{re.escape(vid)}",
            title,
            cleaned,
            flags=re.IGNORECASE,
        )
    cleaned = re.sub(
        r"(?:(?:focus\s+)?video(?:\s+|_)?id|recipe(?:\s+|_)?id)\s*[:#]?\s*"
        + _UUID_PATTERN.pattern,
        _replace_uuid,
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = _UUID_PATTERN.sub(_replace_uuid, cleaned)
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _normalize_list(items: list[str]) -> list[str]:
    """Trim blanks and preserve unique items case-insensitively."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in items:
        val = (item or "").strip()
        key = val.lower()
        if val and key not in seen:
            seen.add(key)
            cleaned.append(val)
    return cleaned


def _normalize_phrase(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", value.lower())).strip()


def _text_mentions_exclusion(text: str, exclusion: str) -> bool:
    """Detect direct or singular/plural matches for an excluded ingredient."""
    haystack = f" {_normalize_phrase(text)} "
    needle = _normalize_phrase(exclusion)
    if not needle:
        return False
    variants = {needle}
    if needle.endswith("s") and len(needle) > 3:
        variants.add(needle[:-1])
    else:
        variants.add(f"{needle}s")
    if needle.endswith("ies") and len(needle) > 4:
        variants.add(f"{needle[:-3]}y")
    return any(f" {v} " in haystack or v in haystack.split() for v in variants)


class RecommendationService:
    """Builds traceable AI recommendations across ALL usable user analyses, searches, and preferences."""

    def __init__(
        self,
        *,
        repository: VideoRepository,
        adapter: RecommendationAdapter,
        settings: Settings,
    ) -> None:
        self.repository = repository
        self.adapter = adapter
        self.settings = settings

    def get_preferences(self, *, user_id: str) -> CulinaryPreferences:
        """Retrieve explicitly saved optional culinary preferences for user_id."""
        return self.repository.get_preferences(user_id=user_id)

    def update_preferences(
        self, payload: CulinaryPreferencesUpdate, *, user_id: str
    ) -> CulinaryPreferences:
        """Validate, normalize, and store optional culinary preferences for user_id."""
        cleaned = CulinaryPreferences(
            dietary_tags=_normalize_list(payload.dietary_tags),
            excluded_ingredients=_normalize_list(payload.excluded_ingredients),
            preferred_cuisines=_normalize_list(payload.preferred_cuisines),
            updated_at=datetime.now(timezone.utc),
        )
        return self.repository.upsert_preferences(cleaned, user_id=user_id)

    def clear_preferences(self, *, user_id: str) -> CulinaryPreferences:
        """Clear saved dietary preferences for user_id and return empty defaults."""
        return self.repository.clear_preferences(user_id=user_id)

    def _collect_usable_context(self, *, user_id: str) -> tuple[
        list[dict],
        list[dict],
        dict[str, str],
        set[str],
        set[str],
        set[str],
        int,
        int,
    ]:
        """Collect all usable completed visual analyses and recipes owned by user_id."""
        raw_rows = self.repository.list_usable_recommendation_inputs(user_id=user_id)

        usable_history: list[dict] = []
        ingredient_counts: Counter[str] = Counter()
        ingredient_display_name: dict[str, str] = {}
        title_by_video: dict[str, str] = {}
        valid_video_ids: set[str] = set()
        valid_recipe_ids: set[str] = set()
        existing_dish_titles: set[str] = set()
        completed_recipes_count = 0

        for row in raw_rows:
            video_id = row["video_id"]
            recipe_payload = None
            if row["recipe_status"] == "completed" and row["recipe_json"]:
                try:
                    recipe_payload = json.loads(row["recipe_json"])
                except (TypeError, ValueError):
                    recipe_payload = None

            visual_frames: list[dict] = []
            if row["visual_status"] == "completed" and row["visual_results_json"]:
                try:
                    parsed_frames = json.loads(row["visual_results_json"])
                    if isinstance(parsed_frames, list):
                        visual_frames = parsed_frames
                except (TypeError, ValueError):
                    visual_frames = []

            frame_ingredients: list[str] = []
            cooking_actions: list[str] = []
            for frame in visual_frames:
                if not isinstance(frame, dict):
                    continue
                for ing in frame.get("visible_ingredients") or []:
                    name = (ing.get("name") or "").strip()
                    if name:
                        frame_ingredients.append(name)
                for act in frame.get("cooking_actions") or []:
                    action_name = (act.get("action") or "").strip()
                    if action_name:
                        cooking_actions.append(action_name)

            recipe_ingredients: list[str] = []
            dish_title = None
            recipe_description = None
            if isinstance(recipe_payload, dict):
                dish_title = (recipe_payload.get("dish_title") or "").strip() or None
                recipe_description = (
                    recipe_payload.get("short_description") or ""
                ).strip() or None
                for ing in recipe_payload.get("ingredients") or []:
                    name = (ing.get("name") or "").strip()
                    if name:
                        recipe_ingredients.append(name)

            has_usable_recipe = bool(recipe_payload and dish_title)
            has_usable_visuals = bool(frame_ingredients or cooking_actions)
            if not has_usable_recipe and not has_usable_visuals:
                continue

            valid_video_ids.add(video_id)
            if has_usable_recipe and row["recipe_id"]:
                valid_recipe_ids.add(row["recipe_id"])
                completed_recipes_count += 1
            if dish_title:
                existing_dish_titles.add(_normalize_phrase(dish_title))
                title_by_video[video_id] = dish_title
            else:
                title_by_video[video_id] = row["original_filename"]

            combined_video_ings = _normalize_list(
                [*recipe_ingredients, *frame_ingredients]
            )
            for ing_name in combined_video_ings:
                norm_ing = ing_name.lower()
                ingredient_counts[norm_ing] += 1
                ingredient_display_name.setdefault(norm_ing, ing_name)

            usable_history.append(
                {
                    "video_id": video_id,
                    "original_filename": row["original_filename"],
                    "recipe_id": row["recipe_id"] if has_usable_recipe else None,
                    "dish_title": dish_title,
                    "short_description": recipe_description,
                    "ingredients": combined_video_ings,
                    "cooking_actions": _normalize_list(cooking_actions)[:8],
                    "recipe_completed_at": row["recipe_completed_at"],
                    "visual_completed_at": row["visual_completed_at"],
                }
            )

        recurring_ingredients = [
            {"name": ingredient_display_name[norm], "appears_in_videos": count}
            for norm, count in ingredient_counts.most_common(25)
        ]

        return (
            usable_history,
            recurring_ingredients,
            title_by_video,
            valid_video_ids,
            valid_recipe_ids,
            existing_dish_titles,
            completed_recipes_count,
            len(ingredient_counts),
        )

    def _compute_context_hash(
        self,
        *,
        user_id: str,
        scope: str,
        usable_history: list[dict],
        recent_searches: list[dict],
        preferences: CulinaryPreferences,
    ) -> str:
        canonical = {
            "sanitizer_version": 3,
            "user_id": user_id,
            "scope": scope,
            "model_name": self.adapter.model_name,
            "history": [
                {
                    "video_id": entry["video_id"],
                    "recipe_id": entry["recipe_id"],
                    "recipe_completed_at": entry["recipe_completed_at"],
                    "visual_completed_at": entry["visual_completed_at"],
                }
                for entry in sorted(usable_history, key=lambda item: item["video_id"])
            ],
            "searches": recent_searches,
            "preferences": {
                "dietary_tags": sorted(preferences.dietary_tags),
                "excluded_ingredients": sorted(preferences.excluded_ingredients),
                "preferred_cuisines": sorted(preferences.preferred_cuisines),
            },
        }
        encoded = json.dumps(canonical, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    @staticmethod
    def _verify_and_filter_recommendations(
        *,
        drafts,
        valid_video_ids: set[str],
        valid_recipe_ids: set[str],
        existing_dish_titles: set[str],
        known_ingredients_lower: set[str],
        known_searches_lower: set[str],
        title_by_video: dict[str, str],
        excluded_ingredients: list[str],
    ) -> list[RecommendedDish]:
        """Strictly validate references, prevent repeats, and enforce excluded ingredients."""
        verified: list[RecommendedDish] = []
        seen_titles: set[str] = set()

        for draft in drafts:
            norm_title = _normalize_phrase(draft.title)
            if (
                not norm_title
                or norm_title in existing_dish_titles
                or norm_title in seen_titles
            ):
                continue

            # Strict dietary exclusion safety check
            if excluded_ingredients:
                if not draft.exclusions_verified:
                    continue
                searchable_fields = [
                    draft.title,
                    draft.description,
                    draft.reason,
                    *draft.matched_historical_ingredients,
                    *draft.suggested_dish_ingredients,
                ]
                violated = any(
                    _text_mentions_exclusion(field_text, excl)
                    for field_text in searchable_fields
                    for excl in excluded_ingredients
                )
                if violated:
                    continue

            # Strip any hallucinated video/recipe/ingredient/search references
            clean_video_ids = [
                vid for vid in _normalize_list(draft.source_video_ids) if vid in valid_video_ids
            ]
            clean_recipe_id = (
                draft.related_recipe_id
                if draft.related_recipe_id in valid_recipe_ids
                else None
            )
            clean_matched_ings = [
                ing
                for ing in _normalize_list(draft.matched_historical_ingredients)
                if ing.lower() in known_ingredients_lower
                or any(
                    ing.lower() in k or k in ing.lower()
                    for k in known_ingredients_lower
                )
            ]
            clean_searches = [
                q
                for q in _normalize_list(draft.matched_search_queries)
                if q.lower() in known_searches_lower
            ]

            # Strict traceability requirement: must reference real DB data
            if not clean_video_ids and not clean_recipe_id and not clean_matched_ings:
                continue

            seen_titles.add(norm_title)
            verified.append(
                RecommendedDish(
                    title=draft.title.strip(),
                    description=draft.description.strip(),
                    category=draft.category,
                    matched_historical_ingredients=clean_matched_ings,
                    suggested_dish_ingredients=_normalize_list(
                        draft.suggested_dish_ingredients
                    ),
                    matched_search_queries=clean_searches,
                    reason=_sanitize_reason(draft.reason, title_by_video),
                    source_video_ids=clean_video_ids,
                    source_titles=[title_by_video[vid] for vid in clean_video_ids],
                    related_recipe_id=clean_recipe_id,
                    cooking_style=(draft.cooking_style or "").strip() or None,
                    estimated_difficulty=(draft.estimated_difficulty or "").strip()
                    or None,
                )
            )

        return verified

    def _get_scoped_recommendations(
        self,
        *,
        user_id: str,
        scope: str,
        cache_key: str,
        focus_video_id: str | None = None,
        refresh: bool = False,
    ) -> RecommendationsResponse:
        if focus_video_id is not None:
            video = self.repository.get_video(focus_video_id, user_id=user_id)
            if video is None:
                raise AppError(
                    f"Video '{focus_video_id}' was not found.",
                    code="video_not_found",
                    status_code=status.HTTP_404_NOT_FOUND,
                )

        (
            usable_history,
            recurring_ingredients,
            title_by_video,
            valid_video_ids,
            valid_recipe_ids,
            existing_dish_titles,
            completed_recipes_count,
            unique_ingredients_count,
        ) = self._collect_usable_context(user_id=user_id)

        preferences = self.repository.get_preferences(user_id=user_id)
        preferences_applied = bool(
            preferences.dietary_tags
            or preferences.excluded_ingredients
            or preferences.preferred_cuisines
        )

        # Strict Reference-Based Rule 1 & 8: Zero usable reference videos -> empty without calling Gemini
        if len(usable_history) == 0:
            return RecommendationsResponse(
                scope=scope,
                provider=self.adapter.provider_name,
                model_name=self.adapter.model_name,
                cached=False,
                based_on_videos_count=0,
                based_on_recipes_count=0,
                based_on_ingredients_count=0,
                recent_searches_used=[],
                preferences_applied=preferences_applied,
                recommendations=[],
                empty_reason=(
                    "No successfully analyzed cooking videos are available yet. "
                    "Upload and analyze a video to receive personalized recommendations."
                ),
            )

        if focus_video_id is not None and focus_video_id not in valid_video_ids:
            return RecommendationsResponse(
                scope=scope,
                provider=self.adapter.provider_name,
                model_name=self.adapter.model_name,
                cached=False,
                based_on_videos_count=len(usable_history),
                based_on_recipes_count=completed_recipes_count,
                based_on_ingredients_count=unique_ingredients_count,
                recent_searches_used=[],
                preferences_applied=preferences_applied,
                recommendations=[],
                empty_reason=(
                    "Complete analysis or recipe generation for this video to see "
                    "similar and related dish suggestions."
                ),
            )

        recent_search_records = self.repository.list_recent_searches(
            user_id=user_id, limit=15
        )
        search_counts: Counter[str] = Counter()
        display_query: dict[str, str] = {}
        for item in recent_search_records:
            search_counts[item.normalized_query] += 1
            display_query.setdefault(item.normalized_query, item.query)

        recent_searches_summary = [
            {
                "query": display_query[norm],
                "search_count": count,
            }
            for norm, count in search_counts.most_common(10)
        ]
        recent_search_labels = [entry["query"] for entry in recent_searches_summary]

        context_hash = self._compute_context_hash(
            user_id=user_id,
            scope=scope,
            usable_history=usable_history,
            recent_searches=recent_searches_summary,
            preferences=preferences,
        )

        if not refresh:
            cached_record = self.repository.get_recommendation_cache(
                cache_key, user_id=user_id
            )
            if (
                cached_record is not None
                and cached_record.context_hash == context_hash
            ):
                return RecommendationsResponse(
                    scope=scope,
                    provider=cached_record.provider,
                    model_name=cached_record.model_name,
                    cached=True,
                    based_on_videos_count=cached_record.based_on_videos_count,
                    based_on_recipes_count=cached_record.based_on_recipes_count,
                    based_on_ingredients_count=cached_record.based_on_ingredients_count,
                    recent_searches_used=cached_record.recent_searches_used,
                    preferences_applied=cached_record.preferences_applied,
                    generated_at=cached_record.generated_at,
                    recommendations=cached_record.recommendations,
                    empty_reason=(
                        "No preference-safe new dish recommendations could be matched from current activity."
                        if not cached_record.recommendations
                        else None
                    ),
                )

        self.adapter.validate_configuration()

        # Trim history passed in prompt cleanly to avoid huge payloads on very large DBs
        # while still preserving ALL recent videos + recurring ingredients across all videos.
        prompt_history = [
            {
                "video_id": entry["video_id"],
                "original_filename": entry["original_filename"],
                "recipe_id": entry["recipe_id"],
                "dish_title": entry["dish_title"],
                "short_description": entry["short_description"],
                "ingredients": entry["ingredients"],
                "cooking_actions": entry["cooking_actions"],
            }
            for entry in usable_history[:25]
        ]

        batch = self.adapter.generate_recommendations(
            scope=scope,
            usable_history=prompt_history,
            recurring_ingredients=recurring_ingredients,
            recent_searches=recent_searches_summary,
            preferences=preferences,
            focus_video_id=focus_video_id,
        )

        verified = self._verify_and_filter_recommendations(
            drafts=batch.recommendations,
            valid_video_ids=valid_video_ids,
            valid_recipe_ids=valid_recipe_ids,
            existing_dish_titles=existing_dish_titles,
            known_ingredients_lower={
                item["name"].lower() for item in recurring_ingredients
            },
            known_searches_lower=set(display_query.keys()),
            title_by_video=title_by_video,
            excluded_ingredients=preferences.excluded_ingredients,
        )

        now = datetime.now(timezone.utc)
        cache_record = RecommendationCacheRecord(
            user_id=user_id,
            cache_key=cache_key,
            scope=scope,
            context_hash=context_hash,
            provider=self.adapter.provider_name,
            model_name=self.adapter.model_name,
            recommendations=verified,
            based_on_videos_count=len(usable_history),
            based_on_recipes_count=completed_recipes_count,
            based_on_ingredients_count=unique_ingredients_count,
            recent_searches_used=recent_search_labels,
            preferences_applied=preferences_applied,
            generated_at=now,
        )
        self.repository.upsert_recommendation_cache(cache_record, user_id=user_id)
        logger.info(
            "Generated %d verified recommendations for scope=%s videos=%d searches=%d",
            len(verified),
            scope,
            len(usable_history),
            len(recent_search_labels),
        )

        return RecommendationsResponse(
            scope=scope,
            provider=cache_record.provider,
            model_name=cache_record.model_name,
            cached=False,
            based_on_videos_count=cache_record.based_on_videos_count,
            based_on_recipes_count=cache_record.based_on_recipes_count,
            based_on_ingredients_count=cache_record.based_on_ingredients_count,
            recent_searches_used=cache_record.recent_searches_used,
            preferences_applied=cache_record.preferences_applied,
            generated_at=cache_record.generated_at,
            recommendations=cache_record.recommendations,
            empty_reason=(
                "No preference-safe new dish recommendations matched your current activity."
                if not verified
                else None
            ),
        )

    def get_dashboard_recommendations(
        self, *, user_id: str, refresh: bool = False
    ) -> RecommendationsResponse:
        """Return workspace recommendations combining ALL analyzed videos, searches, and preferences for user_id."""
        return self._get_scoped_recommendations(
            user_id=user_id,
            scope="dashboard",
            cache_key="dashboard",
            focus_video_id=None,
            refresh=refresh,
        )

    def get_video_recommendations(
        self, video_id: str, *, user_id: str, refresh: bool = False
    ) -> RecommendationsResponse:
        """Return similar and related dish recommendations anchored to a user-owned video."""
        return self._get_scoped_recommendations(
            user_id=user_id,
            scope=f"video:{video_id}",
            cache_key=f"video:{video_id}",
            focus_video_id=video_id,
            refresh=refresh,
        )
