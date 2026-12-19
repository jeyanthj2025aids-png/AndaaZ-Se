"""Orchestrates speech-to-text transcription for extracted cooking video audio."""

from datetime import datetime, timezone
import time

from fastapi import BackgroundTasks, status

from app.adapters.repository.base import VideoRepository
from app.adapters.storage.base import StorageAdapter
from app.adapters.storage.local import LocalStorageAdapter
from app.adapters.transcription.base import TranscriptionAdapter
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.schemas.media import MediaProcessingStatus
from app.schemas.transcription import (
    ACTIVE_TRANSCRIPTION_STATUSES,
    TranscriptionRecord,
    TranscriptionResponse,
    TranscriptionStatus,
)
from app.services.reliability import acquire_job_lock

logger = get_logger(__name__)


class TranscriptionService:
    """Coordinates extracted WAV verification, provider job lifecycle, and SQLite persistence."""

    def __init__(
        self,
        *,
        repository: VideoRepository,
        adapter: TranscriptionAdapter,
        settings: Settings,
        storage: StorageAdapter | None = None,
    ) -> None:
        self.repository = repository
        self.adapter = adapter
        self.settings = settings
        self.storage = storage or LocalStorageAdapter(
            base_dir=settings.local_storage_dir,
            processing_dir=settings.processing_storage_dir,
        )

    def _ensure_extracted_wav_exists(self, video_id: str, storage_key: str) -> None:
        if not self.storage.exists(storage_key):
            raise AppError(
                f"Extracted WAV audio for video '{video_id}' was not found in processing storage.",
                code="extracted_audio_missing",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    def start_transcription(
        self,
        video_id: str,
        *,
        user_id: str,
        language_mode: str,
        background_tasks: BackgroundTasks,
    ) -> TranscriptionResponse:
        """Validate ownership & preconditions, persist initial job state, and queue transcription."""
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
                "Media processing must complete before transcription can start.",
                code="media_not_ready",
                status_code=status.HTTP_409_CONFLICT,
            )

        if not processing.audio or not processing.audio.extracted or not processing.audio.storage_key:
            reason = (
                processing.audio.reason
                if processing.audio and processing.audio.reason
                else "No extracted audio is available for this video."
            )
            raise AppError(
                f"Cannot transcribe video without extracted audio: {reason}",
                code="no_audio_for_transcription",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        self._ensure_extracted_wav_exists(video_id, processing.audio.storage_key)
        validated_mode = self.adapter.validate_language_mode(language_mode)

        with acquire_job_lock("transcription", video_id):
            existing = self.repository.get_transcription(video_id)
            if existing and existing.status in ACTIVE_TRANSCRIPTION_STATUSES:
                raise AppError(
                    f"Transcription is already in progress for video '{video_id}'.",
                    code="transcription_in_progress",
                    status_code=status.HTTP_409_CONFLICT,
                )

            # Fail fast if STT credentials or bucket are missing.
            self.adapter.validate_configuration()

            now = datetime.now(timezone.utc)
            record = TranscriptionRecord(
                video_id=video_id,
                provider=self.adapter.provider_name,
                job_name=None,
                status=TranscriptionStatus.QUEUED,
                requested_language_mode=validated_mode,
                started_at=now,
                completed_at=None,
            )
            self.repository.upsert_transcription(record)

            background_tasks.add_task(self.run_transcription, video_id, validated_mode)
            return TranscriptionResponse.from_record(record)

    def run_transcription(
        self,
        video_id: str,
        language_mode: str,
    ) -> TranscriptionResponse:
        """Stage WAV audio, submit provider job, poll to completion, and save transcript."""
        record = self.repository.get_transcription(video_id) or TranscriptionRecord(
            video_id=video_id,
            provider=self.adapter.provider_name,
            requested_language_mode=language_mode,
            started_at=datetime.now(timezone.utc),
        )
        if record.started_at is None:
            record.started_at = datetime.now(timezone.utc)

        staged_bucket: str | None = None
        staged_key: str | None = None

        try:
            processing = self.repository.get_processing(video_id)
            if (
                processing is None
                or not processing.audio
                or not processing.audio.extracted
                or not processing.audio.storage_key
            ):
                raise AppError(
                    "Extracted audio is unavailable for transcription.",
                    code="no_audio_for_transcription",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

            self._ensure_extracted_wav_exists(video_id, processing.audio.storage_key)

            record.status = TranscriptionStatus.UPLOADING_AUDIO
            record.error_code = None
            record.error_message = None
            self.repository.upsert_transcription(record)

            with self.storage.open_local_file(processing.audio.storage_key) as wav_path:
                staged_bucket, staged_key, media_uri = self.adapter.stage_audio(
                    video_id, wav_path
                )

            job_name = self.adapter.start_job(
                video_id=video_id,
                media_uri=media_uri,
                language_mode=language_mode,
            )
            record.job_name = job_name
            record.status = TranscriptionStatus.IN_PROGRESS
            self.repository.upsert_transcription(record)

            stt_timeout = self.settings.effective_stt_timeout_seconds
            deadline = time.monotonic() + stt_timeout
            while True:
                poll_result = self.adapter.poll_job(
                    job_name,
                    requested_language_mode=language_mode,
                )
                if poll_result.status == TranscriptionStatus.COMPLETED:
                    parsed = poll_result.parsed_transcript
                    assert parsed is not None
                    record.status = TranscriptionStatus.COMPLETED
                    record.completed_at = datetime.now(timezone.utc)
                    record.transcript_text = parsed.transcript_text
                    record.segments = parsed.segments
                    record.detected_language = parsed.detected_language
                    record.detected_languages = parsed.detected_languages
                    record.average_confidence = parsed.average_confidence
                    record.language_limitations_note = parsed.language_limitations_note
                    self.repository.upsert_transcription(record)
                    logger.info(
                        "Completed transcription for video_id=%s job=%s lang=%s segments=%d",
                        video_id,
                        job_name,
                        parsed.detected_language,
                        len(parsed.segments),
                    )
                    break

                if poll_result.status == TranscriptionStatus.FAILED:
                    raise AppError(
                        poll_result.error_message or "Transcription job failed.",
                        code=poll_result.error_code or f"{self.adapter.provider_name}_job_failed",
                        status_code=status.HTTP_502_BAD_GATEWAY,
                    )

                if poll_result.status in {
                    TranscriptionStatus.QUEUED,
                    TranscriptionStatus.IN_PROGRESS,
                }:
                    if poll_result.status != record.status:
                        record.status = poll_result.status
                        self.repository.upsert_transcription(record)

                if time.monotonic() >= deadline:
                    raise AppError(
                        f"Transcription job '{job_name}' timed out after {stt_timeout} seconds.",
                        code="transcription_timeout",
                        status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                    )

                time.sleep(self.settings.effective_stt_poll_interval_seconds)

        except AppError as exc:
            logger.warning(
                "Transcription failed for video_id=%s [%s]: %s",
                video_id,
                exc.code,
                exc.message,
            )
            record.status = TranscriptionStatus.FAILED
            record.completed_at = datetime.now(timezone.utc)
            record.error_code = exc.code
            record.error_message = exc.message
            self.repository.upsert_transcription(record)
        except Exception as exc:
            logger.exception(
                "Unexpected transcription failure for video_id=%s: %s", video_id, exc
            )
            record.status = TranscriptionStatus.FAILED
            record.completed_at = datetime.now(timezone.utc)
            record.error_code = "transcription_error"
            record.error_message = "Unexpected error occurred during transcription."
            self.repository.upsert_transcription(record)
        finally:
            if staged_bucket and staged_key:
                self.adapter.cleanup_staged_audio(staged_bucket, staged_key)

        return TranscriptionResponse.from_record(record)

    def get_transcription_status(
        self, video_id: str, *, user_id: str
    ) -> TranscriptionResponse:
        """Return persisted transcription status and transcript for a user-owned video."""
        video = self.repository.get_video(video_id, user_id=user_id)
        if video is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        record = self.repository.get_transcription(video_id)
        if record is None:
            return TranscriptionResponse(
                video_id=video_id,
                provider=self.adapter.provider_name,
                status=TranscriptionStatus.NOT_STARTED,
            )
        return TranscriptionResponse.from_record(record)
