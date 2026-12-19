"""Orchestrates Gemini visual analysis across Phase 3 extracted video frames."""

from datetime import datetime, timezone
from pathlib import Path
import uuid

from fastapi import BackgroundTasks, status

from app.adapters.repository.base import VideoRepository
from app.adapters.vision.base import VisionAdapter
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.schemas.media import ExtractedFrame, MediaProcessingStatus
from app.schemas.vision import (
    ACTIVE_VISUAL_ANALYSIS_STATUSES,
    FrameVisualAnalysis,
    VisualAnalysisRecord,
    VisualAnalysisResponse,
    VisualAnalysisStatus,
)

logger = get_logger(__name__)


class VisualAnalysisService:
    """Coordinates frame lookup, Gemini vision analysis, progress updates, and SQLite storage."""

    def __init__(
        self,
        *,
        repository: VideoRepository,
        adapter: VisionAdapter,
        settings: Settings,
    ) -> None:
        self.repository = repository
        self.adapter = adapter
        self.settings = settings

    def _resolve_frame_path(self, video_id: str, storage_key: str) -> Path:
        base_dir = self.settings.processing_storage_dir.resolve()
        relative = storage_key.removeprefix("processed/").lstrip("/")
        frame_path = (base_dir / relative).resolve()
        frame_path.relative_to(base_dir)
        if not frame_path.is_file():
            raise AppError(
                f"Extracted frame '{storage_key}' for video '{video_id}' was not found on disk.",
                code="extracted_frames_missing",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return frame_path

    def _validate_extracted_frames(
        self, video_id: str, frames: list[ExtractedFrame]
    ) -> list[tuple[ExtractedFrame, Path]]:
        if not frames:
            raise AppError(
                "No extracted video frames are available for visual analysis.",
                code="extracted_frames_missing",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        return [
            (frame, self._resolve_frame_path(video_id, frame.storage_key))
            for frame in frames
        ]

    def start_visual_analysis(
        self,
        video_id: str,
        background_tasks: BackgroundTasks,
        *,
        user_id: str,
    ) -> VisualAnalysisResponse:
        """Validate ownership & prerequisites, persist initial analysis record, and queue."""
        video = self.repository.get_video(video_id, user_id=user_id)
        if video is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        processing = self.repository.get_processing(video_id)
        if processing is None or processing.status != MediaProcessingStatus.COMPLETED:
            raise AppError(
                "Media processing must complete before visual analysis can start.",
                code="media_not_ready",
                status_code=status.HTTP_409_CONFLICT,
            )

        frame_pairs = self._validate_extracted_frames(video_id, processing.frames)

        existing = self.repository.get_visual_analysis(video_id)
        if existing and existing.status in ACTIVE_VISUAL_ANALYSIS_STATUSES:
            raise AppError(
                f"Visual analysis is already in progress for video '{video_id}'.",
                code="visual_analysis_in_progress",
                status_code=status.HTTP_409_CONFLICT,
            )

        # Fail fast if GEMINI_API_KEY is missing rather than queuing doomed work.
        self.adapter.validate_configuration()

        now = datetime.now(timezone.utc)
        record = VisualAnalysisRecord(
            video_id=video_id,
            analysis_id=str(uuid.uuid4()),
            provider=self.adapter.provider_name,
            model_name=self.adapter.model_name,
            status=VisualAnalysisStatus.QUEUED,
            total_frames=len(frame_pairs),
            analyzed_frame_count=0,
            results=[],
            started_at=now,
            completed_at=None,
            error_code=None,
            error_message=None,
        )
        self.repository.upsert_visual_analysis(record)

        background_tasks.add_task(self.run_visual_analysis, video_id)
        return VisualAnalysisResponse.from_record(record)

    def run_visual_analysis(self, video_id: str) -> VisualAnalysisResponse:
        """Analyze each extracted frame sequentially and persist real progress."""
        record = self.repository.get_visual_analysis(video_id) or VisualAnalysisRecord(
            video_id=video_id,
            analysis_id=str(uuid.uuid4()),
            provider=self.adapter.provider_name,
            model_name=self.adapter.model_name,
            started_at=datetime.now(timezone.utc),
        )
        if record.started_at is None:
            record.started_at = datetime.now(timezone.utc)

        try:
            processing = self.repository.get_processing(video_id)
            if processing is None or processing.status != MediaProcessingStatus.COMPLETED:
                raise AppError(
                    "Media processing is not complete for this video.",
                    code="media_not_ready",
                    status_code=status.HTTP_409_CONFLICT,
                )

            frame_pairs = self._validate_extracted_frames(video_id, processing.frames)
            record.status = VisualAnalysisStatus.ANALYZING_FRAMES
            record.total_frames = len(frame_pairs)
            record.analyzed_frame_count = 0
            record.results = []
            record.error_code = None
            record.error_message = None
            self.repository.upsert_visual_analysis(record)

            analyzed_results: list[FrameVisualAnalysis] = []
            previous_summary: str | None = None

            for frame, frame_path in frame_pairs:
                analysis = self.adapter.analyze_frame(
                    frame,
                    frame_path,
                    previous_summary=previous_summary,
                )
                analyzed_results.append(analysis)
                previous_summary = (
                    f"At {analysis.timestamp_seconds}s ({analysis.cooking_stage}): "
                    f"{analysis.observations}"
                )
                record.results = analyzed_results
                record.analyzed_frame_count = len(analyzed_results)
                self.repository.upsert_visual_analysis(record)

            record.status = VisualAnalysisStatus.COMPLETED
            record.completed_at = datetime.now(timezone.utc)
            self.repository.upsert_visual_analysis(record)
            logger.info(
                "Completed visual analysis_id=%s for video_id=%s frames=%d model=%s",
                record.analysis_id,
                video_id,
                len(analyzed_results),
                record.model_name,
            )

        except AppError as exc:
            logger.warning(
                "Visual analysis failed for video_id=%s [%s]: %s",
                video_id,
                exc.code,
                exc.message,
            )
            record.status = VisualAnalysisStatus.FAILED
            record.completed_at = datetime.now(timezone.utc)
            record.error_code = exc.code
            record.error_message = exc.message
            self.repository.upsert_visual_analysis(record)
        except Exception as exc:
            logger.exception(
                "Unexpected visual analysis failure for video_id=%s: %s", video_id, exc
            )
            record.status = VisualAnalysisStatus.FAILED
            record.completed_at = datetime.now(timezone.utc)
            record.error_code = "visual_analysis_error"
            record.error_message = "Unexpected error occurred during visual analysis."
            self.repository.upsert_visual_analysis(record)

        return VisualAnalysisResponse.from_record(record)

    def get_visual_analysis(
        self, video_id: str, *, user_id: str
    ) -> VisualAnalysisResponse:
        """Return persisted visual analysis status, frames, and errors for a user-owned video."""
        video = self.repository.get_video(video_id, user_id=user_id)
        if video is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        record = self.repository.get_visual_analysis(video_id)
        if record is None:
            return VisualAnalysisResponse(
                video_id=video_id,
                provider=self.adapter.provider_name,
                model_name=self.adapter.model_name,
                status=VisualAnalysisStatus.NOT_STARTED,
            )
        return VisualAnalysisResponse.from_record(record)
