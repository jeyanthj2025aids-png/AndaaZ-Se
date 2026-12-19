"""Unit and API tests for Phase 4 Amazon Transcribe speech-to-text integration."""

from pathlib import Path
import shutil
import subprocess
from unittest.mock import MagicMock, patch

from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
import pytest

from app.adapters.transcription.aws_transcribe import (
    AmazonTranscribeAdapter,
    parse_aws_transcribe_payload,
)
from app.api.dependencies import get_transcription_adapter
from app.core.config import (
    AppEnvironment,
    RepositoryBackend,
    Settings,
    StorageBackend,
)
from app.main import create_app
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


def _generate_sample_video(
    ffmpeg_exe: str,
    dest: Path,
    *,
    with_audio: bool = True,
) -> Path:
    cmd = [
        ffmpeg_exe,
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=320x240:rate=10:duration=2",
    ]
    if with_audio:
        cmd.extend(["-f", "lavfi", "-i", "sine=frequency=440:duration=2"])
    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p"])
    if with_audio:
        cmd.extend(["-c:a", "aac"])
    cmd.extend(["-movflags", "+faststart", str(dest)])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    return dest


def _build_stt_app(
    tmp_path: Path,
    *,
    ffmpeg_path: str,
    ffprobe_path: str,
    aws_region: str | None = "ap-south-1",
    transcribe_bucket: str | None = "andaaz-se-test-bucket",
):
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=tmp_path / "andaaz_se_stt.db",
        ffmpeg_path=ffmpeg_path,
        ffprobe_path=ffprobe_path,
        aws_region=aws_region,
        aws_transcribe_s3_bucket=transcribe_bucket,
        aws_transcribe_poll_interval_seconds=0.2,
        aws_transcribe_timeout_seconds=15,
    )
    app = create_app(settings=settings)
    attach_authenticated_test_user(app, settings.sqlite_db_path)
    return app, settings


def _make_fake_session(*, has_credentials: bool = True):
    """Build a mock boto3 Session with configurable credentials and clients."""
    session = MagicMock()
    if has_credentials:
        creds = MagicMock()
        creds.access_key = "AKIATESTKEY"
        creds.secret_key = "TESTSECRETKEY"
        frozen = MagicMock()
        frozen.access_key = "AKIATESTKEY"
        frozen.secret_key = "TESTSECRETKEY"
        creds.get_frozen_credentials.return_value = frozen
        session.get_credentials.return_value = creds
    else:
        session.get_credentials.return_value = None

    s3_client = MagicMock()
    transcribe_client = MagicMock()

    def _client(service_name: str, **_kwargs):
        if service_name == "s3":
            return s3_client
        if service_name == "transcribe":
            return transcribe_client
        raise ValueError(service_name)

    session.client.side_effect = _client
    return session, s3_client, transcribe_client


def test_parse_aws_transcribe_payload_with_audio_segments_and_tamil_text() -> None:
    """Parses original Tamil transcript, timestamps, language, and item confidences."""
    raw_payload = {
        "results": {
            "language_code": "ta-IN",
            "transcripts": [
                {"transcript": "முதலில் எண்ணெய் ஊற்றி கடுகு சேர்க்கவும்."}
            ],
            "items": [
                {
                    "start_time": "0.10",
                    "end_time": "0.80",
                    "type": "pronunciation",
                    "alternatives": [{"confidence": "0.96", "content": "முதலில்"}],
                },
                {
                    "start_time": "0.85",
                    "end_time": "1.40",
                    "type": "pronunciation",
                    "alternatives": [{"confidence": "0.92", "content": "எண்ணெய்"}],
                },
                {
                    "start_time": "1.45",
                    "end_time": "2.00",
                    "type": "pronunciation",
                    "alternatives": [{"confidence": "0.88", "content": "ஊற்றி"}],
                },
                {
                    "start_time": "2.05",
                    "end_time": "2.60",
                    "type": "pronunciation",
                    "alternatives": [{"confidence": "0.90", "content": "கடுகு"}],
                },
                {
                    "start_time": "2.65",
                    "end_time": "3.20",
                    "type": "pronunciation",
                    "alternatives": [{"confidence": "0.94", "content": "சேர்க்கவும்"}],
                },
                {
                    "type": "punctuation",
                    "alternatives": [{"confidence": "0.0", "content": "."}],
                },
            ],
            "audio_segments": [
                {
                    "id": 0,
                    "transcript": "முதலில் எண்ணெய் ஊற்றி கடுகு சேர்க்கவும்.",
                    "start_time": "0.10",
                    "end_time": "3.20",
                    "items": [0, 1, 2, 3, 4, 5],
                }
            ],
        }
    }

    parsed = parse_aws_transcribe_payload(
        raw_payload, requested_language_mode="ta-IN"
    )
    assert parsed.transcript_text == "முதலில் எண்ணெய் ஊற்றி கடுகு சேர்க்கவும்."
    assert parsed.detected_language == "ta-IN"
    assert parsed.detected_languages == ["ta-IN"]
    assert parsed.average_confidence == pytest.approx(0.92, abs=1e-4)
    assert len(parsed.segments) == 1
    assert parsed.segments[0].start_time_seconds == 0.1
    assert parsed.segments[0].end_time_seconds == 3.2
    assert parsed.segments[0].confidence == pytest.approx(0.92, abs=1e-4)
    assert parsed.language_limitations_note is not None


def test_parse_aws_transcribe_payload_fallback_items_and_multilang() -> None:
    """Groups items into segments when audio_segments is omitted and surfaces multi-lang info."""
    raw_payload = {
        "results": {
            "language_identification": [
                {"code": "en-IN", "score": 0.65},
                {"code": "ta-IN", "score": 0.35},
            ],
            "transcripts": [{"transcript": "Heat oil. Add mustard seeds."}],
            "items": [
                {
                    "start_time": "0.00",
                    "end_time": "0.40",
                    "type": "pronunciation",
                    "language_code": "en-IN",
                    "alternatives": [{"confidence": "0.95", "content": "Heat"}],
                },
                {
                    "start_time": "0.45",
                    "end_time": "0.80",
                    "type": "pronunciation",
                    "language_code": "en-IN",
                    "alternatives": [{"confidence": "0.91", "content": "oil"}],
                },
                {
                    "type": "punctuation",
                    "alternatives": [{"confidence": "0.0", "content": "."}],
                },
                {
                    "start_time": "2.80",
                    "end_time": "3.10",
                    "type": "pronunciation",
                    "language_code": "ta-IN",
                    "alternatives": [{"confidence": "0.85", "content": "Add"}],
                },
                {
                    "start_time": "3.15",
                    "end_time": "3.90",
                    "type": "pronunciation",
                    "language_code": "ta-IN",
                    "alternatives": [{"confidence": "0.89", "content": "mustard"}],
                },
                {
                    "type": "punctuation",
                    "alternatives": [{"confidence": "0.0", "content": "."}],
                },
            ],
        }
    }

    parsed = parse_aws_transcribe_payload(
        raw_payload, requested_language_mode="multi"
    )
    assert parsed.detected_language == "en-IN"
    assert parsed.detected_languages == ["en-IN", "ta-IN"]
    assert len(parsed.segments) == 2
    assert parsed.segments[0].text == "Heat oil."
    assert parsed.segments[0].start_time_seconds == 0.0
    assert parsed.segments[0].end_time_seconds == 0.8
    assert parsed.segments[1].text == "Add mustard."
    assert parsed.segments[1].language_code == "ta-IN"
    assert "code-switching" in (parsed.language_limitations_note or "").lower()


def test_app_starts_without_aws_and_rejects_missing_aws_config(
    tmp_path: Path,
) -> None:
    """App starts cleanly without AWS credentials; transcribe returns clear 503."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample = _generate_sample_video(ffmpeg_exe, tmp_path / "sample.mp4", with_audio=True)

    app, _ = _build_stt_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
        aws_region=None,
        transcribe_bucket=None,
    )

    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("cook.mp4", sample.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid}/process")

        resp = client.post(
            f"/api/videos/{vid}/transcribe",
            json={"language_mode": "en-IN"},
        )

    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "aws_configuration_error"


def test_transcribe_fails_with_503_when_aws_credentials_missing(
    tmp_path: Path,
) -> None:
    """Missing AWS credential chain returns 503 aws_credentials_missing without fake output."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample = _generate_sample_video(ffmpeg_exe, tmp_path / "sample.mp4", with_audio=True)

    app, settings = _build_stt_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    session, _, _ = _make_fake_session(has_credentials=False)
    app.dependency_overrides[get_transcription_adapter] = lambda: AmazonTranscribeAdapter(
        settings=settings, session=session
    )

    with TestClient(app) as client:
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("cook.mp4", sample.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid}/process")

        resp = client.post(
            f"/api/videos/{vid}/transcribe",
            json={"language_mode": "ta-IN"},
        )

    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "aws_credentials_missing"


def test_transcribe_rejects_unsupported_language_and_missing_audio(
    tmp_path: Path,
) -> None:
    """Rejects unsupported language codes (400) and silent videos (422)."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    video_with_audio = _generate_sample_video(
        ffmpeg_exe, tmp_path / "with_audio.mp4", with_audio=True
    )
    silent_video = _generate_sample_video(
        ffmpeg_exe, tmp_path / "silent.mp4", with_audio=False
    )

    app, settings = _build_stt_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    session, _, _ = _make_fake_session(has_credentials=True)
    app.dependency_overrides[get_transcription_adapter] = lambda: AmazonTranscribeAdapter(
        settings=settings, session=session
    )

    with TestClient(app) as client:
        vid_audio = client.post(
            "/api/videos/upload",
            files={"file": ("with_audio.mp4", video_with_audio.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid_audio}/process")

        bad_lang = client.post(
            f"/api/videos/{vid_audio}/transcribe",
            json={"language_mode": "fr-FR"},
        )
        assert bad_lang.status_code == 400
        assert bad_lang.json()["error"]["code"] == "unsupported_language"

        vid_silent = client.post(
            "/api/videos/upload",
            files={"file": ("silent.mp4", silent_video.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid_silent}/process")

        no_audio_resp = client.post(
            f"/api/videos/{vid_silent}/transcribe",
            json={"language_mode": "en-IN"},
        )
        assert no_audio_resp.status_code == 422
        assert no_audio_resp.json()["error"]["code"] == "no_audio_for_transcription"


def test_transcribe_end_to_end_mocked_aws_success_and_cleanup(
    tmp_path: Path,
) -> None:
    """Stages extracted WAV to S3, polls Transcribe IN_PROGRESS->COMPLETED, saves transcript."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample = _generate_sample_video(ffmpeg_exe, tmp_path / "cook.mp4", with_audio=True)

    app, settings = _build_stt_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    session, s3_client, transcribe_client = _make_fake_session(has_credentials=True)
    transcribe_client.get_transcription_job.side_effect = [
        {"TranscriptionJob": {"TranscriptionJobStatus": "IN_PROGRESS"}},
        {
            "TranscriptionJob": {
                "TranscriptionJobStatus": "COMPLETED",
                "Transcript": {
                    "TranscriptFileUri": "https://transcribe.example/result.json"
                },
            }
        },
    ]

    mock_http_resp = MagicMock()
    mock_http_resp.json.return_value = {
        "results": {
            "language_code": "en-IN",
            "transcripts": [{"transcript": "Heat two spoons of oil in a kadai."}],
            "items": [
                {
                    "start_time": "0.1",
                    "end_time": "0.5",
                    "type": "pronunciation",
                    "alternatives": [{"confidence": "0.97", "content": "Heat"}],
                },
                {
                    "start_time": "0.6",
                    "end_time": "1.2",
                    "type": "pronunciation",
                    "alternatives": [{"confidence": "0.93", "content": "oil"}],
                },
                {
                    "type": "punctuation",
                    "alternatives": [{"confidence": "0.0", "content": "."}],
                },
            ],
            "audio_segments": [
                {
                    "id": 0,
                    "transcript": "Heat two spoons of oil in a kadai.",
                    "start_time": "0.1",
                    "end_time": "1.2",
                    "items": [0, 1, 2],
                }
            ],
        }
    }

    app.dependency_overrides[get_transcription_adapter] = lambda: AmazonTranscribeAdapter(
        settings=settings, session=session
    )

    with (
        patch("app.adapters.transcription.aws_transcribe.httpx.get", return_value=mock_http_resp),
        TestClient(app) as client,
    ):
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("cook.mp4", sample.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid}/process")

        not_started = client.get(f"/api/videos/{vid}/transcription")
        assert not_started.status_code == 200
        assert not_started.json()["status"] == "not_started"

        start_resp = client.post(
            f"/api/videos/{vid}/transcribe",
            json={"language_mode": "en-IN"},
        )
        assert start_resp.status_code == 202

        done = client.get(f"/api/videos/{vid}/transcription").json()

    assert done["status"] == "completed"
    assert done["provider"] == "aws_transcribe"
    assert done["detected_language"] == "en-IN"
    assert done["transcript_text"] == "Heat two spoons of oil in a kadai."
    assert done["segment_count"] == 1
    assert done["average_confidence"] == pytest.approx(0.95, abs=1e-4)
    assert s3_client.upload_file.call_count == 1
    assert s3_client.delete_object.call_count == 1
    assert (
        transcribe_client.start_transcription_job.call_args.kwargs["LanguageCode"]
        == "en-IN"
    )


def test_transcribe_handles_aws_service_errors_and_failed_jobs(
    tmp_path: Path,
) -> None:
    """AWS ClientError and FAILED job statuses persist real error details and clean up S3."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample = _generate_sample_video(ffmpeg_exe, tmp_path / "cook.mp4", with_audio=True)

    app, settings = _build_stt_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    session, s3_client, transcribe_client = _make_fake_session(has_credentials=True)
    transcribe_client.start_transcription_job.side_effect = ClientError(
        {
            "Error": {
                "Code": "AccessDeniedException",
                "Message": "User is not authorized to perform transcribe:StartTranscriptionJob",
            }
        },
        "StartTranscriptionJob",
    )
    app.dependency_overrides[get_transcription_adapter] = lambda: AmazonTranscribeAdapter(
        settings=settings, session=session
    )

    with TestClient(app) as client:
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("cook.mp4", sample.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid}/process")
        client.post(f"/api/videos/{vid}/transcribe", json={"language_mode": "hi-IN"})
        err_body = client.get(f"/api/videos/{vid}/transcription").json()

    assert err_body["status"] == "failed"
    assert err_body["error_code"] == "aws_permissions_error"
    assert "AccessDeniedException" in err_body["error_message"]
    assert s3_client.delete_object.call_count == 1

    # Also test AWS job returning TranscriptionJobStatus == FAILED
    transcribe_client.start_transcription_job.side_effect = None
    transcribe_client.get_transcription_job.return_value = {
        "TranscriptionJob": {
            "TranscriptionJobStatus": "FAILED",
            "FailureReason": "Invalid audio encoding.",
        }
    }
    with TestClient(app) as client:
        client.post(f"/api/videos/{vid}/transcribe", json={"language_mode": "auto"})
        failed_job = client.get(f"/api/videos/{vid}/transcription").json()

    assert failed_job["status"] == "failed"
    assert failed_job["error_code"] == "aws_transcribe_job_failed"
    assert "Invalid audio encoding" in failed_job["error_message"]
    assert (
        transcribe_client.start_transcription_job.call_args.kwargs["IdentifyLanguage"]
        is True
    )
