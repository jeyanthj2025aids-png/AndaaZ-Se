"""Pydantic schemas for video upload and metadata persistence."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class VideoUploadStatus(str, Enum):
    """Lifecycle statuses for uploaded videos."""

    UPLOADED = "uploaded"
    PROCESSING = "processing"
    MEDIA_READY = "media_ready"
    FAILED = "failed"


class VideoRecord(BaseModel):
    """Internal domain representation of a stored uploaded video."""

    video_id: str
    user_id: str | None = None
    original_filename: str
    storage_key: str
    file_size_bytes: int = Field(ge=1)
    mime_type: str
    uploaded_at: datetime
    status: VideoUploadStatus = VideoUploadStatus.UPLOADED


class VideoUploadResponse(BaseModel):
    """Public API representation returned after upload or metadata fetch.

    Intentionally excludes internal filesystem paths or host-specific directories.
    """

    video_id: str
    original_filename: str
    storage_key: str
    file_size_bytes: int = Field(ge=1)
    mime_type: str
    uploaded_at: datetime
    status: VideoUploadStatus


class VideoListResponse(BaseModel):
    """List of uploaded video metadata entries."""

    videos: list[VideoUploadResponse]
