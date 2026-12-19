"""Tests for AssemblyAI speech-to-text configuration, adapter, and API integration."""

import json
from pathlib import Path
import shutil
import subprocess

from fastapi.testclient import TestClient
import httpx
import pytest

from app.adapters.transcription.assemblyai import (
    AssemblyAITranscribeAdapter,
    parse_assemblyai_payload,
)
from app.adapters.transcription.aws_transcribe import AmazonTranscribeAdapter
from app.api.dependencies import get_transcription_adapter
from app.core.config import (
    AppEnvironment,
    RepositoryBackend,
    STTProvider,
    Settings,
    StorageBackend,
)
from app.core.exceptions import AppError
from app.main import create_app
from app.schemas.transcription import TranscriptionStatus
from tests.auth_helpers import attach_authenticated_test_user


def _find_installed_ffmpeg() -> tuple[str, str]:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg and ffprobe:
        return ffmpeg, ffprobe
    winget_root = Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"
    if winget_root.is_dir():
        found_ffmpeg = next(winget_root.rglob("ffmpeg.exe"), None)
        found_ffprobe = next(winget_root.rglob("ffprobe.exe"), None)
        if found_ffmpeg and found_ffprobe:
            return str(found_ffmpeg), str(found_ffprobe)
    pytest.skip("FFmpeg/FFprobe not available in test environment.")


def _generate_sample_video(ffmpeg_exe: str, dest: Path) -> Path:
    cmd = [
        ffmpeg_exe,
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=320x240:rate=10:duration=2",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=2",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        str(dest),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    return dest


def _assemblyai_settings(
    tmp_path: Path,
    *,
    api_key: str | None = "test-aai-key",
    ffmpeg_path: str = "ffmpeg",
    ffprobe_path: str = "ffprobe",
    poll_interval: float = 0.2,
    timeout_seconds: int = 15,
) -> Settings:
    return Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        stt_provider=STTProvider.ASSEMBLYAI,
        assemblyai_api_key=api_key,
        assemblyai_poll_interval_seconds=poll_interval,
        assemblyai_timeout_seconds=timeout_seconds,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=tmp_path / "andaaz_se_aai.db",
        ffmpeg_path=ffmpeg_path,
        ffprobe_path=ffprobe_path,
    )


def test_provider_selection_and_blank_key_normalization(tmp_path: Path) -> None:
    """Default stays aws_transcribe; assemblyai selects AssemblyAITranscribeAdapter and normalizes blank keys."""
    default_settings = Settings(_env_file=None, app_env=AppEnvironment.TEST)
    assert default_settings.stt_provider == STTProvider.AWS_TRANSCRIBE
    assert isinstance(get_transcription_adapter(default_settings), AmazonTranscribeAdapter)

    blank_key_settings = _assemblyai_settings(tmp_path, api_key="   ")
    assert blank_key_settings.effective_assemblyai_api_key is None
    adapter = get_transcription_adapter(blank_key_settings)
    assert isinstance(adapter, AssemblyAITranscribeAdapter)


def test_missing_assemblyai_api_key_raises_503(tmp_path: Path) -> None:
    """Missing or blank ASSEMBLYAI_API_KEY fails fast with assemblyai_configuration_error."""
    settings = _assemblyai_settings(tmp_path, api_key=None)
    adapter = AssemblyAITranscribeAdapter(settings=settings)
    with pytest.raises(AppError) as exc_info:
        adapter.validate_configuration()
    assert exc_info.value.code == "assemblyai_configuration_error"
    assert exc_info.value.status_code == 503


def test_parse_assemblyai_payload_words_and_tamil_metadata() -> None:
    """Parses millisecond word timestamps into seconds and preserves Tamil text and confidence."""
    payload = {
        "id": "job-123",
        "status": "completed",
        "language_code": "ta",
        "text": "முதலில் எண்ணெய் ஊற்றவும். பின்னர் கடுகு சேர்க்கவும்.",
        "words": [
            {"text": "முதலில்", "start": 100, "end": 550, "confidence": 0.94},
            {"text": "எண்ணெய்", "start": 600, "end": 1100, "confidence": 0.91},
            {"text": "ஊற்றவும்.", "start": 1150, "end": 1750, "confidence": 0.89},
            {"text": "பின்னர்", "start": 2100, "end": 2600, "confidence": 0.93},
            {"text": "கடுகு", "start": 2650, "end": 3000, "confidence": 0.95},
            {"text": "சேர்க்கவும்.", "start": 3050, "end": 3700, "confidence": 0.90},
        ],
    }

    parsed = parse_assemblyai_payload(payload, requested_language_mode="ta-IN")
    assert parsed.detected_language == "ta-IN"
    assert parsed.detected_languages == ["ta-IN"]
    assert parsed.transcript_text == "முதலில் எண்ணெய் ஊற்றவும். பின்னர் கடுகு சேர்க்கவும்."
    assert len(parsed.segments) == 2
    assert parsed.segments[0].start_time_seconds == 0.1
    assert parsed.segments[0].end_time_seconds == 1.75
    assert parsed.segments[1].start_time_seconds == 2.1
    assert parsed.segments[1].end_time_seconds == 3.7
    assert parsed.average_confidence == pytest.approx(0.92, abs=1e-4)
    assert parsed.language_limitations_note is not None


def test_invalid_credentials_raises_auth_error(tmp_path: Path) -> None:
    """HTTP 401/403 from AssemblyAI maps to assemblyai_auth_error."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "Authentication error, invalid API key"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = AssemblyAITranscribeAdapter(
        settings=_assemblyai_settings(tmp_path),
        client=client,
        retry_delays=(),
    )
    with pytest.raises(AppError) as exc_info:
        adapter.start_job(
            video_id="vid-1",
            media_uri="https://cdn.assemblyai.com/upload/abc",
            language_mode="en-IN",
        )
    assert exc_info.value.code == "assemblyai_auth_error"
    assert exc_info.value.status_code == 502


def test_rate_limit_retries_and_raises_429_when_exhausted(tmp_path: Path) -> None:
    """HTTP 429 retries according to retry_delays and raises assemblyai_rate_limited if exhausted."""
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(429, json={"error": "Rate limit exceeded"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = AssemblyAITranscribeAdapter(
        settings=_assemblyai_settings(tmp_path),
        client=client,
        retry_delays=(0.0, 0.0),
    )
    with pytest.raises(AppError) as exc_info:
        adapter.poll_job("job-rate-limit", requested_language_mode="en-IN")
    assert attempts == 3
    assert exc_info.value.code == "assemblyai_rate_limited"
    assert exc_info.value.status_code == 429


def test_http_timeout_retries_and_raises_504(tmp_path: Path) -> None:
    """httpx.TimeoutException retries and surfaces assemblyai_timeout (504)."""
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("Timed out", request=request)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = AssemblyAITranscribeAdapter(
        settings=_assemblyai_settings(tmp_path),
        client=client,
        retry_delays=(0.0,),
    )
    with pytest.raises(AppError) as exc_info:
        adapter.poll_job("job-timeout", requested_language_mode="multi")
    assert attempts == 2
    assert exc_info.value.code == "assemblyai_timeout"
    assert exc_info.value.status_code == 504


def test_end_to_end_assemblyai_transcription_with_ffmpeg_and_sqlite(tmp_path: Path) -> None:
    """Full upload -> FFmpeg process -> AssemblyAI transcription -> SQLite persistence."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    settings = _assemblyai_settings(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    app = create_app(settings=settings)
    attach_authenticated_test_user(app, settings.sqlite_db_path)

    submitted_payloads: list[dict] = []
    poll_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal poll_count
        if request.method == "POST" and request.url.path == "/v2/upload":
            assert request.headers.get("Authorization") == "test-aai-key"
            assert len(request.content) > 0
            return httpx.Response(
                200,
                json={"upload_url": "https://cdn.assemblyai.com/upload/test-wav"},
            )
        if request.method == "POST" and request.url.path == "/v2/transcript":
            body = json.loads(request.content.decode("utf-8"))
            submitted_payloads.append(body)
            return httpx.Response(
                200,
                json={"id": "aai-job-001", "status": "queued"},
            )
        if request.method == "GET" and request.url.path == "/v2/transcript/aai-job-001":
            poll_count += 1
            if poll_count == 1:
                return httpx.Response(
                    200,
                    json={"id": "aai-job-001", "status": "processing"},
                )
            return httpx.Response(
                200,
                json={
                    "id": "aai-job-001",
                    "status": "completed",
                    "language_code": "en",
                    "text": "Heat two teaspoons of oil in the pan.",
                    "utterances": [
                        {
                            "start": 200,
                            "end": 2600,
                            "text": "Heat two teaspoons of oil in the pan.",
                            "confidence": 0.96,
                        }
                    ],
                },
            )
        raise AssertionError(f"Unexpected request: {request.method} {request.url}")

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = AssemblyAITranscribeAdapter(
        settings=settings,
        client=mock_client,
        retry_delays=(),
    )
    app.dependency_overrides[get_transcription_adapter] = lambda: adapter

    sample_video = _generate_sample_video(ffmpeg_exe, tmp_path / "sample.mp4")
    with TestClient(app) as client:
        with sample_video.open("rb") as handle:
            upload_resp = client.post(
                "/api/videos/upload",
                files={"file": ("sample.mp4", handle, "video/mp4")},
            )
        assert upload_resp.status_code == 201, upload_resp.text
        video_id = upload_resp.json()["video_id"]

        process_resp = client.post(f"/api/videos/{video_id}/process")
        assert process_resp.status_code == 202, process_resp.text

        transcribe_resp = client.post(
            f"/api/videos/{video_id}/transcribe",
            json={"language_mode": "multi"},
        )
        assert transcribe_resp.status_code == 202, transcribe_resp.text

        status_resp = client.get(f"/api/videos/{video_id}/transcription")
        assert status_resp.status_code == 200, status_resp.text
        body = status_resp.json()
        assert body["provider"] == "assemblyai"
        assert body["status"] == TranscriptionStatus.COMPLETED.value
        assert body["job_name"] == "aai-job-001"
        assert body["detected_language"] == "en-IN"
        assert body["transcript_text"] == "Heat two teaspoons of oil in the pan."
        assert body["segment_count"] == 1
        assert body["segments"][0]["start_time_seconds"] == 0.2
        assert body["segments"][0]["end_time_seconds"] == 2.6
        assert body["average_confidence"] == 0.96
        assert body["language_limitations_note"] is not None

    assert submitted_payloads == [
        {
            "audio_url": "https://cdn.assemblyai.com/upload/test-wav",
            "language_detection": True,
            "speech_models": ["assemblyai-stt-3-7", "universal-2"],
        }
    ]
