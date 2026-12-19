"""Video upload orchestration: streaming validation, storage, and DB persistence."""

from datetime import datetime, timezone
from pathlib import Path
import shutil
import tempfile
import uuid

from fastapi import UploadFile, status

from app.adapters.repository.base import VideoRepository
from app.adapters.storage.base import StorageAdapter
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.schemas.video import VideoRecord, VideoUploadResponse, VideoUploadStatus
from app.services.validation import (
    HEADER_SNIFF_BYTES,
    sanitize_original_filename,
    validate_header_matches_extension,
    validate_video_extension,
)

logger = get_logger(__name__)

UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 MiB


def _format_size_limit(max_bytes: int) -> str:
    """Format byte limit into a readable label."""
    mib = 1024 * 1024
    if max_bytes >= mib and max_bytes % mib == 0:
        return f"{max_bytes // mib} MB"
    if max_bytes >= 1024:
        return f"{max_bytes / 1024:.1f} KB"
    return f"{max_bytes} bytes"


class VideoUploadService:
    """Handles validated video uploads without coupling routes to storage/DB details."""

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

    async def upload_video(
        self, file: UploadFile, *, user_id: str
    ) -> VideoUploadResponse:
        """Validate, stream to staging, store safely, and record metadata for user_id."""
        sanitized_name = sanitize_original_filename(file.filename)
        expected_ext = validate_video_extension(
            sanitized_name,
            self.settings.allowed_video_extensions,
        )
        max_bytes = self.settings.effective_max_upload_bytes

        video_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        storage_key = f"videos/{user_id}/{now:%Y/%m}/{video_id}{expected_ext}"

        temp_path: Path | None = None
        total_bytes = 0
        header_buffer = bytearray()

        try:
            with tempfile.NamedTemporaryFile(
                prefix=f"andaaz_{video_id}_",
                suffix=".part",
                delete=False,
            ) as tmp_file:
                temp_path = Path(tmp_file.name)

                while True:
                    chunk = await file.read(UPLOAD_CHUNK_SIZE)
                    if not chunk:
                        break

                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise AppError(
                            (
                                f"Uploaded file exceeds the maximum allowed size of "
                                f"{_format_size_limit(max_bytes)}."
                            ),
                            code="file_too_large",
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            details={"max_upload_size_bytes": max_bytes},
                        )

                    if len(header_buffer) < HEADER_SNIFF_BYTES:
                        needed = HEADER_SNIFF_BYTES - len(header_buffer)
                        header_buffer.extend(chunk[:needed])

                    tmp_file.write(chunk)

            if total_bytes == 0:
                raise AppError(
                    "Uploaded video file is empty.",
                    code="empty_file",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )

            detected = validate_header_matches_extension(
                bytes(header_buffer),
                expected_ext,
            )

            self.storage.put_file(
                storage_key=storage_key,
                source_path=temp_path,
                content_type=detected.mime_type,
            )

            record = VideoRecord(
                video_id=video_id,
                user_id=user_id,
                original_filename=sanitized_name,
                storage_key=storage_key,
                file_size_bytes=total_bytes,
                mime_type=detected.mime_type,
                uploaded_at=now,
                status=VideoUploadStatus.UPLOADED,
            )

            try:
                saved = self.repository.create_video(record)
            except Exception:
                # Avoid orphaned objects if database persistence fails.
                self.storage.delete(storage_key)
                raise

            logger.info(
                "Uploaded video_id=%s key=%s size=%d mime=%s",
                saved.video_id,
                saved.storage_key,
                saved.file_size_bytes,
                saved.mime_type,
            )
            return VideoUploadResponse.model_validate(saved.model_dump())

        except AppError:
            raise
        except Exception as exc:
            logger.exception("Interrupted or failed upload for video_id=%s: %s", video_id, exc)
            raise
        finally:
            await file.close()
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def get_video(self, video_id: str, *, user_id: str) -> VideoUploadResponse:
        """Fetch uploaded video metadata strictly owned by user_id."""
        record = self.repository.get_video(video_id, user_id=user_id)
        if record is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return VideoUploadResponse.model_validate(record.model_dump())

    def delete_video(self, video_id: str, *, user_id: str) -> dict[str, str]:
        """Delete user-owned video raw object, processed artifacts, and metadata safely."""
        existing = self.repository.get_video(video_id, user_id=user_id)
        if existing is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        # Delete remote/local media artifacts before removing DB metadata so failures can be retried cleanly.
        self.storage.delete_prefix(f"processed/{video_id}/")
        self.storage.delete(existing.storage_key)

        base_dir = self.settings.processing_storage_dir.resolve()
        proc_dir = (base_dir / video_id).resolve()
        try:
            proc_dir.relative_to(base_dir)
            if proc_dir.is_dir():
                shutil.rmtree(proc_dir, ignore_errors=True)
        except ValueError:
            pass

        deleted = self.repository.delete_video(video_id, user_id=user_id)
        if deleted is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        logger.info("Deleted video_id=%s for user_id=%s", video_id, user_id)
        return {"status": "deleted", "video_id": video_id}
