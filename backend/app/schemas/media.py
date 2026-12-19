"""Pydantic schemas for video metadata, audio extraction, and frame sampling."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class MediaProcessingStatus(str, Enum):
    """Real lifecycle stages for FFmpeg/FFprobe media processing."""

    NOT_STARTED = "not_started"
    QUEUED = "queued"
    PROBING = "probing"
    EXTRACTING_AUDIO = "extracting_audio"
    SAMPLING_FRAMES = "sampling_frames"
    COMPLETED = "completed"
    FAILED = "failed"


ACTIVE_PROCESSING_STATUSES = {
    MediaProcessingStatus.QUEUED,
    MediaProcessingStatus.PROBING,
    MediaProcessingStatus.EXTRACTING_AUDIO,
    MediaProcessingStatus.SAMPLING_FRAMES,
}


class VideoMetadata(BaseModel):
    """Technical metadata extracted from a video via FFprobe."""

    duration_seconds: float = Field(gt=0.0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    video_codec: str = Field(min_length=1)
    audio_codec: str | None = None
    frame_rate: float | None = Field(default=None, gt=0.0)
    has_audio: bool


class AudioExtractionResult(BaseModel):
    """Result of FFmpeg speech-ready WAV audio extraction."""

    extracted: bool
    format: str | None = None
    sample_rate_hz: int | None = None
    channels: int | None = None
    storage_key: str | None = None
    reason: str | None = None


class ExtractedFrame(BaseModel):
    """Single sampled JPEG video frame with timestamp metadata."""

    index: int = Field(ge=1)
    timestamp_seconds: float = Field(ge=0.0)
    storage_key: str
    width: int | None = None
    height: int | None = None


class MediaProcessingRecord(BaseModel):
    """Persisted media processing state and outputs for an uploaded video."""

    video_id: str
    status: MediaProcessingStatus = MediaProcessingStatus.NOT_STARTED
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None
    metadata: VideoMetadata | None = None
    audio: AudioExtractionResult | None = None
    frames: list[ExtractedFrame] = Field(default_factory=list)


class MediaProcessingResponse(BaseModel):
    """Public API response for media processing status and extracted metadata."""

    video_id: str
    status: MediaProcessingStatus
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None
    metadata: VideoMetadata | None = None
    audio: AudioExtractionResult | None = None
    frames: list[ExtractedFrame] = Field(default_factory=list)
    frame_count: int = Field(default=0, ge=0)

    @classmethod
    def from_record(cls, record: MediaProcessingRecord) -> "MediaProcessingResponse":
        """Build API response from a persisted MediaProcessingRecord."""
        return cls(
            video_id=record.video_id,
            status=record.status,
            started_at=record.started_at,
            completed_at=record.completed_at,
            error_code=record.error_code,
            error_message=record.error_message,
            metadata=record.metadata,
            audio=record.audio,
            frames=record.frames,
            frame_count=len(record.frames),
        )
