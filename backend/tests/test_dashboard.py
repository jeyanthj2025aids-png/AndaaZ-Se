"""Unit and API tests for Phase 3 User Dashboard & Activity History."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.adapters.repository.sqlite import SQLiteVideoRepository
from app.core.config import (
    AppEnvironment,
    RepositoryBackend,
    Settings,
    StorageBackend,
)
from app.main import create_app
from tests.auth_helpers import TEST_USER_ID, attach_authenticated_test_user
from app.schemas.media import (
    ExtractedFrame,
    MediaProcessingRecord,
    MediaProcessingStatus,
    VideoMetadata,
)
from app.schemas.recipe import (
    RecipeInformationSource,
    RecipeSynthesisRecord,
    RecipeSynthesisStatus,
    RecipeTranslationRecord,
    SynthesizedCookingStep,
    SynthesizedIngredient,
    SynthesizedRecipePayload,
)
from app.schemas.video import VideoRecord, VideoUploadStatus
from app.schemas.vision import (
    UncertaintyLabel,
    VisualAnalysisRecord,
    VisualAnalysisStatus,
)


def _build_dashboard_app(tmp_path: Path):
    db_path = tmp_path / "andaaz_se_dashboard.db"
    processing_dir = tmp_path / "processed"
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=processing_dir,
        sqlite_db_path=db_path,
        gemini_model="gemini-3.5-flash-lite",
    )
    app = create_app(settings=settings)
    repo = attach_authenticated_test_user(app, db_path)
    return app, settings, repo


def test_dashboard_returns_empty_summary_and_items_on_fresh_db(tmp_path: Path) -> None:
    app, _, _ = _build_dashboard_app(tmp_path)

    with TestClient(app) as client:
        res = client.get("/api/dashboard")

    assert res.status_code == 200
    body = res.json()
    assert body["summary"] == {
        "total_videos_uploaded": 0,
        "total_videos_analyzed": 0,
        "total_recipes_generated": 0,
        "incomplete_or_failed_count": 0,
        "total_translations_cached": 0,
    }
    assert body["items"] == []
    assert body["pagination"] == {
        "total": 0,
        "limit": 12,
        "offset": 0,
        "has_more": False,
    }


def test_dashboard_aggregates_real_statuses_thumbnails_search_and_pagination(
    tmp_path: Path,
) -> None:
    app, settings, repo = _build_dashboard_app(tmp_path)
    base_time = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)

    # 1. Completed recipe video WITH real thumbnail JPEG on disk and cached Tamil translation
    repo.create_video(
        VideoRecord(
            video_id="vid-completed",
            user_id=TEST_USER_ID,
            original_filename="masala_chai.mp4",
            storage_key="videos/2026/12/vid-completed.mp4",
            file_size_bytes=120000,
            mime_type="video/mp4",
            uploaded_at=base_time + timedelta(minutes=30),
            status=VideoUploadStatus.MEDIA_READY,
        )
    )
    frames_dir = settings.processing_storage_dir / "vid-completed" / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    thumb_file = frames_dir / "frame_0001.jpg"
    thumb_file.write_bytes(b"\xff\xd8\xff\xe0MOCKJPEG")

    repo.upsert_processing(
        MediaProcessingRecord(
            video_id="vid-completed",
            status=MediaProcessingStatus.COMPLETED,
            metadata=VideoMetadata(
                duration_seconds=42.5,
                width=1280,
                height=720,
                video_codec="h264",
                audio_codec="aac",
                frame_rate=30.0,
                has_audio=True,
            ),
            frames=[
                ExtractedFrame(
                    index=1,
                    timestamp_seconds=0.0,
                    storage_key="processed/vid-completed/frames/frame_0001.jpg",
                    width=1280,
                    height=720,
                )
            ],
        )
    )
    repo.upsert_visual_analysis(
        VisualAnalysisRecord(
            video_id="vid-completed",
            analysis_id="ana-1",
            provider="gemini",
            model_name="gemini-3.5-flash-lite",
            status=VisualAnalysisStatus.COMPLETED,
            total_frames=1,
            analyzed_frame_count=1,
            results=[],
        )
    )
    sample_recipe = SynthesizedRecipePayload(
        dish_title="Spiced Cardamom Chai",
        short_description="Simmered black tea with crushed cardamom pods and milk.",
        ingredients=[
            SynthesizedIngredient(
                name="cardamom pods",
                quantity="2",
                unit="pods",
                source=RecipeInformationSource.VISUALLY_OBSERVED,
                certainty=UncertaintyLabel.CERTAIN,
            )
        ],
        instructions=[
            SynthesizedCookingStep(
                step_number=1,
                title="Simmer tea",
                instruction="Simmer water and crushed cardamom.",
                timestamp_seconds=0.0,
            )
        ],
    )
    repo.upsert_recipe(
        RecipeSynthesisRecord(
            video_id="vid-completed",
            recipe_id="rec-completed",
            provider="gemini",
            model_name="gemini-3.5-flash-lite",
            status=RecipeSynthesisStatus.COMPLETED,
            visual_frames_used=1,
            recipe=sample_recipe,
        )
    )
    repo.upsert_recipe_translation(
        RecipeTranslationRecord(
            video_id="vid-completed",
            source_recipe_id="rec-completed",
            target_language="ta",
            language_label="Tamil",
            provider="gemini",
            model_name="gemini-3.5-flash-lite",
            recipe=sample_recipe,
            translated_at=base_time + timedelta(minutes=35),
        )
    )

    # 2. Failed visual analysis video WITHOUT thumbnail file on disk
    repo.create_video(
        VideoRecord(
            video_id="vid-failed",
            user_id=TEST_USER_ID,
            original_filename="corrupt_fry.mp4",
            storage_key="videos/2026/12/vid-failed.mp4",
            file_size_bytes=55000,
            mime_type="video/mp4",
            uploaded_at=base_time + timedelta(minutes=20),
            status=VideoUploadStatus.FAILED,
        )
    )
    repo.upsert_processing(
        MediaProcessingRecord(
            video_id="vid-failed",
            status=MediaProcessingStatus.FAILED,
            error_code="corrupted_video",
            error_message="Bad stream",
        )
    )

    # 3. Uploaded-only video
    repo.create_video(
        VideoRecord(
            video_id="vid-uploaded",
            user_id=TEST_USER_ID,
            original_filename="idli_batter.mov",
            storage_key="videos/2026/12/vid-uploaded.mov",
            file_size_bytes=44000,
            mime_type="video/quicktime",
            uploaded_at=base_time + timedelta(minutes=10),
            status=VideoUploadStatus.UPLOADED,
        )
    )

    with TestClient(app) as client:
        res = client.get("/api/dashboard?limit=2&offset=0")
        assert res.status_code == 200
        body = res.json()

        assert body["summary"] == {
            "total_videos_uploaded": 3,
            "total_videos_analyzed": 1,
            "total_recipes_generated": 1,
            "incomplete_or_failed_count": 2,
            "total_translations_cached": 1,
        }
        assert body["pagination"] == {
            "total": 3,
            "limit": 2,
            "offset": 0,
            "has_more": True,
        }
        assert len(body["items"]) == 2
        first = body["items"][0]
        assert first["video_id"] == "vid-completed"
        assert first["activity_status"] == "Recipe Generated"
        assert first["recipe_title"] == "Spiced Cardamom Chai"
        assert first["available_languages"] == ["en", "ta"]
        assert first["thumbnail_url"] == "/api/videos/vid-completed/thumbnail"

        second = body["items"][1]
        assert second["video_id"] == "vid-failed"
        assert second["activity_status"] == "Failed"
        assert second["thumbnail_url"] is None

        # Search by recipe dish_title
        search_res = client.get("/api/dashboard?search=Cardamom")
        assert search_res.status_code == 200
        assert search_res.json()["pagination"]["total"] == 1
        assert search_res.json()["items"][0]["video_id"] == "vid-completed"

        # Status filter
        failed_res = client.get("/api/dashboard?status=failed")
        assert failed_res.status_code == 200
        assert [i["video_id"] for i in failed_res.json()["items"]] == ["vid-failed"]

        # Thumbnail endpoint serves real bytes for existing frame and 404 otherwise
        thumb_ok = client.get("/api/videos/vid-completed/thumbnail")
        assert thumb_ok.status_code == 200
        assert thumb_ok.headers["content-type"].startswith("image/jpeg")
        assert thumb_ok.content == b"\xff\xd8\xff\xe0MOCKJPEG"

        thumb_missing = client.get("/api/videos/vid-uploaded/thumbnail")
        assert thumb_missing.status_code == 404
        assert thumb_missing.json()["error"]["code"] == "thumbnail_not_found"
