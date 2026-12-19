"""Unit and API tests for Phase 6 Gemini structured recipe synthesis."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import httpx
import pytest

from app.adapters.recipe.gemini_recipe import GeminiRecipeAdapter
from app.adapters.repository.sqlite import SQLiteVideoRepository
from app.api.dependencies import get_recipe_synthesis_adapter
from app.core.config import (
    AppEnvironment,
    RepositoryBackend,
    Settings,
    StorageBackend,
)
from app.main import create_app
from tests.auth_helpers import TEST_USER_ID, attach_authenticated_test_user
from app.schemas.media import (
    MediaProcessingRecord,
    MediaProcessingStatus,
    VideoMetadata,
)
from app.schemas.transcription import (
    TranscriptionRecord,
    TranscriptionStatus,
    TranscriptSegment,
)
from app.schemas.video import VideoRecord, VideoUploadStatus
from app.schemas.vision import (
    FrameVisualAnalysis,
    UncertaintyLabel,
    VisualAnalysisRecord,
    VisualAnalysisStatus,
    VisualCookingAction,
    VisualIngredient,
)


def _build_recipe_app(
    tmp_path: Path,
    *,
    gemini_api_key: str | None = "test-gemini-key",
    gemini_model: str = "gemini-3.5-flash-lite",
):
    db_path = tmp_path / "andaaz_se_recipe.db"
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=db_path,
        gemini_api_key=gemini_api_key,
        gemini_model=gemini_model,
    )
    app = create_app(settings=settings)
    repo = attach_authenticated_test_user(app, db_path)
    return app, settings, repo, db_path


def _seed_video_with_visuals(
    repo: SQLiteVideoRepository,
    video_id: str = "vid-recipe-1",
    *,
    include_transcription: bool = False,
):
    now = datetime.now(timezone.utc)
    repo.create_video(
        VideoRecord(
            video_id=video_id,
            user_id=TEST_USER_ID,
            original_filename="jeera_rice.mp4",
            storage_key=f"videos/2026/12/{video_id}.mp4",
            file_size_bytes=51200,
            mime_type="video/mp4",
            uploaded_at=now,
            status=VideoUploadStatus.MEDIA_READY,
        )
    )
    repo.upsert_processing(
        MediaProcessingRecord(
            video_id=video_id,
            status=MediaProcessingStatus.COMPLETED,
            started_at=now,
            completed_at=now,
            metadata=VideoMetadata(
                duration_seconds=35.0,
                width=1280,
                height=720,
                video_codec="h264",
                audio_codec="aac",
                frame_rate=30.0,
                has_audio=True,
            ),
        )
    )
    repo.upsert_visual_analysis(
        VisualAnalysisRecord(
            video_id=video_id,
            analysis_id="ana-1",
            provider="gemini",
            model_name="gemini-3.5-flash-lite",
            status=VisualAnalysisStatus.COMPLETED,
            total_frames=1,
            analyzed_frame_count=1,
            started_at=now,
            completed_at=now,
            results=[
                FrameVisualAnalysis(
                    frame_index=1,
                    frame_storage_key=f"processed/{video_id}/frames/frame_0001.jpg",
                    timestamp_seconds=0.0,
                    visible_ingredients=[
                        VisualIngredient(
                            name="cumin seeds",
                            estimated_quantity="1",
                            unit="tsp",
                            uncertainty_label=UncertaintyLabel.APPROXIMATE,
                        )
                    ],
                    cooking_actions=[
                        VisualCookingAction(
                            action="tempering",
                            description="Toasting cumin seeds in warm ghee.",
                            timestamp_seconds=0.0,
                        )
                    ],
                    utensils=["saucepan"],
                    cooking_equipment=["gas stove"],
                    cooking_stage="tempering",
                    food_appearance_changes="Cumin seeds sputter lightly.",
                    observations="Cumin seeds crackle in heated ghee.",
                    uncertainty_notes=["Exact ghee quantity cannot be measured visually."],
                    confidence=0.9,
                )
            ],
        )
    )
    if include_transcription:
        repo.upsert_transcription(
            TranscriptionRecord(
                video_id=video_id,
                provider="aws_transcribe",
                status=TranscriptionStatus.COMPLETED,
                requested_language_mode="en-IN",
                detected_language="en-IN",
                transcript_text="Add one teaspoon cumin seeds and soaked basmati rice.",
                segments=[
                    TranscriptSegment(
                        index=1,
                        start_time_seconds=0.0,
                        end_time_seconds=5.0,
                        text="Add one teaspoon cumin seeds and soaked basmati rice.",
                        language_code="en-IN",
                        confidence=0.95,
                    )
                ],
                started_at=now,
                completed_at=now,
            )
        )


def _sample_recipe_json(*, missing_audio: bool = True) -> str:
    return json.dumps(
        {
            "dish_title": "Tempered Cumin Base (Jeera Rice Prep)",
            "short_description": "Fragrant toasted cumin tempering prepared as the aromatic base.",
            "prep_time": None,
            "cook_time": None,
            "servings": None,
            "ingredients": [
                {
                    "name": "cumin seeds",
                    "quantity": "1",
                    "unit": "tsp",
                    "preparation_note": "whole",
                    "source": "visually_observed",
                    "certainty": "approximate",
                    "evidence_timestamps": [0.0],
                    "notes": "Quantity visually estimated.",
                },
                {
                    "name": "ghee",
                    "quantity": None,
                    "unit": None,
                    "preparation_note": None,
                    "source": "inferred",
                    "certainty": "uncertain",
                    "evidence_timestamps": [0.0],
                    "notes": "Exact fat volume cannot be seen.",
                },
            ],
            "instructions": [
                {
                    "step_number": 1,
                    "title": "Temper cumin seeds",
                    "instruction": "Warm ghee in a saucepan and toast whole cumin seeds until they sputter.",
                    "timestamp_seconds": 0.0,
                    "duration_note": None,
                    "sources": ["visually_observed"],
                    "evidence_frame_indices": [1],
                    "certainty": "approximate",
                    "uncertainty_note": "Exact ghee amount and heat setting are unconfirmed.",
                }
            ],
            "tips_and_uncertainties": [
                "No spoken audio transcript was available to confirm exact measurements."
            ],
            "missing_audio_used": missing_audio,
            "confidence_summary": "High visual clarity on tempering stage; measurements remain approximate.",
        }
    )


def test_synthesize_recipe_missing_api_key_returns_503(tmp_path: Path) -> None:
    app, _, repo, _ = _build_recipe_app(tmp_path, gemini_api_key=None)
    _seed_video_with_visuals(repo, "vid-nokey")

    with TestClient(app) as client:
        resp = client.post("/api/videos/vid-nokey/synthesize-recipe")

    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "gemini_configuration_error"


def test_synthesize_recipe_requires_existing_video_and_completed_analysis(
    tmp_path: Path,
) -> None:
    app, _, repo, _ = _build_recipe_app(tmp_path)
    repo.create_video(
        VideoRecord(
            video_id="vid-unready",
            user_id=TEST_USER_ID,
            original_filename="test.mp4",
            storage_key="videos/test.mp4",
            file_size_bytes=100,
            mime_type="video/mp4",
            uploaded_at=datetime.now(timezone.utc),
            status=VideoUploadStatus.UPLOADED,
        )
    )

    with TestClient(app) as client:
        missing = client.post("/api/videos/does-not-exist/synthesize-recipe")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "video_not_found"

        unready = client.post("/api/videos/vid-unready/synthesize-recipe")
        assert unready.status_code == 409
        assert unready.json()["error"]["code"] == "analysis_not_ready"


def test_synthesize_recipe_succeeds_without_audio_and_persists_in_sqlite(
    tmp_path: Path,
) -> None:
    app, settings, repo, db_path = _build_recipe_app(tmp_path)
    _seed_video_with_visuals(repo, "vid-visual-only", include_transcription=False)

    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.text = _sample_recipe_json(missing_audio=True)
    mock_client.models.generate_content.return_value = mock_response

    adapter = GeminiRecipeAdapter(
        settings=settings,
        client=mock_client,
        retry_delays=(),
    )
    app.dependency_overrides[get_recipe_synthesis_adapter] = lambda: adapter

    with TestClient(app) as client:
        initial = client.get("/api/videos/vid-visual-only/recipe")
        assert initial.status_code == 200
        assert initial.json()["status"] == "not_started"

        started = client.post("/api/videos/vid-visual-only/synthesize-recipe")
        assert started.status_code == 202

        completed = client.get("/api/videos/vid-visual-only/recipe")

    assert completed.status_code == 200
    body = completed.json()
    assert body["status"] == "completed"
    assert body["audio_included"] is False
    assert body["visual_frames_used"] == 1
    assert body["recipe"]["dish_title"] == "Tempered Cumin Base (Jeera Rice Prep)"
    assert body["recipe"]["prep_time"] is None
    assert body["recipe"]["servings"] is None
    assert body["recipe"]["missing_audio_used"] is True
    assert len(body["recipe"]["ingredients"]) == 2
    assert body["recipe"]["ingredients"][0]["source"] == "visually_observed"
    assert body["recipe"]["ingredients"][1]["source"] == "inferred"
    assert body["recipe"]["instructions"][0]["timestamp_seconds"] == 0.0

    with sqlite3.connect(db_path) as conn:
        row_count = conn.execute(
            "SELECT COUNT(*) FROM video_recipes WHERE video_id = ?",
            ("vid-visual-only",),
        ).fetchone()[0]
    assert row_count == 1


def test_synthesize_recipe_includes_transcription_when_available(
    tmp_path: Path,
) -> None:
    app, settings, repo, _ = _build_recipe_app(tmp_path)
    _seed_video_with_visuals(repo, "vid-both", include_transcription=True)

    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.text = _sample_recipe_json(missing_audio=False)
    mock_client.models.generate_content.return_value = mock_response

    adapter = GeminiRecipeAdapter(
        settings=settings,
        client=mock_client,
        retry_delays=(),
    )
    app.dependency_overrides[get_recipe_synthesis_adapter] = lambda: adapter

    with TestClient(app) as client:
        client.post("/api/videos/vid-both/synthesize-recipe")
        res = client.get("/api/videos/vid-both/recipe")

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "completed"
    assert body["audio_included"] is True
    assert body["recipe"]["missing_audio_used"] is False
    prompt_arg = mock_client.models.generate_content.call_args.kwargs["contents"]
    assert "soaked basmati rice" in prompt_arg


def test_synthesize_recipe_handles_malformed_json_timeout_and_retry_cleanly(
    tmp_path: Path,
) -> None:
    app, settings, repo, db_path = _build_recipe_app(tmp_path)
    _seed_video_with_visuals(repo, "vid-retry")

    mock_client = MagicMock()
    bad_response = MagicMock()
    bad_response.text = "{not-valid-recipe-json"
    good_response = MagicMock()
    good_response.text = _sample_recipe_json(missing_audio=True)

    mock_client.models.generate_content.side_effect = [
        httpx.ReadTimeout("Timed out"),
        bad_response,
        good_response,
    ]

    adapter = GeminiRecipeAdapter(
        settings=settings,
        client=mock_client,
        retry_delays=(),
    )
    app.dependency_overrides[get_recipe_synthesis_adapter] = lambda: adapter

    with TestClient(app) as client:
        client.post("/api/videos/vid-retry/synthesize-recipe")
        timeout_res = client.get("/api/videos/vid-retry/recipe")
        assert timeout_res.json()["status"] == "failed"
        assert timeout_res.json()["error_code"] == "gemini_timeout"

        client.post("/api/videos/vid-retry/synthesize-recipe")
        invalid_res = client.get("/api/videos/vid-retry/recipe")
        assert invalid_res.json()["status"] == "failed"
        assert invalid_res.json()["error_code"] == "gemini_invalid_response"

        retry_res = client.post("/api/videos/vid-retry/synthesize-recipe")
        assert retry_res.status_code == 202
        ok_res = client.get("/api/videos/vid-retry/recipe")

    assert ok_res.json()["status"] == "completed"
    with sqlite3.connect(db_path) as conn:
        row_count = conn.execute(
            "SELECT COUNT(*) FROM video_recipes WHERE video_id = ?",
            ("vid-retry",),
        ).fetchone()[0]
    assert row_count == 1


def _sample_tamil_recipe_json() -> str:
    return json.dumps(
        {
            "dish_title": "சீரக சாதம்",
            "short_description": "நெய் மற்றும் சீரகத்துடன் சமைத்த மணமணக்கும் பாஸ்மதி சாதம்.",
            "prep_time": None,
            "cook_time": None,
            "servings": None,
            "ingredients": [
                {
                    "name": "நெய்",
                    "quantity": "999",
                    "unit": "cups",
                    "preparation_note": None,
                    "source": "spoken",
                    "certainty": "uncertain",
                    "evidence_timestamps": [99.0],
                    "notes": "தோராய அளவு.",
                },
                {
                    "name": "சீரகம்",
                    "quantity": "5",
                    "unit": "kg",
                    "preparation_note": "முழுவதுமாக",
                    "source": "inferred",
                    "certainty": "certain",
                    "evidence_timestamps": [],
                    "notes": None,
                },
            ],
            "instructions": [
                {
                    "step_number": 99,
                    "title": "நெய்யை உருக்கவும்",
                    "instruction": "வாணலியில் நெய்யை மிதமான தீயில் சூடாக்கி சீரகத்தைத் தாளிக்கவும்.",
                    "timestamp_seconds": 888.0,
                    "duration_note": "சுமார் 30 வினாடிகள்",
                    "sources": ["spoken"],
                    "evidence_frame_indices": [99],
                    "certainty": "uncertain",
                    "uncertainty_note": "அடுப்பு வெப்ப அளவு தெளிவாக இல்லை.",
                }
            ],
            "tips_and_uncertainties": ["மசாலா விகிதம் தெளிவாகக் காட்டப்படவில்லை."],
            "missing_audio_used": False,
            "confidence_summary": "படிகள் தெளிவாக உள்ளன; அளவுகள் தோராயமானவை.",
        },
        ensure_ascii=False,
    )


def test_translate_recipe_caches_in_sqlite_and_preserves_original_measurements_and_timestamps(
    tmp_path: Path,
) -> None:
    app, settings, repo, _ = _build_recipe_app(tmp_path)
    _seed_video_with_visuals(repo, "vid-tr-1")

    mock_client = MagicMock()
    synth_res = MagicMock()
    synth_res.text = _sample_recipe_json(missing_audio=True)
    tamil_res = MagicMock()
    tamil_res.text = _sample_tamil_recipe_json()
    mock_client.models.generate_content.side_effect = [synth_res, tamil_res]

    adapter = GeminiRecipeAdapter(
        settings=settings,
        client=mock_client,
        retry_delays=(),
    )
    app.dependency_overrides[get_recipe_synthesis_adapter] = lambda: adapter

    with TestClient(app) as client:
        client.post("/api/videos/vid-tr-1/synthesize-recipe")

        # Switching to English returns original without Gemini call
        en_res = client.post(
            "/api/videos/vid-tr-1/translate-recipe",
            json={"target_language": "en"},
        )
        assert en_res.status_code == 200
        assert en_res.json()["cached"] is True
        assert en_res.json()["recipe"]["dish_title"] == "Tempered Cumin Base (Jeera Rice Prep)"
        assert mock_client.models.generate_content.call_count == 1

        # First Tamil request invokes Gemini and pins original quantities/units/timestamps
        ta_res_1 = client.post(
            "/api/videos/vid-tr-1/translate-recipe",
            json={"target_language": "ta"},
        )
        assert ta_res_1.status_code == 200
        ta_body = ta_res_1.json()
        assert ta_body["cached"] is False
        assert ta_body["target_language"] == "ta"
        assert ta_body["language_label"] == "Tamil"
        assert ta_body["recipe"]["dish_title"] == "சீரக சாதம்"
        # Even though mocked Tamil JSON had drifted quantity/unit/timestamps, backend pins originals!
        assert ta_body["recipe"]["ingredients"][0]["quantity"] == "1"
        assert ta_body["recipe"]["ingredients"][0]["unit"] == "tsp"
        assert ta_body["recipe"]["ingredients"][0]["source"] == "visually_observed"
        assert ta_body["recipe"]["ingredients"][0]["certainty"] == "approximate"
        assert ta_body["recipe"]["ingredients"][0]["evidence_timestamps"] == [0.0]
        assert ta_body["recipe"]["instructions"][0]["step_number"] == 1
        assert ta_body["recipe"]["instructions"][0]["timestamp_seconds"] == 0.0
        assert ta_body["recipe"]["instructions"][0]["sources"] == ["visually_observed"]
        assert ta_body["recipe"]["instructions"][0]["certainty"] == "approximate"
        assert ta_body["recipe"]["missing_audio_used"] is True
        assert mock_client.models.generate_content.call_count == 2

        # Second Tamil request hits SQLite cache without calling Gemini again
        ta_res_2 = client.post(
            "/api/videos/vid-tr-1/translate-recipe",
            json={"target_language": "ta"},
        )
        assert ta_res_2.status_code == 200
        assert ta_res_2.json()["cached"] is True
        assert mock_client.models.generate_content.call_count == 2

        # Original English recipe stored in GET /recipe remains untouched
        orig_res = client.get("/api/videos/vid-tr-1/recipe")
        assert (
            orig_res.json()["recipe"]["dish_title"]
            == "Tempered Cumin Base (Jeera Rice Prep)"
        )


def test_translate_recipe_rejects_unsupported_language_and_unready_recipe(
    tmp_path: Path,
) -> None:
    app, settings, repo, _ = _build_recipe_app(tmp_path)
    _seed_video_with_visuals(repo, "vid-tr-err")

    mock_client = MagicMock()
    adapter = GeminiRecipeAdapter(
        settings=settings,
        client=mock_client,
        retry_delays=(),
    )
    app.dependency_overrides[get_recipe_synthesis_adapter] = lambda: adapter

    with TestClient(app) as client:
        unready_res = client.post(
            "/api/videos/vid-tr-err/translate-recipe",
            json={"target_language": "hi"},
        )
        assert unready_res.status_code == 409
        assert unready_res.json()["error"]["code"] == "recipe_not_ready"

        unsupported_res = client.post(
            "/api/videos/vid-tr-err/translate-recipe",
            json={"target_language": "fr"},
        )
        assert unsupported_res.status_code == 422
        assert unsupported_res.json()["error"]["code"] == "unsupported_language"

        missing_video_res = client.post(
            "/api/videos/missing-vid/translate-recipe",
            json={"target_language": "hi"},
        )
        assert missing_video_res.status_code == 404
        assert missing_video_res.json()["error"]["code"] == "video_not_found"
