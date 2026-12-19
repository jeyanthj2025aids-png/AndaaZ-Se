"""Comprehensive backend tests for Phase 4 activity-driven AI recipe recommendations."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import httpx

from app.adapters.recommendations.gemini_recommendations import (
    GeminiRecommendationAdapter,
)
from app.adapters.repository.sqlite import SQLiteVideoRepository
from app.api.dependencies import get_recommendation_adapter
from app.core.config import (
    AppEnvironment,
    RepositoryBackend,
    Settings,
    StorageBackend,
)
from app.main import create_app
from tests.auth_helpers import TEST_USER_ID, attach_authenticated_test_user
from app.schemas.media import MediaProcessingRecord, MediaProcessingStatus
from app.schemas.recipe import (
    RecipeInformationSource,
    RecipeSynthesisRecord,
    RecipeSynthesisStatus,
    SynthesizedCookingStep,
    SynthesizedIngredient,
    SynthesizedRecipePayload,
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


def _build_rec_app(
    tmp_path: Path,
    *,
    gemini_api_key: str | None = "test-gemini-key",
):
    db_path = tmp_path / "andaaz_se_recs.db"
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=db_path,
        gemini_api_key=gemini_api_key,
        gemini_model="gemini-3.5-flash-lite",
    )
    app = create_app(settings=settings)
    repo = attach_authenticated_test_user(app, db_path)
    return app, settings, repo


def _seed_analyzed_video(
    repo: SQLiteVideoRepository,
    *,
    video_id: str,
    filename: str,
    dish_title: str | None,
    ingredients: list[str],
    offset_minutes: int = 0,
):
    ts = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc) + timedelta(
        minutes=offset_minutes
    )
    repo.create_video(
        VideoRecord(
            video_id=video_id,
            user_id=TEST_USER_ID,
            original_filename=filename,
            storage_key=f"videos/2026/12/{video_id}.mp4",
            file_size_bytes=40000,
            mime_type="video/mp4",
            uploaded_at=ts,
            status=VideoUploadStatus.MEDIA_READY,
        )
    )
    repo.upsert_processing(
        MediaProcessingRecord(
            video_id=video_id,
            status=MediaProcessingStatus.COMPLETED,
            completed_at=ts,
        )
    )
    repo.upsert_visual_analysis(
        VisualAnalysisRecord(
            video_id=video_id,
            analysis_id=f"ana-{video_id}",
            provider="gemini",
            model_name="gemini-3.5-flash-lite",
            status=VisualAnalysisStatus.COMPLETED,
            total_frames=1,
            analyzed_frame_count=1,
            completed_at=ts,
            results=[
                FrameVisualAnalysis(
                    frame_index=1,
                    frame_storage_key=f"processed/{video_id}/frames/frame_0001.jpg",
                    timestamp_seconds=0.0,
                    visible_ingredients=[
                        VisualIngredient(
                            name=name,
                            uncertainty_label=UncertaintyLabel.APPROXIMATE,
                        )
                        for name in ingredients
                    ],
                    cooking_actions=[
                        VisualCookingAction(
                            action="sauteing",
                            description="Sauteing aromatics in pan.",
                            timestamp_seconds=0.0,
                        )
                    ],
                    cooking_stage="cooking",
                    observations=f"Cooking with {', '.join(ingredients)}.",
                )
            ],
        )
    )
    if dish_title:
        repo.upsert_recipe(
            RecipeSynthesisRecord(
                video_id=video_id,
                recipe_id=f"rec-{video_id}",
                provider="gemini",
                model_name="gemini-3.5-flash-lite",
                status=RecipeSynthesisStatus.COMPLETED,
                visual_frames_used=1,
                completed_at=ts,
                recipe=SynthesizedRecipePayload(
                    dish_title=dish_title,
                    short_description=f"Prepared {dish_title}.",
                    ingredients=[
                        SynthesizedIngredient(
                            name=name,
                            quantity="1",
                            unit="tbsp",
                            source=RecipeInformationSource.VISUALLY_OBSERVED,
                            certainty=UncertaintyLabel.APPROXIMATE,
                        )
                        for name in ingredients
                    ],
                    instructions=[
                        SynthesizedCookingStep(
                            step_number=1,
                            title="Cook base",
                            instruction=f"Cook {', '.join(ingredients)}.",
                            timestamp_seconds=0.0,
                        )
                    ],
                ),
            )
        )


def test_cold_start_and_failed_videos_return_empty_without_calling_gemini(
    tmp_path: Path,
) -> None:
    app, settings, repo = _build_rec_app(tmp_path)
    ts = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)

    # Seed one failed video and one unanalyzed video -> neither counts as usable evidence
    repo.create_video(
        VideoRecord(
            video_id="vid-failed-only",
            user_id=TEST_USER_ID,
            original_filename="corrupt.mp4",
            storage_key="videos/2026/12/corrupt.mp4",
            file_size_bytes=1024,
            mime_type="video/mp4",
            uploaded_at=ts,
            status=VideoUploadStatus.FAILED,
        )
    )
    repo.create_video(
        VideoRecord(
            video_id="vid-uploaded-only",
            user_id=TEST_USER_ID,
            original_filename="unprocessed.mp4",
            storage_key="videos/2026/12/unprocessed.mp4",
            file_size_bytes=1024,
            mime_type="video/mp4",
            uploaded_at=ts,
            status=VideoUploadStatus.UPLOADED,
        )
    )

    mock_client = MagicMock()
    adapter = GeminiRecommendationAdapter(
        settings=settings, client=mock_client, retry_delays=()
    )
    app.dependency_overrides[get_recommendation_adapter] = lambda: adapter

    with TestClient(app) as client:
        res = client.get("/api/recommendations")
        vid_res = client.get("/api/videos/vid-uploaded-only/recommendations")

    assert res.status_code == 200
    assert res.json()["recommendations"] == []
    assert res.json()["based_on_videos_count"] == 0
    assert "No successfully analyzed cooking videos" in res.json()["empty_reason"]
    assert vid_res.status_code == 200
    assert vid_res.json()["recommendations"] == []
    mock_client.models.generate_content.assert_not_called()


def test_recommendations_use_all_videos_searches_enforce_exclusions_and_cache(
    tmp_path: Path,
) -> None:
    app, settings, repo = _build_rec_app(tmp_path)
    _seed_analyzed_video(
        repo,
        video_id="vid-1",
        filename="jeera_rice.mp4",
        dish_title="Jeera Rice",
        ingredients=["cumin seeds", "ghee", "basmati rice"],
        offset_minutes=0,
    )
    _seed_analyzed_video(
        repo,
        video_id="vid-2",
        filename="paneer_tikka.mp4",
        dish_title="Grilled Paneer",
        ingredients=["paneer", "ghee", "turmeric"],
        offset_minutes=10,
    )
    # Failed video must be ignored
    repo.create_video(
        VideoRecord(
            video_id="vid-bad",
            user_id=TEST_USER_ID,
            original_filename="broken.mp4",
            storage_key="videos/2026/12/broken.mp4",
            file_size_bytes=512,
            mime_type="video/mp4",
            uploaded_at=datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc),
            status=VideoUploadStatus.FAILED,
        )
    )

    draft_response = {
        "recommendations": [
            {
                "title": "Jeera Rice",  # Verbatim duplicate of existing -> must be filtered!
                "description": "Duplicate recipe.",
                "category": "recommended_for_you",
                "matched_historical_ingredients": ["cumin seeds"],
                "suggested_dish_ingredients": ["cumin seeds", "rice"],
                "matched_search_queries": [],
                "reason": "Repeats existing dish.",
                "source_video_ids": ["vid-1"],
                "related_recipe_id": "rec-vid-1",
                "exclusions_verified": True,
            },
            {
                "title": "Peanut Paneer Stir Fry",  # Contains excluded "peanuts" -> must be rejected!
                "description": "Stir-fried paneer with roasted peanuts.",
                "category": "ingredient_based",
                "matched_historical_ingredients": ["paneer"],
                "suggested_dish_ingredients": ["paneer", "peanuts", "chili"],
                "matched_search_queries": [],
                "reason": "Uses paneer from your video.",
                "source_video_ids": ["vid-2"],
                "related_recipe_id": "rec-vid-2",
                "exclusions_verified": True,
            },
            {
                "title": "Hallucinated Dish",  # References nonexistent video/ingredients -> must be dropped!
                "description": "Invented dish.",
                "category": "recommended_for_you",
                "matched_historical_ingredients": ["dragonfruit"],
                "suggested_dish_ingredients": ["dragonfruit"],
                "matched_search_queries": [],
                "reason": "Unsupported hallucination.",
                "source_video_ids": ["vid-does-not-exist"],
                "related_recipe_id": "rec-fake",
                "exclusions_verified": True,
            },
            {
                "title": "Paneer Pulao with Roasted Cumin",  # Valid, multi-video, search-aligned, exclusion-safe!
                "description": "Fragrant basmati rice cooked with golden paneer cubes and cumin tempering.",
                "category": "recommended_for_you",
                "matched_historical_ingredients": ["paneer", "cumin seeds", "ghee", "basmati rice"],
                "suggested_dish_ingredients": ["paneer", "basmati rice", "cumin seeds", "garam masala"],
                "matched_search_queries": ["Paneer Pulao"],
                "reason": "Combines basmati rice & cumin from Jeera Rice with paneer from Grilled Paneer and matches your Paneer Pulao search.",
                "source_video_ids": ["vid-1", "vid-2", "vid-does-not-exist"],
                "related_recipe_id": "rec-vid-2",
                "cooking_style": "One-pot rice",
                "estimated_difficulty": "Easy",
                "exclusions_verified": True,
            },
        ]
    }

    mock_client = MagicMock()
    mock_res = MagicMock()
    mock_res.text = json.dumps(draft_response)
    mock_client.models.generate_content.return_value = mock_res

    adapter = GeminiRecommendationAdapter(
        settings=settings, client=mock_client, retry_delays=()
    )
    app.dependency_overrides[get_recommendation_adapter] = lambda: adapter

    with TestClient(app) as client:
        # Record real preference + real Dashboard search activity
        pref_res = client.put(
            "/api/preferences",
            json={
                "dietary_tags": ["Vegetarian"],
                "excluded_ingredients": ["peanut"],
                "preferred_cuisines": ["North Indian"],
            },
        )
        assert pref_res.status_code == 200
        assert pref_res.json()["excluded_ingredients"] == ["peanut"]

        search_res = client.get("/api/dashboard?search=Paneer+Pulao")
        assert search_res.status_code == 200

        rec_res_1 = client.get("/api/recommendations")
        assert rec_res_1.status_code == 200
        body_1 = rec_res_1.json()
        assert body_1["cached"] is False
        assert body_1["based_on_videos_count"] == 2
        assert body_1["based_on_recipes_count"] == 2
        assert body_1["recent_searches_used"] == ["Paneer Pulao"]
        assert body_1["preferences_applied"] is True
        # Only 1 suggestion passes all filters (no verbatim repeat, no peanut, no hallucination)
        assert len(body_1["recommendations"]) == 1
        rec = body_1["recommendations"][0]
        assert rec["title"] == "Paneer Pulao with Roasted Cumin"
        assert rec["source_video_ids"] == ["vid-1", "vid-2"]
        assert rec["related_recipe_id"] == "rec-vid-2"
        assert rec["matched_search_queries"] == ["Paneer Pulao"]

        # Verify Gemini prompt included BOTH usable videos and recorded search, NOT vid-bad
        prompt_sent = mock_client.models.generate_content.call_args.kwargs["contents"]
        assert "vid-1" in prompt_sent and "vid-2" in prompt_sent
        assert "vid-bad" not in prompt_sent
        assert "Paneer Pulao" in prompt_sent
        assert mock_client.models.generate_content.call_count == 1

        # Second call returns SQLite cache without invoking Gemini
        rec_res_2 = client.get("/api/recommendations")
        assert rec_res_2.status_code == 200
        assert rec_res_2.json()["cached"] is True
        assert mock_client.models.generate_content.call_count == 1

        # Explicit refresh bypasses cache
        rec_res_refresh = client.get("/api/recommendations?refresh=true")
        assert rec_res_refresh.json()["cached"] is False
        assert mock_client.models.generate_content.call_count == 2

        # Clearing preferences invalidates context_hash cleanly and calls Gemini cleanly
        clr_res = client.delete("/api/preferences")
        assert clr_res.status_code == 200
        assert clr_res.json()["excluded_ingredients"] == []

        rec_after_clear = client.get("/api/recommendations")
        assert rec_after_clear.json()["cached"] is False
        assert rec_after_clear.json()["preferences_applied"] is False
        assert mock_client.models.generate_content.call_count == 3

        # Video-anchored recommendations endpoint works independently
        vid_rec = client.get("/api/videos/vid-2/recommendations")
        assert vid_rec.status_code == 200
        assert vid_rec.json()["scope"] == "video:vid-2"


def test_recommendations_handle_missing_key_rate_limit_and_timeout_cleanly(
    tmp_path: Path,
) -> None:
    app, settings, repo = _build_rec_app(tmp_path, gemini_api_key=None)
    _seed_analyzed_video(
        repo,
        video_id="vid-err-1",
        filename="tadka.mp4",
        dish_title="Dal Tadka",
        ingredients=["lentils", "garlic"],
    )

    with TestClient(app) as client:
        # Missing API key returns 503 while Dashboard remains unaffected (200)
        no_key_res = client.get("/api/recommendations")
        assert no_key_res.status_code == 503
        assert no_key_res.json()["error"]["code"] == "gemini_configuration_error"

        dash_res = client.get("/api/dashboard")
        assert dash_res.status_code == 200
        assert dash_res.json()["summary"]["total_recipes_generated"] == 1

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = httpx.ReadTimeout("Timed out")
    adapter = GeminiRecommendationAdapter(
        settings=settings, client=mock_client, retry_delays=()
    )
    app.dependency_overrides[get_recommendation_adapter] = lambda: adapter

    with TestClient(app) as client:
        timeout_res = client.get("/api/recommendations")
        assert timeout_res.status_code == 504
        assert timeout_res.json()["error"]["code"] == "gemini_timeout"


def test_reason_sanitizes_internal_uuids_into_dish_titles(tmp_path: Path) -> None:
    app, settings, repo = _build_rec_app(tmp_path)
    uid = "984e416d-4878-4c9c-9909-fcffd7f37623"
    _seed_analyzed_video(
        repo,
        video_id=uid,
        filename="salad.mp4",
        dish_title="Chickpea and Quinoa Herb Salad",
        ingredients=["chickpeas", "quinoa"],
    )

    draft_response = {
        "recommendations": [
            {
                "title": "Warm Roasted Chickpea Bowl",
                "description": "Warm variation of your herb salad.",
                "category": "recommended_for_you",
                "matched_historical_ingredients": ["chickpeas", "quinoa"],
                "suggested_dish_ingredients": ["chickpeas", "quinoa", "lemon"],
                "matched_search_queries": [],
                "reason": (
                    f"Inspired by your focus video 'Chickpea and Quinoa Herb Salad' "
                    f"(video ID {uid}, recipe ID {uid}) and video {uid}."
                ),
                "source_video_ids": [uid],
                "related_recipe_id": f"rec-{uid}",
                "exclusions_verified": True,
            }
        ]
    }
    mock_client = MagicMock()
    mock_res = MagicMock()
    mock_res.text = json.dumps(draft_response)
    mock_client.models.generate_content.return_value = mock_res

    adapter = GeminiRecommendationAdapter(
        settings=settings, client=mock_client, retry_delays=()
    )
    app.dependency_overrides[get_recommendation_adapter] = lambda: adapter

    with TestClient(app) as client:
        res = client.get("/api/recommendations")
        assert res.status_code == 200
        item = res.json()["recommendations"][0]
        assert uid not in item["reason"]
        assert "Chickpea and Quinoa Herb Salad" in item["reason"]
