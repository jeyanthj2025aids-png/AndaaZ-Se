"""Orchestrates media metadata extraction, audio extraction, and frame sampling."""

from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
import tempfile

from fastapi import BackgroundTasks, status

from app.adapters.repository.base import VideoRepository
from app.adapters.storage.base import StorageAdapter
from app.core.config import Settings, StorageBackend
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.schemas.media import (
    ACTIVE_PROCESSING_STATUSES,
    MediaProcessingRecord,
    MediaProcessingResponse,
    MediaProcessingStatus,
)
from app.schemas.video import VideoUploadStatus
from app.services.media import (
    extract_audio,
    probe_video,
    resolve_media_tools,
    sample_frames,
)
from app.services.reliability import acquire_job_lock

logger = get_logger(__name__)


class MediaProcessingService:
    """Runs FFmpeg/FFprobe processing for uploaded videos without altering originals."""

    def __init__(
        self,
        *,
        storage: StorageAdapter,
        repository: VideoRepository,
        settings: Settings,
    ) -> None:
        self.storage = storage
        self.repository = repository
        self.settings = settings

    def _video_output_dir(self, video_id: str) -> Path:
        base_dir = self.settings.processing_storage_dir.resolve()
        target = (base_dir / video_id).resolve()
        target.relative_to(base_dir)
        return target

    def start_processing(
        self,
        video_id: str,
        background_tasks: BackgroundTasks,
        *,
        user_id: str,
    ) -> MediaProcessingResponse:
        """Validate ownership & prerequisites, mark queued, and schedule processing."""
        video = self.repository.get_video(video_id, user_id=user_id)
        if video is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        if not self.storage.exists(video.storage_key):
            raise AppError(
                f"Stored media file for video '{video_id}' is missing.",
                code="stored_video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        with acquire_job_lock("processing", video_id):
            existing = self.repository.get_processing(video_id)
            if existing and existing.status in ACTIVE_PROCESSING_STATUSES:
                raise AppError(
                    f"Media processing is already in progress for video '{video_id}'.",
                    code="processing_in_progress",
                    status_code=status.HTTP_409_CONFLICT,
                )

            # Do not silently skip or queue if FFmpeg/FFprobe are unavailable.
            resolve_media_tools(self.settings)

            now = datetime.now(timezone.utc)
            initial_record = MediaProcessingRecord(
                video_id=video_id,
                status=MediaProcessingStatus.QUEUED,
                started_at=now,
                completed_at=None,
                error_code=None,
                error_message=None,
                metadata=None,
                audio=None,
                frames=[],
            )
            self.repository.upsert_processing(initial_record)
            self.repository.update_video_status(video_id, VideoUploadStatus.PROCESSING)

            background_tasks.add_task(self.run_processing, video_id)
            return MediaProcessingResponse.from_record(initial_record)

    def run_processing(self, video_id: str) -> MediaProcessingResponse:
        """Execute FFprobe, WAV extraction, and frame sampling stage by stage."""
        video = self.repository.get_video(video_id)
        if video is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        record = self.repository.get_processing(video_id) or MediaProcessingRecord(
            video_id=video_id,
            started_at=datetime.now(timezone.utc),
        )
        if record.started_at is None:
            record.started_at = datetime.now(timezone.utc)

        try:
            tools = resolve_media_tools(self.settings)
            use_persistent_local_dir = (
                self.settings.storage_backend == StorageBackend.LOCAL
            )
            work_ctx = (
                nullcontext(str(self._video_output_dir(video_id)))
                if use_persistent_local_dir
                else tempfile.TemporaryDirectory(prefix=f"andaaz_proc_{video_id}_")
            )

            with (
                work_ctx as work_dir_str,
                self.storage.open_local_file(video.storage_key) as input_path,
            ):
                output_dir = Path(work_dir_str)
                frames_dir = output_dir / "frames"

                record.status = MediaProcessingStatus.PROBING
                record.error_code = None
                record.error_message = None
                self.repository.upsert_processing(record)

                metadata = probe_video(
                    input_path,
                    tools=tools,
                    timeout_seconds=self.settings.media_process_timeout_seconds,
                )
                record.metadata = metadata

                record.status = MediaProcessingStatus.EXTRACTING_AUDIO
                self.repository.upsert_processing(record)

                audio_result = extract_audio(
                    input_path,
                    output_dir=output_dir,
                    video_id=video_id,
                    metadata=metadata,
                    tools=tools,
                    timeout_seconds=self.settings.media_process_timeout_seconds,
                )
                if audio_result.extracted and audio_result.storage_key:
                    self.storage.put_file(
                        audio_result.storage_key,
                        output_dir / "audio.wav",
                        "audio/wav",
                    )
                record.audio = audio_result

                record.status = MediaProcessingStatus.SAMPLING_FRAMES
                self.repository.upsert_processing(record)

                frames = sample_frames(
                    input_path,
                    frames_dir=frames_dir,
                    video_id=video_id,
                    metadata=metadata,
                    settings=self.settings,
                    tools=tools,
                )
                for frame in frames:
                    self.storage.put_file(
                        frame.storage_key,
                        frames_dir / Path(frame.storage_key).name,
                        "image/jpeg",
                    )
                record.frames = frames
                record.status = MediaProcessingStatus.COMPLETED
                record.completed_at = datetime.now(timezone.utc)
                self.repository.upsert_processing(record)
                self.repository.update_video_status(video_id, VideoUploadStatus.MEDIA_READY)

                logger.info(
                    "Completed media processing for video_id=%s duration=%.2fs audio=%s frames=%d",
                    video_id,
                    metadata.duration_seconds,
                    audio_result.extracted,
                    len(frames),
                )
        except AppError as exc:
            logger.warning(
                "Media processing failed for video_id=%s [%s]: %s",
                video_id,
                exc.code,
                exc.message,
            )
            record.status = MediaProcessingStatus.FAILED
            record.completed_at = datetime.now(timezone.utc)
            record.error_code = exc.code
            record.error_message = exc.message
            self.repository.upsert_processing(record)
            self.repository.update_video_status(video_id, VideoUploadStatus.FAILED)
        except Exception as exc:
            logger.exception("Unexpected media processing error for video_id=%s: %s", video_id, exc)
            record.status = MediaProcessingStatus.FAILED
            record.completed_at = datetime.now(timezone.utc)
            record.error_code = "media_processing_error"
            record.error_message = "Unexpected error occurred during media processing."
            self.repository.upsert_processing(record)
            self.repository.update_video_status(video_id, VideoUploadStatus.FAILED)

        return MediaProcessingResponse.from_record(record)

    def get_processing_status(
        self, video_id: str, *, user_id: str
    ) -> MediaProcessingResponse:
        """Return persisted media processing status and outputs for a user-owned video."""
        video = self.repository.get_video(video_id, user_id=user_id)
        if video is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        record = self.repository.get_processing(video_id)
        if record is None:
            return MediaProcessingResponse(
                video_id=video_id,
                status=MediaProcessingStatus.NOT_STARTED,
            )
        return MediaProcessingResponse.from_record(record)
