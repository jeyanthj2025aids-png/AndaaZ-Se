"""Unit and API tests for Groq visual frame analysis integration."""

import json
from pathlib import Path
import shutil
import sqlite3
import subprocess

from fastapi.testclient import TestClient
import httpx
import pytest

from app.adapters.recipe.gemini_recipe import GeminiRecipeAdapter
from app.adapters.vision.gemini_vision import GeminiVisionAdapter
from app.adapters.vision.groq_vision import GroqVisionAdapter
from app.api.dependencies import get_recipe_synthesis_adapter, get_vision_adapter
from app.core.config import (
    AIProvider,
    AppEnvironment,
    RepositoryBackend,
    Settings,
    StorageBackend,
    VisionProvider,
)
from app.core.exceptions import AppError
from app.main import create_app
from app.schemas.media import ExtractedFrame
from app.schemas.vision import VisualAnalysisStatus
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


def _groq_settings(
    tmp_path: Path,
    *,
    api_key: str | None = "test-groq-key",
    model: str = "qwen/qwen3.8-27b",
    ffmpeg_path: str = "ffmpeg",
    ffprobe_path: str = "ffprobe",
    frame_interval: float = 2.0,
) -> Settings:
    return Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        ai_provider=AIProvider.GEMINI,
        vision_provider=VisionProvider.GROQ,
        groq_api_key=api_key,
        groq_vision_model=model,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=tmp_path / "andaaz_se_groq_vision.db",
        ffmpeg_path=ffmpeg_path,
        ffprobe_path=ffprobe_path,
        frame_sample_interval_seconds=frame_interval,
    )


def _sample_groq_frame_json(timestamp: float = 0.0) -> str:
    return json.dumps(
        {
            "visible_ingredients": [
                {
                    "name": "chopped onions",
                    "estimated_quantity": "1",
                    "unit": "cup",
                    "uncertainty_label": "approximate",
                },
                {
                    "name": "mustard seeds",
                    "estimated_quantity": None,
                    "unit": None,
                    "uncertainty_label": "uncertain",
                },
            ],
            "cooking_actions": [
                {
                    "action": "sauteing",
                    "description": "Stirring chopped onions in a hot pan",
                    "timestamp_seconds": timestamp,
                }
            ],
            "utensils": ["kadai", "spatula"],
            "cooking_equipment": ["gas stove"],
            "cooking_stage": "tempering",
            "food_appearance_changes": "Onions turning translucent",
            "observations": "Onions and mustard seeds are visible in a heated kadai.",
            "uncertainty_notes": ["Exact spice quantity cannot be seen."],
            "confidence": 0.87,
        }
    )


def test_provider_selection_preserves_gemini_default_and_recipe_synthesis(
    tmp_path: Path,
) -> None:
    """Default vision provider stays Gemini; GROQ selects GroqVisionAdapter while AI_PROVIDER remains Gemini."""
    default_settings = Settings(_env_file=None, app_env=AppEnvironment.TEST)
    assert default_settings.vision_provider == VisionProvider.GEMINI
    assert isinstance(get_vision_adapter(default_settings), GeminiVisionAdapter)

    groq_settings = _groq_settings(tmp_path, api_key="   ")
    assert groq_settings.effective_groq_api_key is None
    assert isinstance(get_vision_adapter(groq_settings), GroqVisionAdapter)
    assert isinstance(get_recipe_synthesis_adapter(groq_settings), GeminiRecipeAdapter)


def test_missing_groq_api_key_raises_503_and_health_reflects_it(tmp_path: Path) -> None:
    """Missing GROQ_API_KEY fails fast with 503 and reports visual capability unavailable."""
    settings = _groq_settings(tmp_path, api_key=None)
    adapter = GroqVisionAdapter(settings=settings)
    with pytest.raises(AppError) as exc_info:
        adapter.validate_configuration()
    assert exc_info.value.code == "groq_configuration_error"
    assert exc_info.value.status_code == 503

    app = create_app(settings=settings)
    with TestClient(app) as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["capabilities"]["visual"]["available"] is False


def test_analyze_frame_structured_json_parsing_and_previous_summary(
    tmp_path: Path,
) -> None:
    """Sends base64 JPEG with strict json_schema and preserves timestamps, summary, and fields."""
    frame_file = tmp_path / "frame_001.jpg"
    frame_file.write_bytes(b"\xff\xd8\xff\xe0test-jpeg-bytes")
    frame = ExtractedFrame(
        index=1,
        timestamp_seconds=2.5,
        storage_key="processed/vid-1/frames/frame_001.jpg",
    )
    captured_requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == "Bearer test-groq-key"
        body = json.loads(request.content.decode("utf-8"))
        captured_requests.append(body)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": _sample_groq_frame_json(2.5)}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    adapter = GroqVisionAdapter(
        settings=_groq_settings(tmp_path),
        client=client,
        retry_delays=(),
    )

    result = adapter.analyze_frame(
        frame,
        frame_file,
        previous_summary="At 0.0s (prep): Pan is heating.",
    )

    assert len(captured_requests) == 1
    req_body = captured_requests[0]
    assert req_body["model"] == "qwen/qwen3.8-27b"
    assert req_body["response_format"]["type"] == "json_schema"
    assert req_body["response_format"]["json_schema"]["strict"] is True
    user_content = req_body["messages"][1]["content"]
    assert "Previous frame context" in user_content[0]["text"]
    assert user_content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")

    assert result.frame_index == 1
    assert result.timestamp_seconds == 2.5
    assert result.frame_storage_key == "processed/vid-1/frames/frame_001.jpg"
    assert result.cooking_stage == "tempering"
    assert result.utensils == ["kadai", "spatula"]
    assert result.cooking_equipment == ["gas stove"]
    assert result.confidence == 0.87
    assert result.visible_ingredients[0].name == "chopped onions"
    assert result.cooking_actions[0].action == "sauteing"


def test_groq_auth_error_maps_to_502(tmp_path: Path) -> None:
    """HTTP 401/403 from Groq maps to groq_auth_error (502)."""
    frame_file = tmp_path / "f.jpg"
    frame_file.write_bytes(b"jpg")
    frame = ExtractedFrame(index=1, timestamp_seconds=0.0, storage_key="f.jpg")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Invalid API Key"}})

    adapter = GroqVisionAdapter(
        settings=_groq_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        retry_delays=(),
    )
    with pytest.raises(AppError) as exc_info:
        adapter.analyze_frame(frame, frame_file)
    assert exc_info.value.code == "groq_auth_error"
    assert exc_info.value.status_code == 502


def test_groq_unsupported_model_maps_to_400(tmp_path: Path) -> None:
    """Unsupported or decommissioned model errors map to groq_unsupported_model (400)."""
    frame_file = tmp_path / "f.jpg"
    frame_file.write_bytes(b"jpg")
    frame = ExtractedFrame(index=1, timestamp_seconds=0.0, storage_key="f.jpg")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"error": {"message": "The model `bad-model` has been decommissioned."}},
        )

    adapter = GroqVisionAdapter(
        settings=_groq_settings(tmp_path, model="bad-model"),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        retry_delays=(),
    )
    with pytest.raises(AppError) as exc_info:
        adapter.analyze_frame(frame, frame_file)
    assert exc_info.value.code == "groq_unsupported_model"
    assert exc_info.value.status_code == 400


def test_groq_rate_limit_retries_then_succeeds_or_raises_429(tmp_path: Path) -> None:
    """HTTP 429 retries transient responses and raises groq_rate_limit when exhausted."""
    frame_file = tmp_path / "f.jpg"
    frame_file.write_bytes(b"jpg")
    frame = ExtractedFrame(index=1, timestamp_seconds=0.0, storage_key="f.jpg")

    attempts_success = 0

    def handler_eventual_success(request: httpx.Request) -> httpx.Response:
        nonlocal attempts_success
        attempts_success += 1
        if attempts_success == 1:
            return httpx.Response(429, json={"error": {"message": "Rate limit"}})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": _sample_groq_frame_json(0.0)}}]},
        )

    adapter_ok = GroqVisionAdapter(
        settings=_groq_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(handler_eventual_success)),
        retry_delays=(0.0,),
    )
    res = adapter_ok.analyze_frame(frame, frame_file)
    assert attempts_success == 2
    assert res.cooking_stage == "tempering"

    attempts_fail = 0

    def handler_always_429(request: httpx.Request) -> httpx.Response:
        nonlocal attempts_fail
        attempts_fail += 1
        return httpx.Response(429, json={"error": {"message": "Rate limit"}})

    adapter_fail = GroqVisionAdapter(
        settings=_groq_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(handler_always_429)),
        retry_delays=(0.0, 0.0),
    )
    with pytest.raises(AppError) as exc_info:
        adapter_fail.analyze_frame(frame, frame_file)
    assert attempts_fail == 3
    assert exc_info.value.code == "groq_rate_limit"
    assert exc_info.value.status_code == 429


def test_groq_timeout_retries_and_raises_504(tmp_path: Path) -> None:
    """httpx.TimeoutException retries and raises groq_timeout (504)."""
    frame_file = tmp_path / "f.jpg"
    frame_file.write_bytes(b"jpg")
    frame = ExtractedFrame(index=1, timestamp_seconds=0.0, storage_key="f.jpg")
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("Timed out", request=request)

    adapter = GroqVisionAdapter(
        settings=_groq_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        retry_delays=(0.0,),
    )
    with pytest.raises(AppError) as exc_info:
        adapter.analyze_frame(frame, frame_file)
    assert attempts == 2
    assert exc_info.value.code == "groq_timeout"
    assert exc_info.value.status_code == 504


def test_groq_malformed_json_raises_502(tmp_path: Path) -> None:
    """Malformed JSON from Groq raises groq_invalid_response (502)."""
    frame_file = tmp_path / "f.jpg"
    frame_file.write_bytes(b"jpg")
    frame = ExtractedFrame(index=1, timestamp_seconds=0.0, storage_key="f.jpg")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "{not-valid-json"}}]},
        )

    adapter = GroqVisionAdapter(
        settings=_groq_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        retry_delays=(),
    )
    with pytest.raises(AppError) as exc_info:
        adapter.analyze_frame(frame, frame_file)
    assert exc_info.value.code == "groq_invalid_response"
    assert exc_info.value.status_code == 502


def test_end_to_end_groq_visual_analysis_with_ffmpeg_and_sqlite(tmp_path: Path) -> None:
    """Full upload -> FFmpeg frame extraction -> Groq visual analysis -> SQLite persistence."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    settings = _groq_settings(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    app = create_app(settings=settings)
    attach_authenticated_test_user(app, settings.sqlite_db_path)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": _sample_groq_frame_json(0.0)}}]},
        )

    adapter = GroqVisionAdapter(
        settings=settings,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        retry_delays=(),
    )
    app.dependency_overrides[get_vision_adapter] = lambda: adapter

    sample_video = _generate_sample_video(ffmpeg_exe, tmp_path / "sample.mp4")
    with TestClient(app) as client:
        health_resp = client.get("/api/health")
        assert health_resp.status_code == 200
        assert health_resp.json()["capabilities"]["visual"]["available"] is True

        with sample_video.open("rb") as handle:
            upload_resp = client.post(
                "/api/videos/upload",
                files={"file": ("sample.mp4", handle, "video/mp4")},
            )
        assert upload_resp.status_code == 201, upload_resp.text
        video_id = upload_resp.json()["video_id"]

        process_resp = client.post(f"/api/videos/{video_id}/process")
        assert process_resp.status_code == 202, process_resp.text

        analyze_resp = client.post(f"/api/videos/{video_id}/analyze-visuals")
        assert analyze_resp.status_code == 202, analyze_resp.text

        status_resp = client.get(f"/api/videos/{video_id}/visual-analysis")
        assert status_resp.status_code == 200, status_resp.text
        body = status_resp.json()
        assert body["provider"] == "groq"
        assert body["model_name"] == "qwen/qwen3.8-27b"
        assert body["status"] == VisualAnalysisStatus.COMPLETED.value
        assert body["total_frames"] == body["analyzed_frame_count"] >= 1
        assert len(body["results"]) == body["total_frames"]

    with sqlite3.connect(settings.sqlite_db_path) as conn:
        row = conn.execute(
            "SELECT provider, model_name, status FROM video_visual_analyses WHERE video_id = ?",
            (video_id,),
        ).fetchone()
    assert row == ("groq", "qwen/qwen3.8-27b", "completed")
