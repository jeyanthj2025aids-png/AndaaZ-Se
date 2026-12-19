"""Unit and API tests for Cloudflare Workers AI visual frame analysis integration."""

import json
from pathlib import Path
import shutil
import sqlite3
import subprocess

from fastapi.testclient import TestClient
import httpx
import pytest

from app.adapters.recipe.gemini_recipe import GeminiRecipeAdapter
from app.adapters.vision.cloudflare_vision import CloudflareVisionAdapter
from app.adapters.vision.gemini_vision import GeminiVisionAdapter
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


def _cf_settings(
    tmp_path: Path,
    *,
    api_token: str | None = "test-cf-token",
    account_id: str | None = "test-cf-account-id",
    model: str = "@cf/meta/llama-3.2-11b-vision-instruct",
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
        vision_provider=VisionProvider.CLOUDFLARE,
        cloudflare_api_token=api_token,
        cloudflare_account_id=account_id,
        cloudflare_vision_model=model,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=tmp_path / "andaaz_se_cf_vision.db",
        ffmpeg_path=ffmpeg_path,
        ffprobe_path=ffprobe_path,
        frame_sample_interval_seconds=frame_interval,
    )


def _sample_cf_frame_dict(timestamp: float = 0.0) -> dict:
    return {
        "visible_ingredients": [
            {
                "name": "curry leaves",
                "estimated_quantity": "1",
                "unit": "sprig",
                "uncertainty_label": "approximate",
            }
        ],
        "cooking_actions": [
            {
                "action": "tempering",
                "description": "Tempering curry leaves in hot oil",
                "timestamp_seconds": timestamp,
            }
        ],
        "utensils": ["tadka pan"],
        "cooking_equipment": ["gas burner"],
        "cooking_stage": "tempering",
        "food_appearance_changes": "Leaves crackling in oil",
        "observations": "Curry leaves are sizzling in a small tadka pan.",
        "uncertainty_notes": ["Oil volume is approximate."],
        "confidence": 0.85,
    }


def test_provider_selection_and_blank_credential_normalization(tmp_path: Path) -> None:
    """Default remains Gemini; CLOUDFLARE selects CloudflareVisionAdapter and normalizes blank creds."""
    default_settings = Settings(_env_file=None, app_env=AppEnvironment.TEST)
    assert default_settings.vision_provider == VisionProvider.GEMINI
    assert isinstance(get_vision_adapter(default_settings), GeminiVisionAdapter)

    blank_settings = _cf_settings(tmp_path, api_token="  ", account_id="  ")
    assert blank_settings.effective_cloudflare_api_token is None
    assert blank_settings.effective_cloudflare_account_id is None
    assert isinstance(get_vision_adapter(blank_settings), CloudflareVisionAdapter)
    assert isinstance(get_recipe_synthesis_adapter(blank_settings), GeminiRecipeAdapter)


def test_missing_cloudflare_credentials_raises_503_and_health_reflects_it(
    tmp_path: Path,
) -> None:
    """Missing token or account ID fails fast with 503 and reports visual unavailable in /api/health."""
    settings = _cf_settings(tmp_path, api_token=None, account_id="acct-123")
    adapter = CloudflareVisionAdapter(settings=settings)
    with pytest.raises(AppError) as exc_info:
        adapter.validate_configuration()
    assert exc_info.value.code == "cloudflare_configuration_error"
    assert exc_info.value.status_code == 503

    app = create_app(settings=settings)
    with TestClient(app) as client:
        resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["capabilities"]["visual"]["available"] is False


def test_analyze_frame_sends_official_endpoint_image_and_parses_fenced_and_dict_json(
    tmp_path: Path,
) -> None:
    """Calls /accounts/{id}/ai/run/@cf/meta/llama-3.2-11b-vision-instruct and parses fenced or dict output."""
    frame_file = tmp_path / "frame_001.jpg"
    frame_file.write_bytes(b"\xff\xd8\xff\xe0test-jpeg-bytes")
    frame = ExtractedFrame(
        index=1,
        timestamp_seconds=4.0,
        storage_key="processed/vid-1/frames/frame_001.jpg",
    )
    captured_urls: list[str] = []
    captured_bodies: list[dict] = []

    def handler_fenced(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == "Bearer test-cf-token"
        captured_urls.append(str(request.url))
        body = json.loads(request.content.decode("utf-8"))
        captured_bodies.append(body)
        fenced = f"```json\n{json.dumps(_sample_cf_frame_dict(4.0))}\n```"
        return httpx.Response(200, json={"success": True, "result": {"response": fenced}})

    adapter = CloudflareVisionAdapter(
        settings=_cf_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(handler_fenced)),
        retry_delays=(),
    )
    res = adapter.analyze_frame(
        frame,
        frame_file,
        previous_summary="At 0.0s (prep): Oil heating.",
    )

    assert captured_urls == [
        "https://api.cloudflare.com/client/v4/accounts/test-cf-account-id/ai/run/@cf/meta/llama-3.2-11b-vision-instruct"
    ]
    user_content = captured_bodies[0]["messages"][1]["content"]
    assert "Previous frame context" in user_content[0]["text"]
    assert user_content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert res.frame_index == 1
    assert res.timestamp_seconds == 4.0
    assert res.cooking_stage == "tempering"
    assert res.confidence == 0.85

    def handler_dict(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"success": True, "result": {"response": _sample_cf_frame_dict(4.0)}},
        )

    adapter_dict = CloudflareVisionAdapter(
        settings=_cf_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(handler_dict)),
        retry_delays=(),
    )
    res_dict = adapter_dict.analyze_frame(frame, frame_file)
    assert res_dict.visible_ingredients[0].name == "curry leaves"


def test_cloudflare_auth_and_license_errors(tmp_path: Path) -> None:
    """Maps 401/403 auth errors to cloudflare_auth_error and 403 Model Agreement to cloudflare_license_required."""
    frame_file = tmp_path / "f.jpg"
    frame_file.write_bytes(b"jpg")
    frame = ExtractedFrame(index=1, timestamp_seconds=0.0, storage_key="f.jpg")

    # 1. HTTP 401 invalid token
    def auth_401_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={"success": False, "errors": [{"code": 10000, "message": "Invalid token"}]},
        )

    adapter_401 = CloudflareVisionAdapter(
        settings=_cf_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(auth_401_handler)),
        retry_delays=(),
    )
    with pytest.raises(AppError) as exc_401:
        adapter_401.analyze_frame(frame, frame_file)
    assert exc_401.value.code == "cloudflare_auth_error"
    assert exc_401.value.status_code == 502

    # 2. HTTP 403 genuine authentication/permission error
    def auth_403_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]},
        )

    adapter_403 = CloudflareVisionAdapter(
        settings=_cf_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(auth_403_handler)),
        retry_delays=(),
    )
    with pytest.raises(AppError) as exc_403:
        adapter_403.analyze_frame(frame, frame_file)
    assert exc_403.value.code == "cloudflare_auth_error"
    assert exc_403.value.status_code == 502

    # 3. HTTP 403 Model Agreement error
    def license_403_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={
                "success": False,
                "errors": [
                    {
                        "message": "AiError: Model Agreement: Prior to using this model, you must submit the prompt 'agree'."
                    }
                ],
            },
        )

    adapter_lic = CloudflareVisionAdapter(
        settings=_cf_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(license_403_handler)),
        retry_delays=(),
    )
    with pytest.raises(AppError) as exc_lic:
        adapter_lic.analyze_frame(frame, frame_file)
    assert exc_lic.value.code == "cloudflare_license_required"
    assert exc_lic.value.status_code == 503


def test_cloudflare_quota_capacity_retry_timeout_and_malformed(tmp_path: Path) -> None:
    """Handles daily quota exhaustion (429), 503 capacity retry, ReadTimeout (504), and malformed JSON (502)."""
    frame_file = tmp_path / "f.jpg"
    frame_file.write_bytes(b"jpg")
    frame = ExtractedFrame(index=1, timestamp_seconds=0.0, storage_key="f.jpg")

    # 1. Quota exceeded (429) after retries
    quota_attempts = 0

    def quota_handler(request: httpx.Request) -> httpx.Response:
        nonlocal quota_attempts
        quota_attempts += 1
        return httpx.Response(
            429,
            json={"success": False, "errors": [{"message": "Daily free neuron quota exceeded"}]},
        )

    adapter_quota = CloudflareVisionAdapter(
        settings=_cf_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(quota_handler)),
        retry_delays=(0.0,),
    )
    with pytest.raises(AppError) as exc_quota:
        adapter_quota.analyze_frame(frame, frame_file)
    assert quota_attempts == 2
    assert exc_quota.value.code == "cloudflare_quota_exceeded"
    assert exc_quota.value.status_code == 429

    # 2. Temporary 503 capacity recovers on retry
    cap_attempts = 0

    def cap_handler(request: httpx.Request) -> httpx.Response:
        nonlocal cap_attempts
        cap_attempts += 1
        if cap_attempts == 1:
            return httpx.Response(503, json={"success": False, "errors": [{"message": "Capacity exceeded"}]})
        return httpx.Response(
            200,
            json={"success": True, "result": {"response": _sample_cf_frame_dict(0.0)}},
        )

    adapter_cap = CloudflareVisionAdapter(
        settings=_cf_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(cap_handler)),
        retry_delays=(0.0,),
    )
    res_cap = adapter_cap.analyze_frame(frame, frame_file)
    assert cap_attempts == 2
    assert res_cap.cooking_stage == "tempering"

    # 3. Timeout
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out", request=request)

    adapter_timeout = CloudflareVisionAdapter(
        settings=_cf_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(timeout_handler)),
        retry_delays=(0.0,),
    )
    with pytest.raises(AppError) as exc_to:
        adapter_timeout.analyze_frame(frame, frame_file)
    assert exc_to.value.code == "cloudflare_timeout"
    assert exc_to.value.status_code == 504

    # 4. Malformed response
    def bad_json_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"success": True, "result": {"response": "not-json"}})

    adapter_bad = CloudflareVisionAdapter(
        settings=_cf_settings(tmp_path),
        client=httpx.Client(transport=httpx.MockTransport(bad_json_handler)),
        retry_delays=(),
    )
    with pytest.raises(AppError) as exc_bad:
        adapter_bad.analyze_frame(frame, frame_file)
    assert exc_bad.value.code == "cloudflare_invalid_response"
    assert exc_bad.value.status_code == 502


def test_end_to_end_cloudflare_visual_analysis_with_ffmpeg_and_sqlite(
    tmp_path: Path,
) -> None:
    """Full upload -> FFmpeg frame extraction -> Cloudflare visual analysis -> SQLite persistence."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    settings = _cf_settings(
        tmp_path,
        ffmpeg_path=ffmpeg_exe,
        ffprobe_path=ffprobe_exe,
    )
    app = create_app(settings=settings)
    attach_authenticated_test_user(app, settings.sqlite_db_path)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"success": True, "result": {"response": _sample_cf_frame_dict(0.0)}},
        )

    adapter = CloudflareVisionAdapter(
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
        assert body["provider"] == "cloudflare"
        assert body["model_name"] == "@cf/meta/llama-3.2-11b-vision-instruct"
        assert body["status"] == VisualAnalysisStatus.COMPLETED.value
        assert body["total_frames"] == body["analyzed_frame_count"] >= 1

    with sqlite3.connect(settings.sqlite_db_path) as conn:
        row = conn.execute(
            "SELECT provider, model_name, status FROM video_visual_analyses WHERE video_id = ?",
            (video_id,),
        ).fetchone()
    assert row == ("cloudflare", "@cf/meta/llama-3.2-11b-vision-instruct", "completed")


def test_moondream_request_payload_and_answer_parsing(tmp_path: Path) -> None:
    """Moondream 3.1 uses task/image/question with stream=True and parses output[-1].answer from SSE."""
    frame_file = tmp_path / "frame_001.jpg"
    frame_file.write_bytes(b"\xff\xd8\xff\xe0moondream-jpeg")
    frame = ExtractedFrame(
        index=1,
        timestamp_seconds=3.0,
        storage_key="processed/vid-md/frames/frame_001.jpg",
    )
    captured_urls: list[str] = []
    captured_bodies: list[dict] = []

    answer_json = json.dumps(_sample_cf_frame_dict(3.0))
    sse_body = "\n".join(
        [
            'data: {"id":"req-1","status":"processing"}',
            'data: {"chunk":{"answer":"{\\"cooking_stage\\": \\"partial\\""}}',
            'data: {malformed-sse-json',
            f'data: {json.dumps({"output": [{"answer": f"```json\\n{answer_json}\\n```", "finish_reason": "stop"}]})}',
            'data: {"response":""}',
            "data: [DONE]",
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == "Bearer test-cf-token"
        captured_urls.append(str(request.url))
        captured_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=sse_body.encode("utf-8"),
        )

    settings = _cf_settings(tmp_path, model="@cf/moondream/moondream3.1-9B-A2B")
    adapter = CloudflareVisionAdapter(
        settings=settings,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        retry_delays=(),
    )
    res = adapter.analyze_frame(
        frame,
        frame_file,
        previous_summary="At 0.0s (prep): Heating pan.",
    )

    assert captured_urls == [
        "https://api.cloudflare.com/client/v4/accounts/test-cf-account-id/ai/run/@cf/moondream/moondream3.1-9B-A2B"
    ]
    req = captured_bodies[0]
    assert req["task"] == "query"
    assert req["image"].startswith("data:image/jpeg;base64,")
    assert "Previous frame context" in req["question"]
    assert "precise culinary visual inspector" in req["question"]
    assert req["reasoning"] is False
    assert req["stream"] is True
    assert req["temperature"] == 0.1
    assert req["max_tokens"] == 1024
    assert "messages" not in req

    assert res.frame_index == 1
    assert res.timestamp_seconds == 3.0
    assert res.cooking_stage == "tempering"
    assert res.visible_ingredients[0].name == "curry leaves"
    assert res.confidence == 0.85


def test_moondream_sse_chunk_fallback_when_output_unavailable(tmp_path: Path) -> None:
    """Falls back to the last non-empty chunk.answer when final output array is absent."""
    frame_file = tmp_path / "f.jpg"
    frame_file.write_bytes(b"jpg")
    frame = ExtractedFrame(index=1, timestamp_seconds=1.0, storage_key="f.jpg")
    settings = _cf_settings(tmp_path, model="@cf/moondream/moondream3.1-9B-A2B")

    answer_json = json.dumps(_sample_cf_frame_dict(1.0))
    sse_body = "\n".join(
        [
            'data: {"chunk":{"answer":"{"}}',
            f'data: {json.dumps({"chunk": {"answer": answer_json}})}',
            'data: {"chunk":{"answer":""}}',
            "data: [DONE]",
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=sse_body.encode("utf-8"),
        )

    adapter = CloudflareVisionAdapter(
        settings=settings,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        retry_delays=(),
    )
    res = adapter.analyze_frame(frame, frame_file)
    assert res.cooking_stage == "tempering"
    assert res.timestamp_seconds == 1.0


def test_moondream_invalid_answer_raises_502_without_fabricating(tmp_path: Path) -> None:
    """Empty stream, missing answer, or non-JSON result.answer fails cleanly with cloudflare_invalid_response."""
    frame_file = tmp_path / "f.jpg"
    frame_file.write_bytes(b"jpg")
    frame = ExtractedFrame(index=1, timestamp_seconds=0.0, storage_key="f.jpg")
    settings = _cf_settings(tmp_path, model="@cf/moondream/moondream3.1-9B-A2B")

    def empty_stream_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=b"   \n",
        )

    adapter_empty_stream = CloudflareVisionAdapter(
        settings=settings,
        client=httpx.Client(transport=httpx.MockTransport(empty_stream_handler)),
        retry_delays=(),
    )
    with pytest.raises(AppError) as exc_empty_stream:
        adapter_empty_stream.analyze_frame(frame, frame_file)
    assert exc_empty_stream.value.code == "cloudflare_invalid_response"
    assert exc_empty_stream.value.status_code == 502

    def missing_answer_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=b'data: {"status":"processing"}\ndata: [DONE]\n',
        )

    adapter_missing = CloudflareVisionAdapter(
        settings=settings,
        client=httpx.Client(transport=httpx.MockTransport(missing_answer_handler)),
        retry_delays=(),
    )
    with pytest.raises(AppError) as exc_missing:
        adapter_missing.analyze_frame(frame, frame_file)
    assert exc_missing.value.code == "cloudflare_invalid_response"
    assert exc_missing.value.status_code == 502

    def bad_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=b'data: {"output":[{"answer":"I see a pan on a stove."}]}\ndata: [DONE]\n',
        )

    adapter_bad = CloudflareVisionAdapter(
        settings=settings,
        client=httpx.Client(transport=httpx.MockTransport(bad_handler)),
        retry_delays=(),
    )
    with pytest.raises(AppError) as exc_bad:
        adapter_bad.analyze_frame(frame, frame_file)
    assert exc_bad.value.code == "cloudflare_invalid_response"
    assert exc_bad.value.status_code == 502
