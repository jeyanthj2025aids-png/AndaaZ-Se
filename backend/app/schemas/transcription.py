"""Pydantic schemas for speech-to-text transcription jobs and structured transcripts."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class TranscriptionStatus(str, Enum):
    """Lifecycle states for asynchronous speech-to-text transcription jobs."""

    NOT_STARTED = "not_started"
    QUEUED = "queued"
    UPLOADING_AUDIO = "uploading_audio"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"


ACTIVE_TRANSCRIPTION_STATUSES = {
    TranscriptionStatus.QUEUED,
    TranscriptionStatus.UPLOADING_AUDIO,
    TranscriptionStatus.IN_PROGRESS,
}


class TranscriptionLanguageMode(str, Enum):
    """Supported language modes for Amazon Transcribe."""

    TA_IN = "ta-IN"
    EN_IN = "en-IN"
    HI_IN = "hi-IN"
    AUTO_SINGLE = "auto"
    AUTO_MULTI = "multi"


class TranscriptSegment(BaseModel):
    """Timestamped segment preserving original spoken text and confidence."""

    index: int = Field(ge=1)
    start_time_seconds: float | None = Field(default=None, ge=0.0)
    end_time_seconds: float | None = Field(default=None, ge=0.0)
    text: str
    language_code: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class StartTranscriptionRequest(BaseModel):
    """Request payload to start speech-to-text transcription."""

    language_mode: str = Field(
        default=TranscriptionLanguageMode.EN_IN.value,
        description="Supported language code (ta-IN, en-IN, hi-IN) or 'auto' / 'multi'.",
    )


class TranscriptionRecord(BaseModel):
    """Persisted speech-to-text transcription record for a video."""

    video_id: str
    provider: str = "aws_transcribe"
    job_name: str | None = None
    status: TranscriptionStatus = TranscriptionStatus.NOT_STARTED
    requested_language_mode: str = TranscriptionLanguageMode.EN_IN.value
    detected_language: str | None = None
    detected_languages: list[str] = Field(default_factory=list)
    average_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    transcript_text: str | None = None
    segments: list[TranscriptSegment] = Field(default_factory=list)
    language_limitations_note: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None


class TranscriptionResponse(BaseModel):
    """Public API response for speech-to-text status and transcript results."""

    video_id: str
    provider: str = "aws_transcribe"
    job_name: str | None = None
    status: TranscriptionStatus
    requested_language_mode: str = TranscriptionLanguageMode.EN_IN.value
    detected_language: str | None = None
    detected_languages: list[str] = Field(default_factory=list)
    average_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    transcript_text: str | None = None
    segments: list[TranscriptSegment] = Field(default_factory=list)
    segment_count: int = Field(default=0, ge=0)
    language_limitations_note: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None

    @classmethod
    def from_record(cls, record: TranscriptionRecord) -> "TranscriptionResponse":
        """Create API response from a persisted TranscriptionRecord."""
        return cls(
            video_id=record.video_id,
            provider=record.provider,
            job_name=record.job_name,
            status=record.status,
            requested_language_mode=record.requested_language_mode,
            detected_language=record.detected_language,
            detected_languages=record.detected_languages,
            average_confidence=record.average_confidence,
            transcript_text=record.transcript_text,
            segments=record.segments,
            segment_count=len(record.segments),
            language_limitations_note=record.language_limitations_note,
            started_at=record.started_at,
            completed_at=record.completed_at,
            error_code=record.error_code,
            error_message=record.error_message,
        )
