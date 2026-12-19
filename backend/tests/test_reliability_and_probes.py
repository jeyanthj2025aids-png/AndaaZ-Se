"""Step 4 tests: persistent multi-worker rate limiting, stale-job recovery, duplicate locks, and health probes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO
import os
from pathlib import Path
import sqlite3
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pytest

from app.adapters.repository.postgres import PostgresVideoRepository
from app.adapters.repository.sqlite import SQLiteVideoRepository
from app.adapters.storage.s3 import S3StorageAdapter
from app.api.dependencies import (
    get_email_adapter,
    get_storage_adapter,
    get_video_repository,
    get_vision_adapter,
)
from app.core.config import (
    AppEnvironment,
    EmailProvider,
    RepositoryBackend,
    Settings,
    StorageBackend,
)
from app.core.exceptions import AppError
from app.main import create_app
from app.schemas.media import (
    AudioExtractionResult,
    ExtractedFrame,
    MediaProcessingRecord,
    MediaProcessingStatus,
)
from app.schemas.recipe import RecipeSynthesisRecord, RecipeSynthesisStatus
from app.schemas.transcription import TranscriptionRecord, TranscriptionStatus
from app.schemas.video import VideoRecord, VideoUploadStatus
from app.schemas.vision import VisualAnalysisRecord, VisualAnalysisStatus
from tests.auth_helpers import TEST_USER_ID, attach_authenticated_test_user
from tests.test_auth import CaptureEmailAdapter
from tests.test_postgres_repository import _make_postgres_repo
from tests.test_s3_storage import InMemoryR2Client


def _make_step4_settings(tmp_path: Path, **overrides) -> Settings:
    base = dict(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=tmp_path / "step4.db",
        auth_jwt_secret="step4-test-jwt-secret-at-least-32-chars!",
        auth_token_pepper="step4-test-pepper-at-least-32-chars!!",
        email_provider=EmailProvider.NONE,
        gemini_api_key="test-gemini-key",
    )
    base.update(overrides)
    return Settings(**base)


def test_shared_persistent_rate_limiting_across_app_instances_and_postgres_emulator(
    tmp_path: Path,
) -> None:
    """Rate limits persist in DB across separate app workers, emit Retry-After, and hide PII."""
    settings = _make_step4_settings(
        tmp_path,
        auth_login_max_attempts=3,
        auth_login_window_seconds=300,
        auth_register_max_attempts=3,
        auth_register_window_seconds=300,
        upload_rate_limit_max_requests=2,
        upload_rate_limit_window_seconds=300,
        ai_rate_limit_max_requests=2,
        ai_rate_limit_window_seconds=300,
    )

    email_adapter = CaptureEmailAdapter(configured=False)
    app_worker_1 = create_app(settings)
    app_worker_2 = create_app(settings)
    app_worker_1.dependency_overrides[get_email_adapter] = lambda: email_adapter
    app_worker_2.dependency_overrides[get_email_adapter] = lambda: email_adapter

    # Worker 1 creates 2 users, Worker 2 creates 3rd and hits shared limit on 4th
    with TestClient(app_worker_1) as c1, TestClient(app_worker_2) as c2:
        for idx, client in enumerate((c1, c1, c2), start=1):
            r = client.post(
                "/api/auth/register",
                json={
                    "full_name": f"Chef {idx}",
                    "email": f"chef{idx}@andaaz.test",
                    "password": "ChefPassword2026!",
                    "confirm_password": "ChefPassword2026!",
                },
            )
            assert r.status_code == 201

        r4 = c2.post(
            "/api/auth/register",
            json={
                "full_name": "Chef Blocked",
                "email": "chef4@andaaz.test",
                "password": "ChefPassword2026!",
                "confirm_password": "ChefPassword2026!",
            },
        )
        assert r4.status_code == 429
        assert r4.json()["error"]["code"] == "rate_limit_exceeded"
        assert int(r4.headers["retry-after"]) >= 1
        assert r4.json()["error"]["details"]["retry_after_seconds"] >= 1

        # Shared login failure limit across workers
        for client in (c1, c2, c1):
            bad = client.post(
                "/api/auth/login",
                json={"email": "chef1@andaaz.test", "password": "WrongPassword123!"},
            )
            assert bad.status_code == 401

        blocked_login = c2.post(
            "/api/auth/login",
            json={"email": "chef1@andaaz.test", "password": "WrongPassword123!"},
        )
        assert blocked_login.status_code == 429
        assert int(blocked_login.headers["retry-after"]) >= 1

    # Verify rate_limits table stores NO plaintext email addresses or passwords
    with sqlite3.connect(settings.sqlite_db_path) as conn:
        keys = [row[0] for row in conn.execute("SELECT rate_key FROM rate_limits").fetchall()]
    assert len(keys) >= 2
    assert all("chef1@andaaz.test" not in k and "WrongPassword" not in k for k in keys)

    # Also verify upload & AI rate limits per user across separate app instances
    iso_settings = _make_step4_settings(
        tmp_path,
        sqlite_db_path=tmp_path / "step4_routes.db",
        upload_rate_limit_max_requests=2,
        ai_rate_limit_max_requests=2,
    )
    w1 = create_app(iso_settings)
    w2 = create_app(iso_settings)
    attach_authenticated_test_user(w1, iso_settings.sqlite_db_path)
    attach_authenticated_test_user(w2, iso_settings.sqlite_db_path)

    valid_mp4 = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2"
    with TestClient(w1) as u1, TestClient(w2) as u2:
        assert (
            u1.post(
                "/api/videos/upload",
                files={"file": ("v1.mp4", BytesIO(valid_mp4), "video/mp4")},
            ).status_code
            == 201
        )
        assert (
            u2.post(
                "/api/videos/upload",
                files={"file": ("v2.mp4", BytesIO(valid_mp4), "video/mp4")},
            ).status_code
            == 201
        )
        up_blocked = u1.post(
            "/api/videos/upload",
            files={"file": ("v3.mp4", BytesIO(valid_mp4), "video/mp4")},
        )
        assert up_blocked.status_code == 429
        assert int(up_blocked.headers["retry-after"]) >= 1

        # AI endpoints share user AI budget across workers
        assert u1.post("/api/videos/missing/analyze-visuals").status_code == 404
        assert u2.post("/api/videos/missing/synthesize-recipe").status_code == 404
        ai_blocked = u1.post("/api/videos/missing/translate-recipe", json={"target_language": "ta"})
        assert ai_blocked.status_code == 429
        assert int(ai_blocked.headers["retry-after"]) >= 1

    # Emulated PostgreSQL repository enforces the exact same rate_limits SQL contract
    pg_repo, _ = _make_postgres_repo(tmp_path, name="pg_rate_limit.db")
    now = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
    assert pg_repo.consume_rate_limit("ai:user:u1", max_attempts=2, window_seconds=60, now=now) == (True, 0)
    assert pg_repo.consume_rate_limit("ai:user:u1", max_attempts=2, window_seconds=60, now=now) == (True, 0)
    allowed, retry = pg_repo.consume_rate_limit("ai:user:u1", max_attempts=2, window_seconds=60, now=now)
    assert allowed is False and retry >= 1


def test_startup_recovers_stale_jobs_preserves_valid_media_and_cleans_temp_files(
    tmp_path: Path,
) -> None:
    """Startup marks old active jobs failed, leaves fresh/completed jobs intact, and cleans temp files."""
    settings = _make_step4_settings(tmp_path, stale_job_timeout_seconds=600)
    repo = SQLiteVideoRepository(settings.sqlite_db_path)
    repo.initialize()

    settings.local_storage_dir.mkdir(parents=True, exist_ok=True)
    settings.processing_storage_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc)
    stale_time = now - timedelta(seconds=1200)
    fresh_time = now - timedelta(seconds=30)

    # Seed owner
    attach_authenticated_test_user(create_app(settings), settings.sqlite_db_path)

    # Stale interrupted video + processing/transcription/vision/recipe
    repo.create_video(
        VideoRecord(
            video_id="vid-stale",
            user_id=TEST_USER_ID,
            original_filename="stale.mp4",
            storage_key="videos/u/stale.mp4",
            file_size_bytes=1234,
            mime_type="video/mp4",
            uploaded_at=stale_time,
            status=VideoUploadStatus.PROCESSING,
        )
    )
    repo.upsert_processing(
        MediaProcessingRecord(
            video_id="vid-stale",
            status=MediaProcessingStatus.PROBING,
            started_at=stale_time,
        )
    )
    repo.upsert_transcription(
        TranscriptionRecord(
            video_id="vid-stale",
            provider="assemblyai",
            status=TranscriptionStatus.IN_PROGRESS,
            requested_language_mode="en-IN",
            started_at=stale_time,
        )
    )
    repo.upsert_visual_analysis(
        VisualAnalysisRecord(
            video_id="vid-stale",
            analysis_id="va-stale",
            provider="cloudflare",
            model_name="@cf/moondream/moondream3-preview",
            status=VisualAnalysisStatus.ANALYZING_FRAMES,
            started_at=stale_time,
        )
    )
    repo.upsert_recipe(
        RecipeSynthesisRecord(
            video_id="vid-stale",
            recipe_id="rec-stale",
            provider="gemini",
            model_name="gemini-3.5-flash-lite",
            status=RecipeSynthesisStatus.SYNTHESIZING,
            started_at=stale_time,
        )
    )

    # Fresh active job (< 600s) + completed video with real files must NOT be touched
    repo.create_video(
        VideoRecord(
            video_id="vid-fresh",
            user_id=TEST_USER_ID,
            original_filename="fresh.mp4",
            storage_key="videos/u/fresh.mp4",
            file_size_bytes=1234,
            mime_type="video/mp4",
            uploaded_at=fresh_time,
            status=VideoUploadStatus.PROCESSING,
        )
    )
    repo.upsert_processing(
        MediaProcessingRecord(
            video_id="vid-fresh",
            status=MediaProcessingStatus.EXTRACTING_AUDIO,
            started_at=fresh_time,
        )
    )

    repo.create_video(
        VideoRecord(
            video_id="vid-done",
            user_id=TEST_USER_ID,
            original_filename="done.mp4",
            storage_key="videos/u/done.mp4",
            file_size_bytes=1234,
            mime_type="video/mp4",
            uploaded_at=stale_time,
            status=VideoUploadStatus.MEDIA_READY,
        )
    )
    repo.upsert_processing(
        MediaProcessingRecord(
            video_id="vid-done",
            status=MediaProcessingStatus.COMPLETED,
            started_at=stale_time,
            completed_at=stale_time,
            audio=AudioExtractionResult(extracted=True, storage_key="processed/vid-done/audio.wav"),
            frames=[ExtractedFrame(index=1, timestamp_seconds=0.0, storage_key="processed/vid-done/frames/frame_0001.jpg")],
        )
    )

    valid_upload = settings.local_storage_dir / "videos" / "u" / "done.mp4"
    valid_upload.parent.mkdir(parents=True, exist_ok=True)
    valid_upload.write_bytes(b"real-mp4")

    valid_wav = settings.processing_storage_dir / "vid-done" / "audio.wav"
    valid_wav.parent.mkdir(parents=True, exist_ok=True)
    valid_wav.write_bytes(b"real-wav")

    stale_partial = settings.local_storage_dir / ".abandoned.mp4.partial"
    stale_partial.write_bytes(b"partial")
    stale_wav_part = settings.processing_storage_dir / "vid-stale" / ".audio.part.wav"
    stale_wav_part.parent.mkdir(parents=True, exist_ok=True)
    stale_wav_part.write_bytes(b"partial-wav")
    old_mtime = (now - timedelta(seconds=1200)).timestamp()
    os.utime(stale_partial, (old_mtime, old_mtime))
    os.utime(stale_wav_part, (old_mtime, old_mtime))

    # Restarting app recovers stale jobs safely
    restarted_app = create_app(settings)
    with TestClient(restarted_app):
        pass

    assert repo.get_processing("vid-stale").status == MediaProcessingStatus.FAILED
    assert repo.get_processing("vid-stale").error_code == "job_interrupted"
    assert repo.get_transcription("vid-stale").status == TranscriptionStatus.FAILED
    assert repo.get_visual_analysis("vid-stale").status == VisualAnalysisStatus.FAILED
    assert repo.get_recipe("vid-stale").status == RecipeSynthesisStatus.FAILED
    assert repo.get_video("vid-stale").status == VideoUploadStatus.FAILED

    # Fresh & completed records untouched; valid user files preserved; temp partials cleaned
    assert repo.get_processing("vid-fresh").status == MediaProcessingStatus.EXTRACTING_AUDIO
    assert repo.get_processing("vid-done").status == MediaProcessingStatus.COMPLETED
    assert valid_upload.is_file()
    assert valid_wav.is_file()
    assert not stale_partial.exists()
    assert not stale_wav_part.exists()


def test_duplicate_job_prevention_under_concurrent_requests(tmp_path: Path) -> None:
    """Concurrent /analyze-visuals triggers allow exactly one active job and reject duplicate with 409."""
    settings = _make_step4_settings(tmp_path)
    app = create_app(settings)
    repo = attach_authenticated_test_user(app, settings.sqlite_db_path)

    now = datetime.now(timezone.utc)
    repo.create_video(
        VideoRecord(
            video_id="vid-dup",
            user_id=TEST_USER_ID,
            original_filename="dup.mp4",
            storage_key="videos/u/dup.mp4",
            file_size_bytes=512,
            mime_type="video/mp4",
            uploaded_at=now,
            status=VideoUploadStatus.MEDIA_READY,
        )
    )
    frame_file = settings.processing_storage_dir / "vid-dup" / "frames" / "frame_0001.jpg"
    frame_file.parent.mkdir(parents=True, exist_ok=True)
    frame_file.write_bytes(b"\xff\xd8\xff\xe0MOCKJPEG")

    repo.upsert_processing(
        MediaProcessingRecord(
            video_id="vid-dup",
            status=MediaProcessingStatus.COMPLETED,
            started_at=now,
            completed_at=now,
            frames=[
                ExtractedFrame(
                    index=1,
                    timestamp_seconds=0.0,
                    storage_key="processed/vid-dup/frames/frame_0001.jpg",
                )
            ],
        )
    )

    fake_vision = MagicMock()
    fake_vision.provider_name = "cloudflare"
    fake_vision.model_name = "@cf/moondream/moondream3-preview"
    fake_vision.validate_configuration.return_value = None
    # Simulate an active job or serialized claim conflict cleanly
    app.dependency_overrides[get_vision_adapter] = lambda: fake_vision

    with TestClient(app) as client:
        # Hold existing QUEUED job to simulate active run while two concurrent triggers hit endpoint
        repo.upsert_visual_analysis(
            VisualAnalysisRecord(
                video_id="vid-dup",
                analysis_id="va-active",
                provider="cloudflare",
                model_name="@cf/moondream/moondream3-preview",
                status=VisualAnalysisStatus.QUEUED,
                started_at=now,
            )
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(client.post, "/api/videos/vid-dup/analyze-visuals")
            f2 = pool.submit(client.post, "/api/videos/vid-dup/analyze-visuals")
            r1, r2 = f1.result(), f2.result()

        assert r1.status_code == 409
        assert r2.status_code == 409
        assert r1.json()["error"]["code"] == "visual_analysis_in_progress"


def test_liveness_and_readiness_probes_and_graceful_shutdown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify /health/live stays 200 without dependencies and /health/ready checks DB & storage safely."""
    settings = _make_step4_settings(tmp_path)
    app = create_app(settings)

    with TestClient(app) as client:
        live = client.get("/api/health/live")
        assert live.status_code == 200
        assert live.json()["status"] == "alive"

        ready = client.get("/api/health/ready")
        assert ready.status_code == 200
        assert ready.json()["status"] == "ready"
        assert ready.json()["checks"] == {"database": "ok", "storage": "ok"}

    # Readiness works with mocked PostgreSQL + mocked R2 client head_bucket
    pg_repo, pg_pool = _make_postgres_repo(tmp_path, name="pg_ready.db")
    r2_client = InMemoryR2Client()
    r2_client.head_bucket = lambda Bucket: {"ResponseMetadata": {"HTTPStatusCode": 200}}
    r2_adapter = S3StorageAdapter(
        settings=_make_step4_settings(
            tmp_path,
            storage_backend=StorageBackend.R2,
            s3_endpoint_url="https://acc.r2.cloudflarestorage.com",
            s3_access_key_id="secret-id-do-not-expose",
            s3_secret_access_key="secret-key-do-not-expose",
            s3_bucket_name="andaaz-ready-bucket",
        ),
        client=r2_client,
    )

    app_cloud = create_app(_make_step4_settings(tmp_path))
    app_cloud.dependency_overrides[get_video_repository] = lambda: pg_repo
    app_cloud.dependency_overrides[get_storage_adapter] = lambda: r2_adapter

    with TestClient(app_cloud) as client:
        ready_cloud = client.get("/api/health/ready")
        assert ready_cloud.status_code == 200
        assert ready_cloud.json()["checks"] == {"database": "ok", "storage": "ok"}

        # Failing DB & failing R2 -> /ready returns 503 without exposing secrets, while /live stays 200
        failing_repo = MagicMock()
        failing_repo.ping.side_effect = RuntimeError("postgresql://user:SUPER_SECRET_PASS@host/db down")
        failing_storage = MagicMock()
        failing_storage.check_readiness.side_effect = AppError(
            "Storage down", code="storage_unavailable", status_code=503
        )
        app_cloud.dependency_overrides[get_video_repository] = lambda: failing_repo
        app_cloud.dependency_overrides[get_storage_adapter] = lambda: failing_storage

        not_ready = client.get("/api/health/ready")
        assert not_ready.status_code == 503
        assert not_ready.json()["status"] == "not_ready"
        assert not_ready.json()["checks"] == {"database": "unavailable", "storage": "unavailable"}
        assert "SUPER_SECRET_PASS" not in not_ready.text

        live_during_outage = client.get("/api/health/live")
        assert live_during_outage.status_code == 200
        assert live_during_outage.json()["status"] == "alive"

    # Verify graceful shutdown closes app-owned PostgreSQL pool cleanly
    from tests.test_postgres_repository import _EmulatedPostgresPool

    owned_pool = _EmulatedPostgresPool(tmp_path / "pg_shutdown.db")
    monkeypatch.setattr(
        "app.adapters.repository.postgres._load_psycopg",
        lambda: (MagicMock(), lambda x: x, lambda *a, **kw: owned_pool),
    )
    pg_settings = _make_step4_settings(
        tmp_path,
        repository_backend=RepositoryBackend.POSTGRESQL,
        database_url="postgresql://user:pass@localhost:5432/andaaz_shutdown",
    )
    with TestClient(create_app(pg_settings)) as pg_client:
        assert pg_client.get("/api/health/ready").status_code == 200
    assert owned_pool.closed is True
