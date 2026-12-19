"""Service orchestrating Dashboard summary metrics, activity history, and safe thumbnails."""

from datetime import datetime, timezone
import json
from pathlib import Path

from fastapi import status

from app.adapters.repository.base import VideoRepository
from app.core.config import Settings
from app.core.exceptions import AppError
from app.schemas.dashboard import (
    DashboardActivityItem,
    DashboardActivityStatus,
    DashboardPagination,
    DashboardResponse,
    DashboardSummary,
)
from app.schemas.media import MediaProcessingStatus
from app.schemas.recipe import RecipeSynthesisStatus
from app.schemas.transcription import TranscriptionStatus
from app.schemas.vision import VisualAnalysisStatus

_ACTIVE_PROCESSING_VALUES = {
    MediaProcessingStatus.QUEUED.value,
    MediaProcessingStatus.PROBING.value,
    MediaProcessingStatus.EXTRACTING_AUDIO.value,
    MediaProcessingStatus.SAMPLING_FRAMES.value,
}

_ACTIVE_VISION_VALUES = {
    VisualAnalysisStatus.QUEUED.value,
    VisualAnalysisStatus.ANALYZING_FRAMES.value,
}

_ACTIVE_RECIPE_VALUES = {
    RecipeSynthesisStatus.QUEUED.value,
    RecipeSynthesisStatus.SYNTHESIZING.value,
}

_ACTIVE_TRANSCRIPTION_VALUES = {
    TranscriptionStatus.QUEUED.value,
    TranscriptionStatus.IN_PROGRESS.value,
}


def _derive_activity_status(
    *,
    upload_status: str,
    processing_status: str,
    visual_status: str,
    recipe_status: str,
    transcription_status: str,
) -> DashboardActivityStatus:
    """Derive a verified status label strictly from backend pipeline states."""
    if recipe_status == RecipeSynthesisStatus.COMPLETED.value:
        return DashboardActivityStatus.RECIPE_GENERATED

    if (
        upload_status == "failed"
        or processing_status == MediaProcessingStatus.FAILED.value
        or visual_status == VisualAnalysisStatus.FAILED.value
        or recipe_status == RecipeSynthesisStatus.FAILED.value
    ):
        return DashboardActivityStatus.FAILED

    if (
        visual_status in _ACTIVE_VISION_VALUES
        or recipe_status in _ACTIVE_RECIPE_VALUES
        or transcription_status in _ACTIVE_TRANSCRIPTION_VALUES
    ):
        return DashboardActivityStatus.ANALYSING

    if processing_status in _ACTIVE_PROCESSING_VALUES or upload_status == "processing":
        return DashboardActivityStatus.PROCESSING

    return DashboardActivityStatus.UPLOADED


class DashboardService:
    """Reads real video, processing, visual, recipe, and translation records for Dashboard."""

    def __init__(self, *, repository: VideoRepository, settings: Settings) -> None:
        self.repository = repository
        self.settings = settings

    def _find_first_existing_thumbnail(
        self, video_id: str, frames_json: str | None
    ) -> Path | None:
        """Locate the first extracted JPEG frame safely inside processing_storage_dir."""
        if not frames_json:
            return None
        try:
            frames = json.loads(frames_json)
        except (TypeError, ValueError):
            return None
        if not isinstance(frames, list) or not frames:
            return None

        base_frames_dir = (
            self.settings.processing_storage_dir.resolve() / video_id / "frames"
        ).resolve()

        for item in frames:
            storage_key = item.get("storage_key") if isinstance(item, dict) else None
            if not storage_key or not isinstance(storage_key, str):
                continue
            frame_name = Path(storage_key).name
            if not frame_name:
                continue
            candidate = (base_frames_dir / frame_name).resolve()
            try:
                candidate.relative_to(base_frames_dir)
            except ValueError:
                continue
            if candidate.is_file():
                return candidate
        return None

    def resolve_thumbnail_path(self, video_id: str, *, user_id: str) -> Path:
        """Return safe local path to a user-owned video's first thumbnail frame or raise 404."""
        video = self.repository.get_video(video_id, user_id=user_id)
        if video is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        processing = self.repository.get_processing(video_id)
        if processing is None or not processing.frames:
            raise AppError(
                f"No extracted thumbnail frame is available for video '{video_id}'.",
                code="thumbnail_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        frames_json = json.dumps([frame.model_dump() for frame in processing.frames])
        thumb_path = self._find_first_existing_thumbnail(video_id, frames_json)
        if thumb_path is None:
            raise AppError(
                f"Thumbnail file is unavailable for video '{video_id}'.",
                code="thumbnail_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return thumb_path

    def get_dashboard(
        self,
        *,
        user_id: str,
        limit: int = 12,
        offset: int = 0,
        search: str | None = None,
        status_filter: str | None = None,
    ) -> DashboardResponse:
        """Return aggregate dashboard counts and paginated history strictly scoped to user_id."""
        cleaned_search = (search or "").strip()
        if cleaned_search and offset == 0:
            self.repository.record_search(
                cleaned_search, datetime.now(timezone.utc), user_id=user_id
            )
        counts = self.repository.get_dashboard_summary_counts(user_id=user_id)
        rows, total = self.repository.list_dashboard_activity_rows(
            user_id=user_id,
            limit=limit,
            offset=offset,
            search=search,
            status_filter=status_filter,
        )

        items: list[DashboardActivityItem] = []
        for row in rows:
            processing_status = row["processing_status"] or "not_started"
            visual_status = row["visual_analysis_status"] or "not_started"
            transcription_status = row["transcription_status"] or "not_started"
            recipe_status = row["recipe_status"] or "not_started"

            duration_seconds: float | None = None
            if row["metadata_json"]:
                try:
                    meta = json.loads(row["metadata_json"])
                    raw_duration = meta.get("duration_seconds")
                    if isinstance(raw_duration, (int, float)) and raw_duration > 0:
                        duration_seconds = float(raw_duration)
                except (TypeError, ValueError):
                    duration_seconds = None

            recipe_title: str | None = None
            recipe_description: str | None = None
            if recipe_status == RecipeSynthesisStatus.COMPLETED.value and row["recipe_json"]:
                try:
                    recipe_payload = json.loads(row["recipe_json"])
                    recipe_title = recipe_payload.get("dish_title")
                    recipe_description = recipe_payload.get("short_description")
                except (TypeError, ValueError):
                    recipe_title = None
                    recipe_description = None

            cached_langs = list(row.get("cached_languages") or [])
            if recipe_status == RecipeSynthesisStatus.COMPLETED.value:
                available_languages = ["en", *[c for c in cached_langs if c != "en"]]
                active_language = "en"
            else:
                available_languages = []
                active_language = None

            thumb_path = self._find_first_existing_thumbnail(
                row["video_id"], row.get("frames_json")
            )
            thumbnail_url = (
                f"/api/videos/{row['video_id']}/thumbnail"
                if thumb_path is not None
                else None
            )

            items.append(
                DashboardActivityItem(
                    video_id=row["video_id"],
                    original_filename=row["original_filename"],
                    mime_type=row["mime_type"],
                    file_size_bytes=row["file_size_bytes"],
                    uploaded_at=datetime.fromisoformat(row["uploaded_at"]),
                    duration_seconds=duration_seconds,
                    processing_status=processing_status,
                    visual_analysis_status=visual_status,
                    transcription_status=transcription_status,
                    recipe_status=recipe_status,
                    activity_status=_derive_activity_status(
                        upload_status=row["upload_status"],
                        processing_status=processing_status,
                        visual_status=visual_status,
                        recipe_status=recipe_status,
                        transcription_status=transcription_status,
                    ),
                    recipe_id=row["recipe_id"]
                    if recipe_status == RecipeSynthesisStatus.COMPLETED.value
                    else None,
                    recipe_title=recipe_title,
                    recipe_description=recipe_description,
                    analyzed_frame_count=int(row["analyzed_frame_count"] or 0),
                    available_languages=available_languages,
                    active_language=active_language,
                    thumbnail_url=thumbnail_url,
                )
            )

        return DashboardResponse(
            summary=DashboardSummary(**counts),
            items=items,
            pagination=DashboardPagination(
                total=total,
                limit=limit,
                offset=offset,
                has_more=(offset + len(items)) < total,
            ),
        )
