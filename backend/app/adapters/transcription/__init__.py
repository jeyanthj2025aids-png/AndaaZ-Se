"""Speech-to-text adapter interfaces and provider implementations."""

from app.adapters.transcription.assemblyai import AssemblyAITranscribeAdapter
from app.adapters.transcription.aws_transcribe import AmazonTranscribeAdapter
from app.adapters.transcription.base import (
    ParsedTranscript,
    TranscriptionAdapter,
    TranscriptionJobPollResult,
)

__all__ = [
    "AmazonTranscribeAdapter",
    "AssemblyAITranscribeAdapter",
    "ParsedTranscript",
    "TranscriptionAdapter",
    "TranscriptionJobPollResult",
]
