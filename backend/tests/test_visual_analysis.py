"""Unit and API tests for Phase 5 Gemini visual frame analysis."""

import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
import pytest

from app.adapters.vision.gemini_vision import GeminiVisionAdapter
from app.api.dependencies import get_vision_adapter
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


def _generate_sample_video(ffmpeg_exe: str, dest: Path, *, duration_sec: float = 4.0) -> Path:
    cmd = [
        ffmpeg_exe,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=size=320x240:rate=10:duration={duration_sec}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(dest),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    return dest


def _build_vision_app(
    tmp_path: Path,
    *,
    ffmpeg_path: str,
    ffprobe_path: str,
    gemini_api_key: str | None = "test-gemini-key",
    gemini_model: str = "gemini-3.5-flash-lite",
    frame_interval: float = 2.0,
):
    db_path = tmp_path / "andaaz_se_vision.db"
    processed_dir = tmp_path / "processed"
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=processed_dir,
        sqlite_db_path=db_path,
        ffmpeg_path=ffmpeg_path,
        ffprobe_path=ffprobe_path,
        frame_sample_interval_seconds=frame_interval,
        gemini_api_key=gemini_api_key,
        gemini_model=gemini_model,
    )
    app = create_app(settings=settings)
    attach_authenticated_test_user(app, db_path)
    return app, settings, processed_dir, db_path


def _sample_gemini_json(timestamp: float = 0.0) -> str:
    return json.dumps(
        {
            "visible_ingredients": [
                {
                    "name": "chopped onions",
                    "estimated_quantity": "1",
                    "unit": "medium bowl",
                    "uncertainty_label": "approximate",
                },
                {
                    "name": "cooking oil",
                    "estimated_quantity": None,
                    "unit": None,
                    "uncertainty_label": "uncertain",
                },
            ],
            "cooking_actions": [
                {
                    "action": "sauteing",
                    "description": "Stirring chopped onions in heated oil inside a pan.",
                    "timestamp_seconds": timestamp,
                }
            ],
            "utensils": ["frying pan", "wooden spatula"],
            "cooking_equipment": ["gas stove"],
            "cooking_stage": "sauteing",
            "food_appearance_changes": "Onions appear translucent along the edges.",
            "observations": "Chopped onions are being stirred in a shallow frying pan.",
            "uncertainty_notes": [
                "Exact volume of oil already in the pan cannot be visually measured."
            ],
            "confidence": 0.86,
        }
    )


def test_missing_gemini_api_key_fails_cleanly_and_secret_not_exposed(tmp_path: Path) -> None:
    """Missing or blank GEMINI_API_KEY fails with 503 and settings mask secret values."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample = _generate_sample_video(ffmpeg_exe, tmp_path / "sample.mp4", duration_sec=2.0)

    app, settings, _, _ = _build_vision_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
        gemini_api_key="",
        gemini_model="",
    )
    assert settings.effective_gemini_api_key is None
    assert settings.gemini_model == "gemini-3.5-flash-lite"

    with TestClient(app) as client:
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("cook.mp4", sample.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid}/process")

        resp = client.post(f"/api/videos/{vid}/analyze-visuals")

    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "gemini_configuration_error"


def test_missing_video_and_unprocessed_video_and_missing_frames(tmp_path: Path) -> None:
    """Rejects unknown video_id (404), unprocessed video (409), and missing frames (422)."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample = _generate_sample_video(ffmpeg_exe, tmp_path / "sample.mp4", duration_sec=2.0)

    app, settings, processed_dir, _ = _build_vision_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    mock_client = MagicMock()
    app.dependency_overrides[get_vision_adapter] = lambda: GeminiVisionAdapter(
        settings=settings, client=mock_client, retry_delays=(0.0, 0.0)
    )

    with TestClient(app) as client:
        # 1. Missing video
        assert client.post("/api/videos/does-not-exist/analyze-visuals").status_code == 404
        assert client.get("/api/videos/does-not-exist/visual-analysis").status_code == 404

        # 2. Uploaded but not processed
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("cook.mp4", sample.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        not_ready = client.post(f"/api/videos/{vid}/analyze-visuals")
        assert not_ready.status_code == 409
        assert not_ready.json()["error"]["code"] == "media_not_ready"

        # 3. Processed, then extracted frame deleted from disk
        client.post(f"/api/videos/{vid}/process")
        frames_dir = processed_dir / vid / "frames"
        for jpg in frames_dir.glob("*.jpg"):
            jpg.unlink()

        missing_frames = client.post(f"/api/videos/{vid}/analyze-visuals")
        assert missing_frames.status_code == 422
        assert missing_frames.json()["error"]["code"] == "extracted_frames_missing"


def test_successful_gemini_analysis_persistence_and_retrieval(tmp_path: Path) -> None:
    """Mocked Gemini SDK analyzes all extracted frames and persists structured results."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample = _generate_sample_video(ffmpeg_exe, tmp_path / "cook.mp4", duration_sec=4.0)

    app, settings, _, db_path = _build_vision_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
        frame_interval=2.0,
    )
    mock_client = MagicMock()

    def _fake_generate_content(**_kwargs):
        resp = MagicMock()
        resp.text = _sample_gemini_json(0.0)
        return resp

    mock_client.models.generate_content.side_effect = _fake_generate_content
    app.dependency_overrides[get_vision_adapter] = lambda: GeminiVisionAdapter(
        settings=settings, client=mock_client, retry_delays=(0.0, 0.0)
    )

    with TestClient(app) as client:
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("tadka.mp4", sample.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid}/process")
        proc = client.get(f"/api/videos/{vid}/processing").json()
        expected_frames = proc["frame_count"]
        assert expected_frames >= 2

        not_started = client.get(f"/api/videos/{vid}/visual-analysis").json()
        assert not_started["status"] == "not_started"

        start_resp = client.post(f"/api/videos/{vid}/analyze-visuals")
        assert start_resp.status_code == 202
        analysis_id = start_resp.json()["analysis_id"]
        assert analysis_id

        result = client.get(f"/api/videos/{vid}/visual-analysis").json()

    assert result["status"] == "completed"
    assert result["analysis_id"] == analysis_id
    assert result["provider"] == "gemini"
    assert result["model_name"] == "gemini-3.5-flash-lite"
    assert result["total_frames"] == expected_frames
    assert result["analyzed_frame_count"] == expected_frames
    assert len(result["results"]) == expected_frames
    assert mock_client.models.generate_content.call_count == expected_frames

    first_frame = result["results"][0]
    assert first_frame["frame_index"] == 1
    assert first_frame["timestamp_seconds"] == proc["frames"][0]["timestamp_seconds"]
    assert first_frame["visible_ingredients"][0]["name"] == "chopped onions"
    assert first_frame["visible_ingredients"][1]["uncertainty_label"] == "uncertain"
    assert first_frame["cooking_actions"][0]["action"] == "sauteing"
    assert "frying pan" in first_frame["utensils"]
    assert "gas stove" in first_frame["cooking_equipment"]

    with sqlite3.connect(db_path) as conn:
        row_count = conn.execute(
            "SELECT COUNT(*) FROM video_visual_analyses WHERE video_id = ?", (vid,)
        ).fetchone()[0]
    assert row_count == 1


def test_gemini_transient_503_recovers_on_retry(tmp_path: Path) -> None:
    """Transient HTTP 503 errors are retried before succeeding."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample = _generate_sample_video(ffmpeg_exe, tmp_path / "cook.mp4", duration_sec=2.0)

    app, settings, _, _ = _build_vision_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    ok_resp = MagicMock()
    ok_resp.text = _sample_gemini_json(0.0)
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [
        genai_errors.APIError(503, {"error": {"message": "High demand"}}),
        ok_resp,
    ]
    app.dependency_overrides[get_vision_adapter] = lambda: GeminiVisionAdapter(
        settings=settings, client=mock_client, retry_delays=(0.0, 0.0)
    )

    with TestClient(app) as client:
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("cook.mp4", sample.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid}/process")
        client.post(f"/api/videos/{vid}/analyze-visuals")
        body = client.get(f"/api/videos/{vid}/visual-analysis").json()

    assert body["status"] == "completed"
    assert mock_client.models.generate_content.call_count == 2


def test_invalid_gemini_response_marks_failed_without_fake_data(tmp_path: Path) -> None:
    """Malformed Gemini output sets status=failed and gemini_invalid_response."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample = _generate_sample_video(ffmpeg_exe, tmp_path / "cook.mp4", duration_sec=2.0)

    app, settings, _, _ = _build_vision_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    mock_client = MagicMock()
    bad_resp = MagicMock()
    bad_resp.text = "{not valid json"
    mock_client.models.generate_content.return_value = bad_resp
    app.dependency_overrides[get_vision_adapter] = lambda: GeminiVisionAdapter(
        settings=settings, client=mock_client, retry_delays=(0.0, 0.0)
    )

    with TestClient(app) as client:
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("cook.mp4", sample.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid}/process")
        client.post(f"/api/videos/{vid}/analyze-visuals")
        body = client.get(f"/api/videos/{vid}/visual-analysis").json()

    assert body["status"] == "failed"
    assert body["error_code"] == "gemini_invalid_response"
    assert body["results"] == []


def test_gemini_api_failure_timeout_and_retry_without_duplicate_rows(
    tmp_path: Path,
) -> None:
    """API rate limits/timeouts fail cleanly, and retry overwrites cleanly without duplicate rows."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample = _generate_sample_video(ffmpeg_exe, tmp_path / "cook.mp4", duration_sec=2.0)

    app, settings, _, db_path = _build_vision_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    mock_client = MagicMock()
    app.dependency_overrides[get_vision_adapter] = lambda: GeminiVisionAdapter(
        settings=settings, client=mock_client, retry_delays=(0.0, 0.0)
    )

    with TestClient(app) as client:
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("cook.mp4", sample.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid}/process")

        # 1. Timeout failure
        mock_client.models.generate_content.side_effect = TimeoutError("Read timed out")
        client.post(f"/api/videos/{vid}/analyze-visuals")
        timeout_body = client.get(f"/api/videos/{vid}/visual-analysis").json()
        assert timeout_body["status"] == "failed"
        assert timeout_body["error_code"] == "gemini_timeout"

        # 2. APIError (429 rate limit)
        mock_client.models.generate_content.side_effect = genai_errors.APIError(
            429, {"error": {"message": "Quota exceeded"}}
        )
        client.post(f"/api/videos/{vid}/analyze-visuals")
        rate_body = client.get(f"/api/videos/{vid}/visual-analysis").json()
        assert rate_body["status"] == "failed"
        assert rate_body["error_code"] == "gemini_rate_limit"

        # 3. Retry succeeds cleanly
        ok_resp = MagicMock()
        ok_resp.text = _sample_gemini_json(0.0)
        mock_client.models.generate_content.side_effect = None
        mock_client.models.generate_content.return_value = ok_resp

        retry_start = client.post(f"/api/videos/{vid}/analyze-visuals")
        assert retry_start.status_code == 202
        retry_body = client.get(f"/api/videos/{vid}/visual-analysis").json()

    assert retry_body["status"] == "completed"
    assert retry_body["error_code"] is None
    assert retry_body["analyzed_frame_count"] >= 1

    with sqlite3.connect(db_path) as conn:
        row_count = conn.execute(
            "SELECT COUNT(*) FROM video_visual_analyses WHERE video_id = ?", (vid,)
        ).fetchone()[0]
    assert row_count == 1


def test_gemini_transient_503_recovers_on_retry(tmp_path: Path) -> None:
    """Transient HTTP 503 errors are retried before succeeding."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample = _generate_sample_video(ffmpeg_exe, tmp_path / "cook.mp4", duration_sec=2.0)

    app, settings, _, _ = _build_vision_app(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    ok_resp = MagicMock()
    ok_resp.text = _sample_gemini_json(0.0)
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = [
        genai_errors.APIError(503, {"error": {"message": "High demand"}}),
        ok_resp,
    ]
    app.dependency_overrides[get_vision_adapter] = lambda: GeminiVisionAdapter(
        settings=settings, client=mock_client, retry_delays=(0.0, 0.0)
    )

    with TestClient(app) as client:
        vid = client.post(
            "/api/videos/upload",
            files={"file": ("cook.mp4", sample.read_bytes(), "video/mp4")},
        ).json()["video_id"]
        client.post(f"/api/videos/{vid}/process")
        client.post(f"/api/videos/{vid}/analyze-visuals")
        body = client.get(f"/api/videos/{vid}/visual-analysis").json()

    assert body["status"] == "completed"
    assert mock_client.models.generate_content.call_count == 2
