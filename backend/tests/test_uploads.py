"""Tests for video upload validation, local storage, SQLite metadata, and cleanup."""

from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pytest

from app.adapters.repository.sqlite import SQLiteVideoRepository
from app.adapters.storage.local import LocalStorageAdapter
from app.core.config import (
    AppEnvironment,
    RepositoryBackend,
    Settings,
    StorageBackend,
)
from app.core.exceptions import AppError
from app.main import create_app
from tests.auth_helpers import TEST_USER_ID, attach_authenticated_test_user


def _make_mp4_bytes(payload_size: int = 64) -> bytes:
    """Create minimal valid ISO BMFF MP4 header bytes + payload."""
    # 24-byte ftyp box with major brand 'isom'
    ftyp = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2"
    return ftyp + (b"\x00" * max(0, payload_size))


def _make_mov_bytes(payload_size: int = 64) -> bytes:
    """Create minimal valid QuickTime MOV header bytes + payload."""
    ftyp = b"\x00\x00\x00\x14ftypqt  \x20\x05\x03\x00qt  "
    return ftyp + (b"\x00" * max(0, payload_size))


def _make_webm_bytes(payload_size: int = 64) -> bytes:
    """Create minimal valid EBML WebM header bytes + payload."""
    ebml_header = b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81\x01\x42\x82\x84webm"
    return ebml_header + (b"\x00" * max(0, payload_size))


def _build_test_app(
    tmp_path: Path,
    *,
    max_upload_size_bytes: int = 1024 * 1024,
):
    storage_dir = tmp_path / "uploads"
    db_path = tmp_path / "andaaz_se_test.db"
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=storage_dir,
        sqlite_db_path=db_path,
        max_upload_size_bytes=max_upload_size_bytes,
    )
    app = create_app(settings=settings)
    attach_authenticated_test_user(app, db_path)
    return app, storage_dir, db_path


def test_upload_valid_mp4_stores_file_and_sqlite_record(tmp_path: Path) -> None:
    """Valid MP4 uploads are stored locally, recorded in SQLite, and hide host paths."""
    app, storage_dir, db_path = _build_test_app(tmp_path)
    mp4_data = _make_mp4_bytes(128)

    with TestClient(app) as client:
        response = client.post(
            "/api/videos/upload",
            files={"file": ("biryani_demo.mp4", mp4_data, "video/mp4")},
        )

        assert response.status_code == 201
        body = response.json()
        assert body["original_filename"] == "biryani_demo.mp4"
        assert body["file_size_bytes"] == len(mp4_data)
        assert body["mime_type"] == "video/mp4"
        assert body["status"] == "uploaded"
        assert body["storage_key"].endswith(".mp4")
        assert str(tmp_path) not in body["storage_key"]

        stored_file = storage_dir / body["storage_key"]
        assert stored_file.is_file()
        assert stored_file.read_bytes() == mp4_data

        repo = SQLiteVideoRepository(db_path)
        record = repo.get_video(body["video_id"])
        assert record is not None
        assert record.original_filename == "biryani_demo.mp4"
        assert record.file_size_bytes == len(mp4_data)

        fetch_resp = client.get(f"/api/videos/{body['video_id']}")
        assert fetch_resp.status_code == 200
        assert fetch_resp.json()["video_id"] == body["video_id"]


def test_upload_valid_mov_and_webm(tmp_path: Path) -> None:
    """MOV and WebM containers are validated and assigned accurate MIME types."""
    app, storage_dir, _ = _build_test_app(tmp_path)

    with TestClient(app) as client:
        mov_resp = client.post(
            "/api/videos/upload",
            files={"file": ("tempering.mov", _make_mov_bytes(), "application/octet-stream")},
        )
        assert mov_resp.status_code == 201
        assert mov_resp.json()["mime_type"] == "video/quicktime"
        assert (storage_dir / mov_resp.json()["storage_key"]).is_file()

        webm_resp = client.post(
            "/api/videos/upload",
            files={"file": ("kneading.webm", _make_webm_bytes(), "video/webm")},
        )
        assert webm_resp.status_code == 201
        assert webm_resp.json()["mime_type"] == "video/webm"
        assert (storage_dir / webm_resp.json()["storage_key"]).is_file()


def test_upload_sanitizes_path_traversal_filename(tmp_path: Path) -> None:
    """Directory traversal in client filename cannot escape storage_dir."""
    app, storage_dir, _ = _build_test_app(tmp_path)

    with TestClient(app) as client:
        response = client.post(
            "/api/videos/upload",
            files={"file": ("../../evil/sambar.mp4", _make_mp4_bytes(), "video/mp4")},
        )

    assert response.status_code == 201
    body = response.json()
    assert body["original_filename"] == "sambar.mp4"
    stored_path = (storage_dir / body["storage_key"]).resolve()
    assert stored_path.is_relative_to(storage_dir.resolve())


def test_upload_rejects_unsupported_extension(tmp_path: Path) -> None:
    """Unsupported extensions are rejected before storing files."""
    app, storage_dir, db_path = _build_test_app(tmp_path)

    with TestClient(app) as client:
        response = client.post(
            "/api/videos/upload",
            files={"file": ("notes.txt", b"just text", "text/plain")},
        )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unsupported_file_extension"
    assert list(storage_dir.rglob("*")) == []
    assert SQLiteVideoRepository(db_path).list_videos(user_id=TEST_USER_ID) == []


def test_upload_rejects_spoofed_file_content_and_mismatched_container(tmp_path: Path) -> None:
    """Files whose actual bytes do not match a valid video container are rejected."""
    app, storage_dir, db_path = _build_test_app(tmp_path)

    with TestClient(app) as client:
        # Text disguised as .mp4
        text_resp = client.post(
            "/api/videos/upload",
            files={"file": ("fake.mp4", b"not a real video file at all", "video/mp4")},
        )
        assert text_resp.status_code == 400
        assert text_resp.json()["error"]["code"] == "unsupported_file_content"

        # WebM bytes disguised with .mp4 extension
        mismatch_resp = client.post(
            "/api/videos/upload",
            files={"file": ("actually_webm.mp4", _make_webm_bytes(), "video/mp4")},
        )
        assert mismatch_resp.status_code == 400
        assert mismatch_resp.json()["error"]["code"] == "file_content_mismatch"

    assert list(storage_dir.rglob("*")) == []
    assert SQLiteVideoRepository(db_path).list_videos(user_id=TEST_USER_ID) == []


def test_upload_rejects_empty_file(tmp_path: Path) -> None:
    """Empty 0-byte uploads are rejected cleanly."""
    app, storage_dir, _ = _build_test_app(tmp_path)

    with TestClient(app) as client:
        response = client.post(
            "/api/videos/upload",
            files={"file": ("empty.mp4", b"", "video/mp4")},
        )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "empty_file"
    assert list(storage_dir.rglob("*")) == []


def test_upload_rejects_oversized_file_and_cleans_up(tmp_path: Path) -> None:
    """Files exceeding MAX_UPLOAD_SIZE_BYTES return 413 and leave no stored files."""
    app, storage_dir, db_path = _build_test_app(tmp_path, max_upload_size_bytes=512)
    oversized_mp4 = _make_mp4_bytes(1024)

    with TestClient(app) as client:
        response = client.post(
            "/api/videos/upload",
            files={"file": ("large.mp4", oversized_mp4, "video/mp4")},
        )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"
    assert list(storage_dir.rglob("*")) == []
    assert SQLiteVideoRepository(db_path).list_videos(user_id=TEST_USER_ID) == []


def test_get_missing_video_returns_404(tmp_path: Path) -> None:
    """Fetching metadata for an unknown video ID returns 404."""
    app, _, _ = _build_test_app(tmp_path)

    with TestClient(app) as client:
        response = client.get("/api/videos/non-existent-id")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "video_not_found"


def test_storage_rolls_back_when_repository_fails(tmp_path: Path) -> None:
    """If SQLite persistence fails, the stored video object is deleted."""
    from app.api.dependencies import get_video_repository

    app, storage_dir, _ = _build_test_app(tmp_path)
    failing_repo = MagicMock()
    failing_repo.create_video.side_effect = RuntimeError("SQLite write failure")
    app.dependency_overrides[get_video_repository] = lambda: failing_repo

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(
            "/api/videos/upload",
            files={"file": ("chai.mp4", _make_mp4_bytes(), "video/mp4")},
        )

    assert response.status_code == 500
    stored_files = [p for p in storage_dir.rglob("*") if p.is_file()]
    assert stored_files == []


def test_local_storage_rejects_traversal_keys(tmp_path: Path) -> None:
    """LocalStorageAdapter blocks keys containing path traversal segments."""
    adapter = LocalStorageAdapter(tmp_path / "uploads")
    dummy = tmp_path / "sample.mp4"
    dummy.write_bytes(_make_mp4_bytes())

    with pytest.raises(AppError):
        adapter.put_file("../outside.mp4", dummy, "video/mp4")
