"""Integration and unit tests for Phase 3 FFmpeg/FFprobe media processing."""

from pathlib import Path
import shutil
import subprocess
from unittest.mock import patch
import wave

from fastapi.testclient import TestClient
import pytest

from app.adapters.repository.sqlite import SQLiteVideoRepository
from app.core.config import (
    AppEnvironment,
    RepositoryBackend,
    Settings,
    StorageBackend,
)
from app.main import create_app
from tests.auth_helpers import attach_authenticated_test_user


def _find_installed_ffmpeg() -> tuple[str, str]:
    """Locate FFmpeg/FFprobe from PATH or standard WinGet installation."""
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
    duration_sec: float = 4.0,
    with_audio: bool = True,
    static_color: bool = False,
) -> Path:
    """Generate a real MP4 fixture using FFmpeg."""
    if static_color:
        video_input = f"color=c=orange:size=320x240:rate=10:duration={duration_sec}"
    else:
        video_input = f"testsrc=size=320x240:rate=10:duration={duration_sec}"

    cmd = [ffmpeg_exe, "-y", "-f", "lavfi", "-i", video_input]
    if with_audio:
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:sample_rate=44100:duration={duration_sec}",
            ]
        )
    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p"])
    if with_audio:
        cmd.extend(["-c:a", "aac"])
    cmd.extend(["-movflags", "+faststart", str(dest)])

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Failed to generate fixture: {proc.stderr}"
    return dest


def _generate_audio_only_mp4(ffmpeg_exe: str, dest: Path) -> Path:
    """Generate an MP4 container with an audio stream and no video stream."""
    cmd = [
        ffmpeg_exe,
        "-y",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=2",
        "-vn",
        "-c:a",
        "aac",
        "-brand",
        "isom",
        str(dest),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"Failed to generate audio-only MP4: {proc.stderr}"
    return dest


def _build_media_app(
    tmp_path: Path,
    *,
    ffmpeg_path: str,
    ffprobe_path: str,
    frame_interval: float = 10.0,
    max_frames: int = 24,
    timeout_seconds: int = 60,
):
    uploads_dir = tmp_path / "uploads"
    processed_dir = tmp_path / "processed"
    db_path = tmp_path / "andaaz_se_media.db"
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=uploads_dir,
        processing_storage_dir=processed_dir,
        sqlite_db_path=db_path,
        ffmpeg_path=ffmpeg_path,
        ffprobe_path=ffprobe_path,
        frame_sample_interval_seconds=frame_interval,
        max_extracted_frames=max_frames,
        media_process_timeout_seconds=timeout_seconds,
    )
    app = create_app(settings=settings)
    attach_authenticated_test_user(app, db_path)
    return app, uploads_dir, processed_dir, db_path


def test_process_real_video_with_audio_extracts_metadata_wav_and_frames(
    tmp_path: Path,
) -> None:
    """Real MP4 with audio extracts metadata, 16kHz mono WAV, and JPEG frames."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    fixture = _generate_sample_video(
        ffmpeg_exe,
        tmp_path / "cooking_with_audio.mp4",
        duration_sec=4.0,
        with_audio=True,
    )
    original_bytes = fixture.read_bytes()

    app, uploads_dir, processed_dir, db_path = _build_media_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
        frame_interval=2.0,
        max_frames=10,
    )

    with TestClient(app) as client:
        upload_resp = client.post(
            "/api/videos/upload",
            files={"file": ("tadka.mp4", original_bytes, "video/mp4")},
        )
        assert upload_resp.status_code == 201
        video_id = upload_resp.json()["video_id"]
        storage_key = upload_resp.json()["storage_key"]

        # Before processing begins
        initial_status = client.get(f"/api/videos/{video_id}/processing")
        assert initial_status.status_code == 200
        assert initial_status.json()["status"] == "not_started"

        # Start processing (TestClient executes BackgroundTasks before returning)
        start_resp = client.post(f"/api/videos/{video_id}/process")
        assert start_resp.status_code == 202

        status_resp = client.get(f"/api/videos/{video_id}/processing")
        assert status_resp.status_code == 200
        body = status_resp.json()

        assert body["status"] == "completed"
        assert body["error_code"] is None
        assert body["metadata"]["width"] == 320
        assert body["metadata"]["height"] == 240
        assert body["metadata"]["video_codec"] == "h264"
        assert body["metadata"]["has_audio"] is True
        assert body["metadata"]["audio_codec"] == "aac"
        assert 3.5 <= body["metadata"]["duration_seconds"] <= 4.5
        assert body["metadata"]["frame_rate"] == pytest.approx(10.0, abs=0.5)

        assert body["audio"]["extracted"] is True
        assert body["audio"]["format"] == "wav"
        assert body["audio"]["sample_rate_hz"] == 16000
        assert body["audio"]["channels"] == 1
        assert body["audio"]["storage_key"] == f"processed/{video_id}/audio.wav"

        wav_path = processed_dir / video_id / "audio.wav"
        assert wav_path.is_file()
        with wave.open(str(wav_path), "rb") as wav_file:
            assert wav_file.getframerate() == 16000
            assert wav_file.getnchannels() == 1
            assert wav_file.getsampwidth() == 2

        assert body["frame_count"] >= 2
        assert len(body["frames"]) == body["frame_count"]
        prev_ts = -1.0
        for frame in body["frames"]:
            assert frame["timestamp_seconds"] > prev_ts
            prev_ts = frame["timestamp_seconds"]
            assert frame["width"] == 320
            assert frame["height"] == 240
            frame_name = Path(frame["storage_key"]).name
            frame_path = processed_dir / video_id / "frames" / frame_name
            assert frame_path.is_file()
            assert frame_path.read_bytes().startswith(b"\xff\xd8")

        # Original uploaded file remains untouched and separate from processed output.
        assert (uploads_dir / storage_key).read_bytes() == original_bytes
        repo = SQLiteVideoRepository(db_path)
        assert repo.get_video(video_id).status.value == "media_ready"


def test_process_real_video_without_audio_succeeds_cleanly(tmp_path: Path) -> None:
    """Video without an audio stream completes frame sampling and marks audio skipped."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    fixture = _generate_sample_video(
        ffmpeg_exe,
        tmp_path / "silent_cooking.mp4",
        duration_sec=3.0,
        with_audio=False,
    )

    app, _, processed_dir, _ = _build_media_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
        frame_interval=10.0,
    )

    with TestClient(app) as client:
        upload_resp = client.post(
            "/api/videos/upload",
            files={"file": ("silent.mp4", fixture.read_bytes(), "video/mp4")},
        )
        video_id = upload_resp.json()["video_id"]

        client.post(f"/api/videos/{video_id}/process")
        body = client.get(f"/api/videos/{video_id}/processing").json()

    assert body["status"] == "completed"
    assert body["metadata"]["has_audio"] is False
    assert body["metadata"]["audio_codec"] is None
    assert body["audio"]["extracted"] is False
    assert body["audio"]["storage_key"] is None
    assert "audio stream" in body["audio"]["reason"].lower()
    assert not (processed_dir / video_id / "audio.wav").exists()
    assert body["frame_count"] >= 1


def test_process_corrupted_video_fails_with_clear_error(tmp_path: Path) -> None:
    """Corrupted MP4 bytes fail decodability validation and record failure details."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    corrupted_mp4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2" + (b"\xff" * 256)

    app, _, _, db_path = _build_media_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )

    with TestClient(app) as client:
        upload_resp = client.post(
            "/api/videos/upload",
            files={"file": ("corrupt.mp4", corrupted_mp4, "video/mp4")},
        )
        assert upload_resp.status_code == 201
        video_id = upload_resp.json()["video_id"]

        client.post(f"/api/videos/{video_id}/process")
        body = client.get(f"/api/videos/{video_id}/processing").json()

    assert body["status"] == "failed"
    assert body["error_code"] == "corrupted_video"
    assert body["error_message"]
    assert SQLiteVideoRepository(db_path).get_video(video_id).status.value == "failed"


def test_process_video_with_no_video_stream_fails_cleanly(tmp_path: Path) -> None:
    """Audio-only MP4 is rejected during media probing with missing_video_stream."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    audio_only = _generate_audio_only_mp4(ffmpeg_exe, tmp_path / "audio_only.mp4")

    app, _, _, _ = _build_media_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )

    with TestClient(app) as client:
        upload_resp = client.post(
            "/api/videos/upload",
            files={"file": ("only_audio.mp4", audio_only.read_bytes(), "video/mp4")},
        )
        assert upload_resp.status_code == 201
        video_id = upload_resp.json()["video_id"]

        client.post(f"/api/videos/{video_id}/process")
        body = client.get(f"/api/videos/{video_id}/processing").json()

    assert body["status"] == "failed"
    assert body["error_code"] == "missing_video_stream"


def test_process_fails_with_503_when_ffmpeg_unavailable(tmp_path: Path) -> None:
    """Missing FFmpeg/FFprobe fails loudly with 503 and Windows install instructions."""
    ffmpeg_exe, _ = _find_installed_ffmpeg()
    fixture = _generate_sample_video(
        ffmpeg_exe,
        tmp_path / "valid.mp4",
        duration_sec=2.0,
        with_audio=True,
    )

    app, _, _, _ = _build_media_app(
        tmp_path,
        ffmpeg_path="nonexistent_ffmpeg_executable",
        ffprobe_path="nonexistent_ffprobe_executable",
    )

    with TestClient(app) as client:
        upload_resp = client.post(
            "/api/videos/upload",
            files={"file": ("valid.mp4", fixture.read_bytes(), "video/mp4")},
        )
        video_id = upload_resp.json()["video_id"]

        process_resp = client.post(f"/api/videos/{video_id}/process")

    assert process_resp.status_code == 503
    assert process_resp.json()["error"]["code"] == "ffmpeg_unavailable"
    assert "winget install Gyan.FFmpeg" in process_resp.json()["error"]["message"]


def test_resolve_media_tools_fails_when_not_on_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Default 'ffmpeg'/'ffprobe' resolution fails clearly when PATH lacks them."""
    from app.core.exceptions import AppError
    from app.services.media import resolve_media_tools

    monkeypatch.setenv("PATH", "")
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        ffmpeg_path="ffmpeg",
        ffprobe_path="ffprobe",
    )

    with pytest.raises(AppError) as exc_info:
        resolve_media_tools(settings)

    assert exc_info.value.code == "ffmpeg_unavailable"
    assert exc_info.value.status_code == 503


def test_process_handles_subprocess_timeout_cleanly(tmp_path: Path) -> None:
    """Timeouts during FFmpeg execution mark the job failed with media_processing_timeout."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    fixture = _generate_sample_video(
        ffmpeg_exe,
        tmp_path / "timeout.mp4",
        duration_sec=2.0,
        with_audio=True,
    )

    app, _, _, _ = _build_media_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
        timeout_seconds=1,
    )

    with TestClient(app) as client:
        upload_resp = client.post(
            "/api/videos/upload",
            files={"file": ("timeout.mp4", fixture.read_bytes(), "video/mp4")},
        )
        video_id = upload_resp.json()["video_id"]

        with patch(
            "app.services.media.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["ffprobe"], timeout=1),
        ):
            client.post(f"/api/videos/{video_id}/process")

        body = client.get(f"/api/videos/{video_id}/processing").json()

    assert body["status"] == "failed"
    assert body["error_code"] == "media_processing_timeout"
    assert "timed out" in body["error_message"].lower()


def test_frame_sampling_respects_max_limit_and_avoids_duplicates(
    tmp_path: Path,
) -> None:
    """Frame sampling enforces MAX_EXTRACTED_FRAMES and drops static duplicate frames."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()

    # 1) Dynamic 12s video with 2s interval but max_frames=3 -> capped at 3 frames.
    dynamic_fixture = _generate_sample_video(
        ffmpeg_exe,
        tmp_path / "dynamic_12s.mp4",
        duration_sec=12.0,
        with_audio=False,
        static_color=False,
    )
    app_capped, _, _, _ = _build_media_app(
        tmp_path / "capped",
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
        frame_interval=2.0,
        max_frames=3,
    )
    with TestClient(app_capped) as client:
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("dynamic.mp4", dynamic_fixture.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid}/process")
        capped_body = client.get(f"/api/videos/{vid}/processing").json()

    assert capped_body["status"] == "completed"
    assert capped_body["frame_count"] <= 3
    assert capped_body["frame_count"] >= 2

    # 2) Completely static 10s solid-color video -> mpdecimate deduplicates to 1 frame.
    static_fixture = _generate_sample_video(
        ffmpeg_exe,
        tmp_path / "static_10s.mp4",
        duration_sec=10.0,
        with_audio=False,
        static_color=True,
    )
    app_dedup, _, _, _ = _build_media_app(
        tmp_path / "dedup",
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
        frame_interval=2.0,
        max_frames=10,
    )
    with TestClient(app_dedup) as client:
        vid_static = client.post(
            "/api/videos/upload",
            files={"file": ("static.mp4", static_fixture.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid_static}/process")
        dedup_body = client.get(f"/api/videos/{vid_static}/processing").json()

    assert dedup_body["status"] == "completed"
    assert dedup_body["frame_count"] == 1
