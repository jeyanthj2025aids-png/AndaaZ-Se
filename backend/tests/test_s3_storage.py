"""Unit and integration tests for Cloudflare R2 / S3 storage adapter and refactored services."""

from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock

from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
import pytest

from app.adapters.storage.s3 import S3StorageAdapter
from app.adapters.transcription.base import ParsedTranscript, TranscriptionJobPollResult
from app.api.dependencies import (
    get_storage_adapter,
    get_transcription_adapter,
    get_vision_adapter,
)
from app.core.config import (
    AppEnvironment,
    RepositoryBackend,
    Settings,
    StorageBackend,
)
from app.core.exceptions import AppError
from app.main import create_app
from app.schemas.transcription import TranscriptionStatus
from app.schemas.vision import (
    FrameVisualAnalysis,
    UncertaintyLabel,
    VisualCookingAction,
    VisualIngredient,
)
from tests.auth_helpers import attach_authenticated_test_user
from tests.test_media_processing import _find_installed_ffmpeg, _generate_sample_video


def _not_found_error() -> ClientError:
    return ClientError(
        {
            "Error": {"Code": "NoSuchKey", "Message": "The specified key does not exist."},
            "ResponseMetadata": {"HTTPStatusCode": 404},
        },
        "HeadObject",
    )


class InMemoryR2Client:
    """Thread-safe minimal boto3 S3 client double backed by in-memory bytes."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}
        self.fail_on_delete_prefix = False

    def upload_file(self, filename: str, bucket: str, key: str, ExtraArgs=None) -> None:
        del bucket
        self.objects[key] = Path(filename).read_bytes()
        if isinstance(ExtraArgs, dict) and ExtraArgs.get("ContentType"):
            self.content_types[key] = ExtraArgs["ContentType"]

    def download_file(self, bucket: str, key: str, filename: str) -> None:
        del bucket
        if key not in self.objects:
            raise _not_found_error()
        Path(filename).write_bytes(self.objects[key])

    def head_object(self, Bucket: str, Key: str) -> dict:
        del Bucket
        if Key not in self.objects:
            raise _not_found_error()
        return {"ContentLength": len(self.objects[Key])}

    def delete_object(self, Bucket: str, Key: str) -> dict:
        del Bucket
        self.objects.pop(Key, None)
        self.content_types.pop(Key, None)
        return {}

    def list_objects_v2(self, Bucket: str, Prefix: str, ContinuationToken: str | None = None) -> dict:
        del Bucket, ContinuationToken
        matched = sorted(k for k in self.objects if k.startswith(Prefix))
        return {
            "Contents": [{"Key": k} for k in matched],
            "IsTruncated": False,
        }

    def delete_objects(self, Bucket: str, Delete: dict) -> dict:
        del Bucket
        if self.fail_on_delete_prefix:
            return {
                "Deleted": [],
                "Errors": [{"Key": "processed/fail", "Code": "InternalError", "Message": "R2 write error"}],
            }
        deleted = []
        for obj in Delete.get("Objects", []):
            key = obj["Key"]
            self.objects.pop(key, None)
            self.content_types.pop(key, None)
            deleted.append({"Key": key})
        return {"Deleted": deleted, "Errors": []}


def _make_r2_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.R2,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=tmp_path / "local_uploads_unused",
        processing_storage_dir=tmp_path / "local_processed_unused",
        sqlite_db_path=tmp_path / "r2_test.db",
        s3_endpoint_url="https://example-account.r2.cloudflarestorage.com",
        s3_access_key_id="test-r2-access-key",
        s3_secret_access_key="test-r2-secret-key",
        s3_bucket_name="andaaz-se-media-test",
    )


def test_s3_storage_adapter_crud_prefix_delete_and_temp_cleanup(tmp_path: Path) -> None:
    """Verify put_file, open_local_file cleanup, exists, delete, and paginated delete_prefix."""
    settings = _make_r2_settings(tmp_path)
    fake_client = InMemoryR2Client()
    adapter = S3StorageAdapter(settings=settings, client=fake_client)

    src = tmp_path / "sample.mp4"
    src.write_bytes(b"video-binary-payload")
    adapter.put_file("videos/u1/sample.mp4", src, "video/mp4")

    assert adapter.exists("videos/u1/sample.mp4") is True
    assert adapter.exists("videos/u1/missing.mp4") is False
    assert fake_client.content_types["videos/u1/sample.mp4"] == "video/mp4"

    # open_local_file downloads to a temp file and removes it safely afterward
    yielded_paths: list[Path] = []
    with adapter.open_local_file("videos/u1/sample.mp4") as downloaded:
        yielded_paths.append(downloaded)
        assert downloaded.is_file()
        assert downloaded.read_bytes() == b"video-binary-payload"
    assert not yielded_paths[0].exists()

    # Temp file is also removed when caller raises inside context manager
    errored_paths: list[Path] = []
    with pytest.raises(RuntimeError):
        with adapter.open_local_file("videos/u1/sample.mp4") as downloaded:
            errored_paths.append(downloaded)
            raise RuntimeError("boom")
    assert not errored_paths[0].exists()

    # Missing key maps cleanly to 404 stored_video_not_found
    with pytest.raises(AppError) as missing_exc:
        with adapter.open_local_file("videos/u1/missing.mp4"):
            pass
    assert missing_exc.value.status_code == 404
    assert missing_exc.value.code == "stored_video_not_found"

    # Paginated delete_prefix removes all keys under prefix
    fake_client.objects["processed/v1/audio.wav"] = b"wav"
    fake_client.objects["processed/v1/frames/frame_0001.jpg"] = b"jpg1"
    fake_client.objects["processed/v2/frames/frame_0001.jpg"] = b"jpg2"
    adapter.delete_prefix("processed/v1/")
    assert not adapter.exists("processed/v1/audio.wav")
    assert not adapter.exists("processed/v1/frames/frame_0001.jpg")
    assert adapter.exists("processed/v2/frames/frame_0001.jpg") is True

    adapter.delete("videos/u1/sample.mp4")
    assert adapter.exists("videos/u1/sample.mp4") is False


def test_s3_storage_adapter_validates_config_and_rejects_traversal(tmp_path: Path) -> None:
    """Missing R2 config raises 503 and '..' keys raise 400 invalid_storage_key."""
    bad_settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.R2,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=tmp_path / "u",
        processing_storage_dir=tmp_path / "p",
        sqlite_db_path=tmp_path / "bad.db",
        s3_bucket_name="",
    )
    adapter = S3StorageAdapter(settings=bad_settings)

    with pytest.raises(AppError) as cfg_exc:
        adapter.exists("videos/test.mp4")
    assert cfg_exc.value.status_code == 503
    assert cfg_exc.value.code == "storage_configuration_error"

    ok_adapter = S3StorageAdapter(settings=_make_r2_settings(tmp_path), client=InMemoryR2Client())
    with pytest.raises(AppError) as trav_exc:
        ok_adapter.exists("../secret.txt")
    assert trav_exc.value.status_code == 400
    assert trav_exc.value.code == "invalid_storage_key"


def test_full_r2_pipeline_processing_vision_stt_dashboard_and_safe_delete(
    tmp_path: Path,
) -> None:
    """Exercise upload, FFmpeg processing, vision, STT, thumbnails, and delete through mocked R2."""
    ffmpeg_exe, ffprobe_exe = _find_installed_ffmpeg()
    sample_mp4 = _generate_sample_video(
        ffmpeg_exe,
        tmp_path / "r2_cook.mp4",
        duration_sec=2.0,
        with_audio=True,
    )

    settings = _make_r2_settings(tmp_path).model_copy(
        update={
            "ffmpeg_path": ffmpeg_exe,
            "ffprobe_path": ffprobe_exe,
            "frame_sample_interval_seconds": 1.0,
        }
    )
    fake_client = InMemoryR2Client()
    r2_adapter = S3StorageAdapter(settings=settings, client=fake_client)

    fake_vision = MagicMock()
    fake_vision.provider_name = "cloudflare"
    fake_vision.model_name = "@cf/moondream/moondream3-preview"
    fake_vision.validate_configuration.return_value = None
    fake_vision.analyze_frame.return_value = FrameVisualAnalysis(
        frame_index=1,
        frame_storage_key="processed/placeholder/frames/frame_0001.jpg",
        timestamp_seconds=0.0,
        visible_ingredients=[
            VisualIngredient(
                name="mustard seeds",
                estimated_quantity="1",
                unit="tsp",
                uncertainty_label=UncertaintyLabel.APPROXIMATE,
            )
        ],
        cooking_actions=[
            VisualCookingAction(
                action="tempering",
                description="Spices sizzling in oil.",
                timestamp_seconds=0.0,
            )
        ],
        utensils=["kadai"],
        cooking_stage="tempering",
        observations="Oil shimmering cleanly.",
        confidence=0.92,
    )

    fake_stt = MagicMock()
    fake_stt.provider_name = "assemblyai"
    fake_stt.validate_language_mode.side_effect = lambda m: m
    fake_stt.validate_configuration.return_value = None
    seen_audio_sizes: list[int] = []

    def _stage_audio(video_id: str, wav_path: Path):
        assert wav_path.is_file()
        seen_audio_sizes.append(wav_path.stat().st_size)
        return ("assemblyai", f"https://cdn.assemblyai.test/{video_id}", f"https://cdn.assemblyai.test/{video_id}")

    fake_stt.stage_audio.side_effect = _stage_audio
    fake_stt.start_job.return_value = "aai-job-1"
    fake_stt.poll_job.return_value = TranscriptionJobPollResult(
        status=TranscriptionStatus.COMPLETED,
        parsed_transcript=ParsedTranscript(
            transcript_text="Add one teaspoon mustard seeds.",
            segments=[],
            detected_language="en-IN",
            detected_languages=["en-IN"],
            average_confidence=0.95,
        ),
    )

    app = create_app(settings)
    attach_authenticated_test_user(app, settings.sqlite_db_path)
    app.dependency_overrides[get_storage_adapter] = lambda: r2_adapter
    app.dependency_overrides[get_vision_adapter] = lambda: fake_vision
    app.dependency_overrides[get_transcription_adapter] = lambda: fake_stt

    with TestClient(app) as client:
        with sample_mp4.open("rb") as f:
            up = client.post(
                "/api/videos/upload",
                files={"file": ("tadka.mp4", BytesIO(f.read()), "video/mp4")},
            )
        assert up.status_code == 201
        video_id = up.json()["video_id"]
        raw_key = up.json()["storage_key"]
        assert r2_adapter.exists(raw_key)

        # Processing stores audio.wav & frames/*.jpg in R2 (not on persistent local processing_storage_dir)
        proc = client.post(f"/api/videos/{video_id}/process")
        assert proc.status_code == 202
        proc_status = client.get(f"/api/videos/{video_id}/processing").json()
        assert proc_status["status"] == "completed"
        assert proc_status["audio"]["extracted"] is True
        audio_key = proc_status["audio"]["storage_key"]
        frame_keys = [fr["storage_key"] for fr in proc_status["frames"]]
        assert len(frame_keys) >= 1
        assert r2_adapter.exists(audio_key)
        assert all(r2_adapter.exists(k) for k in frame_keys)
        assert not (settings.processing_storage_dir / video_id).exists()

        # Visual analysis reads frames from R2 cleanly
        vis = client.post(f"/api/videos/{video_id}/analyze-visuals")
        assert vis.status_code == 202
        vis_status = client.get(f"/api/videos/{video_id}/visual-analysis").json()
        assert vis_status["status"] == "completed"
        assert vis_status["analyzed_frame_count"] == len(frame_keys)

        # Transcription reads WAV from R2 cleanly
        stt = client.post(f"/api/videos/{video_id}/transcribe", json={"language_mode": "en-IN"})
        assert stt.status_code == 202
        stt_status = client.get(f"/api/videos/{video_id}/transcription").json()
        assert stt_status["status"] == "completed"
        assert stt_status["transcript_text"] == "Add one teaspoon mustard seeds."
        assert len(seen_audio_sizes) == 1 and seen_audio_sizes[0] > 44

        # Dashboard lists thumbnail_url and /thumbnail streams real JPEG bytes from R2
        dash = client.get("/api/dashboard").json()
        assert dash["items"][0]["thumbnail_url"] == f"/api/videos/{video_id}/thumbnail"
        thumb = client.get(f"/api/videos/{video_id}/thumbnail")
        assert thumb.status_code == 200
        assert thumb.headers["content-type"].startswith("image/jpeg")
        assert thumb.content.startswith(b"\xff\xd8")

        # If R2 delete_prefix fails, DB metadata is NOT silently lost
        fake_client.fail_on_delete_prefix = True
        failed_del = client.delete(f"/api/videos/{video_id}")
        assert failed_del.status_code == 502
        assert client.get(f"/api/videos/{video_id}").status_code == 200

        # Once R2 succeeds, both raw upload and processed artifacts + DB metadata are deleted
        fake_client.fail_on_delete_prefix = False
        ok_del = client.delete(f"/api/videos/{video_id}")
        assert ok_del.status_code == 200
        assert not r2_adapter.exists(raw_key)
        assert not r2_adapter.exists(audio_key)
        assert all(not r2_adapter.exists(k) for k in frame_keys)
        assert client.get(f"/api/videos/{video_id}").status_code == 404
