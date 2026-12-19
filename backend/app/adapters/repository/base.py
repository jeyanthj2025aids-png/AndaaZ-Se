"""Repository interface for video upload metadata persistence."""

from datetime import datetime
from typing import Protocol

from app.schemas.auth import (
    AuthSessionRecord,
    AuthTokenPurpose,
    AuthTokenRecord,
    UserRecord,
)
from app.schemas.media import MediaProcessingRecord
from app.schemas.recipe import RecipeSynthesisRecord, RecipeTranslationRecord
from app.schemas.recommendations import (
    CulinaryPreferences,
    RecommendationCacheRecord,
    SearchHistoryRecord,
)
from app.schemas.transcription import TranscriptionRecord
from app.schemas.video import VideoRecord, VideoUploadStatus
from app.schemas.vision import VisualAnalysisRecord


class VideoRepository(Protocol):
    """Contract for persisting uploaded video and media processing metadata."""

    def initialize(self) -> None:
        """Ensure underlying tables or indexes exist."""
        ...

    def create_video(self, record: VideoRecord) -> VideoRecord:
        """Persist a new video upload record."""
        ...

    def get_video(
        self, video_id: str, *, user_id: str | None = None
    ) -> VideoRecord | None:
        """Retrieve a video record by ID (and optional owner user_id), or None."""
        ...

    def delete_video(self, video_id: str, *, user_id: str) -> VideoRecord | None:
        """Delete a video owned by user_id (cascading child DB records) and return it."""
        ...

    def update_video_status(self, video_id: str, status: VideoUploadStatus) -> None:
        """Update the high-level status of an uploaded video."""
        ...

    def list_videos(
        self, *, user_id: str, limit: int = 50
    ) -> list[VideoRecord]:
        """List recent uploaded videos for user_id in descending upload timestamp order."""
        ...

    def upsert_processing(self, record: MediaProcessingRecord) -> MediaProcessingRecord:
        """Insert or update media processing state and extracted outputs."""
        ...

    def get_processing(self, video_id: str) -> MediaProcessingRecord | None:
        """Retrieve media processing record for a video, or None if never started."""
        ...

    def upsert_transcription(self, record: TranscriptionRecord) -> TranscriptionRecord:
        """Insert or update speech-to-text transcription state and transcript."""
        ...

    def get_transcription(self, video_id: str) -> TranscriptionRecord | None:
        """Retrieve transcription record for a video, or None if never started."""
        ...

    def upsert_visual_analysis(
        self, record: VisualAnalysisRecord
    ) -> VisualAnalysisRecord:
        """Insert or update Gemini visual analysis state and frame results."""
        ...

    def get_visual_analysis(self, video_id: str) -> VisualAnalysisRecord | None:
        """Retrieve visual analysis record for a video, or None if never started."""
        ...

    def upsert_recipe(self, record: RecipeSynthesisRecord) -> RecipeSynthesisRecord:
        """Insert or update synthesized recipe record without creating duplicates."""
        ...

    def get_recipe(self, video_id: str) -> RecipeSynthesisRecord | None:
        """Retrieve synthesized recipe record for a video, or None if never started."""
        ...

    def upsert_recipe_translation(
        self, record: RecipeTranslationRecord
    ) -> RecipeTranslationRecord:
        """Insert or update a cached recipe translation keyed by (video_id, target_language)."""
        ...

    def get_recipe_translation(
        self, video_id: str, target_language: str
    ) -> RecipeTranslationRecord | None:
        """Retrieve a cached recipe translation for (video_id, target_language), or None."""
        ...

    def get_dashboard_summary_counts(self, *, user_id: str) -> dict[str, int]:
        """Compute exact aggregate counts for user_id across videos, analyses, recipes, and translations."""
        ...

    def list_dashboard_activity_rows(
        self,
        *,
        user_id: str,
        limit: int = 12,
        offset: int = 0,
        search: str | None = None,
        status_filter: str | None = None,
    ) -> tuple[list[dict], int]:
        """Return paginated joined video + pipeline status rows scoped to user_id."""
        ...

    def get_preferences(self, *, user_id: str) -> CulinaryPreferences:
        """Retrieve optional saved user culinary preferences for user_id."""
        ...

    def upsert_preferences(
        self, preferences: CulinaryPreferences, *, user_id: str
    ) -> CulinaryPreferences:
        """Save or update explicit user culinary preferences for user_id."""
        ...

    def clear_preferences(self, *, user_id: str) -> CulinaryPreferences:
        """Remove saved user culinary preferences for user_id."""
        ...

    def record_search(
        self, query: str, searched_at: datetime, *, user_id: str
    ) -> SearchHistoryRecord:
        """Persist an authentic user search query performed inside Andaaz Se."""
        ...

    def list_recent_searches(
        self, *, user_id: str, limit: int = 20
    ) -> list[SearchHistoryRecord]:
        """List recent recorded search queries for user_id newest-first."""
        ...

    def list_usable_recommendation_inputs(self, *, user_id: str) -> list[dict]:
        """Return ALL successfully analyzed videos/recipes/ingredients owned by user_id."""
        ...

    def get_recommendation_cache(
        self, cache_key: str, *, user_id: str
    ) -> RecommendationCacheRecord | None:
        """Retrieve cached recommendation payload by (user_id, cache_key), or None."""
        ...

    def upsert_recommendation_cache(
        self, record: RecommendationCacheRecord, *, user_id: str
    ) -> RecommendationCacheRecord:
        """Insert or update recommendation cache scoped cleanly to user_id."""
        ...

    def create_user(
        self,
        record: UserRecord,
        *,
        provider: str = "local",
        provider_subject: str | None = None,
    ) -> UserRecord:
        """Persist a new user and identity link."""
        ...

    def get_user_by_id(self, user_id: str) -> UserRecord | None:
        """Retrieve a user by canonical ID, or None."""
        ...

    def get_user_by_email(self, email: str) -> UserRecord | None:
        """Retrieve a user by normalized email, or None."""
        ...

    def get_user_by_identity(
        self, provider: str, provider_subject: str
    ) -> UserRecord | None:
        """Retrieve canonical user linked to external provider identity (e.g. Firebase UID)."""
        ...

    def link_auth_identity(
        self,
        *,
        user_id: str,
        provider: str,
        provider_subject: str,
        created_at: datetime,
    ) -> None:
        """Associate an external identity subject with an existing canonical user."""
        ...

    def get_primary_provider_for_user(self, user_id: str) -> str:
        """Return primary auth provider name for user (e.g. 'local' or 'firebase')."""
        ...

    def assign_legacy_records_to_owner(self, owner_user_id: str) -> dict[str, int]:
        """Atomically assign any unassigned (user_id IS NULL) legacy records to owner_user_id."""
        ...

    def record_failed_login(
        self,
        user_id: str,
        *,
        attempts: int,
        locked_until: datetime | None,
        updated_at: datetime,
    ) -> None:
        """Update failed login counter and optional lockout timestamp."""
        ...

    def reset_login_failures(
        self,
        user_id: str,
        *,
        updated_at: datetime,
        new_password_hash: str | None = None,
    ) -> None:
        """Reset failed login counters and optionally upgrade password hash."""
        ...

    def mark_user_verified(
        self, user_id: str, *, verified_at: datetime
    ) -> UserRecord | None:
        """Mark a user's email address as verified."""
        ...

    def update_user_password(
        self, user_id: str, *, password_hash: str, updated_at: datetime
    ) -> None:
        """Update user password hash and timestamp."""
        ...

    def create_auth_token(self, record: AuthTokenRecord) -> AuthTokenRecord:
        """Store a hashed single-use token and supersede prior unconsumed tokens of same purpose."""
        ...

    def get_auth_token_by_hash(
        self, token_hash: str, purpose: AuthTokenPurpose
    ) -> AuthTokenRecord | None:
        """Look up a hashed token by digest and purpose."""
        ...

    def consume_auth_token(self, token_id: str, *, consumed_at: datetime) -> bool:
        """Atomically mark a token as consumed once; returns True only on first consumption."""
        ...

    def create_auth_session(self, record: AuthSessionRecord) -> AuthSessionRecord:
        """Persist a new refresh session."""
        ...

    def get_auth_session_by_id(self, session_id: str) -> AuthSessionRecord | None:
        """Look up an auth session by ID."""
        ...

    def get_auth_session_by_refresh_hash(
        self, refresh_token_hash: str
    ) -> AuthSessionRecord | None:
        """Look up an auth session by hashed refresh token."""
        ...

    def rotate_auth_session(
        self,
        session_id: str,
        *,
        expected_refresh_hash: str,
        new_refresh_hash: str,
        new_expires_at: datetime,
        last_used_at: datetime,
    ) -> bool:
        """Atomically rotate refresh token hash for an active, unrevoked session."""
        ...

    def revoke_auth_session(self, session_id: str, *, revoked_at: datetime) -> None:
        """Revoke a single auth session."""
        ...

    def revoke_all_user_sessions(self, user_id: str, *, revoked_at: datetime) -> None:
        """Revoke every active auth session belonging to a user."""
        ...

    def check_rate_limit(
        self,
        rate_key: str,
        *,
        max_attempts: int,
        window_seconds: int,
        now: datetime,
    ) -> tuple[bool, int]:
        """Return (is_limited, retry_after_seconds) without incrementing attempts."""
        ...

    def consume_rate_limit(
        self,
        rate_key: str,
        *,
        max_attempts: int,
        window_seconds: int,
        now: datetime,
    ) -> tuple[bool, int]:
        """Atomically record a request/attempt and return (allowed, retry_after_seconds)."""
        ...

    def reset_rate_limit(self, rate_key: str) -> None:
        """Clear rate-limit state for rate_key."""
        ...

    def ping(self) -> None:
        """Execute a lightweight connectivity probe against the repository."""
        ...

    def recover_stale_jobs(
        self,
        *,
        stale_before: datetime,
        recovered_at: datetime,
    ) -> dict[str, int]:
        """Mark interrupted active jobs older than stale_before as failed cleanly."""
        ...
