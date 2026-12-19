"""Provider-agnostic speech-to-text adapter contract."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from app.schemas.transcription import TranscriptSegment, TranscriptionStatus


@dataclass(frozen=True)
class ParsedTranscript:
    """Normalized transcript output produced by a TranscriptionAdapter."""

    transcript_text: str
    segments: list[TranscriptSegment] = field(default_factory=list)
    detected_language: str | None = None
    detected_languages: list[str] = field(default_factory=list)
    average_confidence: float | None = None
    language_limitations_note: str | None = None


@dataclass(frozen=True)
class TranscriptionJobPollResult:
    """Current status and optional completed payload of an async STT job."""

    status: TranscriptionStatus
    parsed_transcript: ParsedTranscript | None = None
    error_code: str | None = None
    error_message: str | None = None


class TranscriptionAdapter(Protocol):
    """Contract for speech-to-text providers (e.g., Amazon Transcribe)."""

    provider_name: str

    def validate_language_mode(self, language_mode: str) -> str:
        """Validate requested language code or detection mode."""
        ...

    def validate_configuration(self) -> None:
        """Verify provider configuration and credentials are present."""
        ...

    def stage_audio(self, video_id: str, local_audio_path: Path) -> tuple[str, str, str]:
        """Stage audio for remote processing and return (bucket, key, uri)."""
        ...

    def cleanup_staged_audio(self, bucket: str, key: str) -> None:
        """Remove staged audio artifacts after job completion or failure."""
        ...

    def start_job(
        self,
        *,
        video_id: str,
        media_uri: str,
        language_mode: str,
    ) -> str:
        """Start an asynchronous transcription job and return the provider job name."""
        ...

    def poll_job(
        self,
        job_name: str,
        *,
        requested_language_mode: str,
    ) -> TranscriptionJobPollResult:
        """Check current job status and parse transcript when completed."""
        ...
