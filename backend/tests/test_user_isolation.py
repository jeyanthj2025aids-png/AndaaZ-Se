"""End-to-end tests for multi-user data isolation, ownership, legacy migration, and Firebase readiness."""

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sqlite3
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.adapters.recommendations.gemini_recommendations import (
    GeminiRecommendationAdapter,
)
from app.adapters.repository.sqlite import SQLiteVideoRepository
from app.api.dependencies import get_email_adapter, get_recommendation_adapter
from app.core.config import (
    AppEnvironment,
    EmailProvider,
    RepositoryBackend,
    Settings,
    StorageBackend,
)
from app.core.identity import ExternalIdentityClaims, resolve_or_link_canonical_user
from app.main import create_app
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
from app.schemas.vision import (
    FrameVisualAnalysis,
    UncertaintyLabel,
    VisualAnalysisRecord,
    VisualAnalysisStatus,
    VisualCookingAction,
    VisualIngredient,
)
from scripts.migrate_legacy_owner import migrate_legacy_owner
from tests.test_auth import CaptureEmailAdapter, _extract_token_from_url


def _make_mp4_bytes(payload_size: int = 64) -> bytes:
    ftyp = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2"
    return ftyp + (b"\x00" * payload_size)


def _register_verify_login(
    client: TestClient,
    email_adapter: CaptureEmailAdapter,
    *,
    full_name: str,
    email: str,
    password: str,
) -> dict:
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
    )
    assert reg.status_code == 201
    token = _extract_token_from_url(
        email_adapter.verification_emails[-1]["verification_url"]
    )
    ver = client.post("/api/auth/verify-email", json={"token": token})
    assert ver.status_code == 200
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200
    return login.json()


def _seed_completed_pipeline(
    repo: SQLiteVideoRepository,
    processing_dir: Path,
    *,
    video_id: str,
    dish_title: str,
    ingredients: list[str],
) -> None:
    now = datetime.now(timezone.utc)
    frames_dir = processing_dir / video_id / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    frame_file = frames_dir / "frame_0001.jpg"
    frame_file.write_bytes(b"\xff\xd8\xff\xe0MOCKJPEG")

    repo.upsert_processing(
        MediaProcessingRecord(
            video_id=video_id,
            status=MediaProcessingStatus.COMPLETED,
            completed_at=now,
            metadata=VideoMetadata(
                duration_seconds=30.0,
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
                    storage_key=f"processed/{video_id}/frames/frame_0001.jpg",
                )
            ],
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
            completed_at=now,
            results=[
                FrameVisualAnalysis(
                    frame_index=1,
                    frame_storage_key=f"processed/{video_id}/frames/frame_0001.jpg",
                    timestamp_seconds=0.0,
                    visible_ingredients=[
                        VisualIngredient(
                            name=ing, uncertainty_label=UncertaintyLabel.APPROXIMATE
                        )
                        for ing in ingredients
                    ],
                    cooking_actions=[
                        VisualCookingAction(
                            action="simmering",
                            description=f"Cooking {dish_title}.",
                            timestamp_seconds=0.0,
                        )
                    ],
                    cooking_stage="cooking",
                    observations=f"Preparing {dish_title}.",
                )
            ],
        )
    )
    recipe_payload = SynthesizedRecipePayload(
        dish_title=dish_title,
        short_description=f"Authentic {dish_title}.",
        ingredients=[
            SynthesizedIngredient(
                name=ing,
                quantity="1",
                unit="cup",
                source=RecipeInformationSource.VISUALLY_OBSERVED,
                certainty=UncertaintyLabel.APPROXIMATE,
            )
            for ing in ingredients
        ],
        instructions=[
            SynthesizedCookingStep(
                step_number=1,
                title="Prepare dish",
                instruction=f"Cook {', '.join(ingredients)}.",
                timestamp_seconds=0.0,
            )
        ],
    )
    repo.upsert_recipe(
        RecipeSynthesisRecord(
            video_id=video_id,
            recipe_id=f"rec-{video_id}",
            provider="gemini",
            model_name="gemini-3.5-flash-lite",
            status=RecipeSynthesisStatus.COMPLETED,
            visual_frames_used=1,
            completed_at=now,
            recipe=recipe_payload,
        )
    )
    repo.upsert_recipe_translation(
        RecipeTranslationRecord(
            video_id=video_id,
            source_recipe_id=f"rec-{video_id}",
            target_language="hi",
            language_label="Hindi",
            provider="gemini",
            model_name="gemini-3.5-flash-lite",
            recipe=recipe_payload,
            translated_at=now,
        )
    )


def test_complete_multi_user_isolation_between_account_a_and_account_b(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "isolation.db"
    uploads_dir = tmp_path / "uploads"
    processed_dir = tmp_path / "processed"
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=uploads_dir,
        processing_storage_dir=processed_dir,
        sqlite_db_path=db_path,
        auth_jwt_secret="isolation-test-jwt-secret-min-32-chars!!",
        auth_token_pepper="isolation-test-pepper-min-32-chars!!",
        email_provider=EmailProvider.NONE,
        gemini_api_key="test-gemini-key",
        gemini_model="gemini-3.5-flash-lite",
    )

    email_adapter = CaptureEmailAdapter(configured=True)
    captured_prompts: list[str] = []

    def _mock_generate_content(*, model, contents, config):
        del model, config
        captured_prompts.append(contents)
        parsed = json.loads(contents.split("USER_ACTIVITY_JSON:\n", 1)[1])
        first_entry = parsed["analyzed_videos_history"][0]
        dish_name = first_entry["dish_title"]
        vid_id = first_entry["video_id"]
        rec_id = first_entry["recipe_id"]
        ings = first_entry["ingredients"]

        if "Paneer" in dish_name:
            title = "Smoky Paneer Pepper Skillet"
        else:
            title = "Coconut Tamarind Rasam"

        mock_resp = MagicMock()
        mock_resp.text = json.dumps(
            {
                "recommendations": [
                    {
                        "title": title,
                        "description": f"New dish inspired by {dish_name}.",
                        "category": "recommended_for_you",
                        "matched_historical_ingredients": ings,
                        "suggested_dish_ingredients": [*ings, "curry leaves"],
                        "matched_search_queries": [],
                        "reason": f"Inspired by {dish_name}.",
                        "source_video_ids": [vid_id],
                        "related_recipe_id": rec_id,
                        "exclusions_verified": True,
                    }
                ]
            }
        )
        return mock_resp

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = _mock_generate_content
    rec_adapter = GeminiRecommendationAdapter(
        settings=settings, client=mock_client, retry_delays=()
    )

    app = create_app(settings)
    app.dependency_overrides[get_email_adapter] = lambda: email_adapter
    app.dependency_overrides[get_recommendation_adapter] = lambda: rec_adapter
    repo = SQLiteVideoRepository(db_path)
    repo.initialize()

    with TestClient(app) as anon_client:
        assert anon_client.get("/api/dashboard").status_code == 401
        assert anon_client.get("/api/preferences").status_code == 401
        assert anon_client.get("/api/recommendations").status_code == 401
        assert (
            anon_client.post(
                "/api/videos/upload",
                files={"file": ("unauth.mp4", _make_mp4_bytes(), "video/mp4")},
            ).status_code
            == 401
        )

    with TestClient(app) as client_a, TestClient(app) as client_b:
        session_a = _register_verify_login(
            client_a,
            email_adapter,
            full_name="Account A Chef",
            email="chef_a@example.com",
            password="ChefAPassword2026!",
        )
        session_b = _register_verify_login(
            client_b,
            email_adapter,
            full_name="Account B Chef",
            email="chef_b@example.com",
            password="ChefBPassword2026!",
        )
        user_a_id = session_a["user"]["user_id"]
        user_b_id = session_b["user"]["user_id"]
        assert user_a_id != user_b_id

        # Account A uploads a video -> storage key scoped to user_a_id
        up_a = client_a.post(
            "/api/videos/upload",
            headers={"X-CSRF-Token": session_a["csrf_token"]},
            files={"file": ("paneer_tikka.mp4", _make_mp4_bytes(), "video/mp4")},
        )
        assert up_a.status_code == 201
        vid_a = up_a.json()["video_id"]
        assert user_a_id in up_a.json()["storage_key"]

        _seed_completed_pipeline(
            repo,
            processed_dir,
            video_id=vid_a,
            dish_title="Paneer Tikka Masala",
            ingredients=["paneer", "garam masala"],
        )

        # Account A sets preferences, searches, and generates recommendations (cached on 2nd call)
        assert (
            client_a.put(
                "/api/preferences",
                headers={"X-CSRF-Token": session_a["csrf_token"]},
                json={
                    "dietary_tags": ["Vegetarian"],
                    "excluded_ingredients": ["peanut"],
                    "preferred_cuisines": ["Punjabi"],
                },
            ).status_code
            == 200
        )
        dash_a = client_a.get("/api/dashboard?search=Tikka")
        assert dash_a.status_code == 200
        assert dash_a.json()["summary"]["total_videos_uploaded"] == 1
        assert dash_a.json()["summary"]["total_recipes_generated"] == 1

        rec_a1 = client_a.get("/api/recommendations")
        assert rec_a1.status_code == 200
        assert rec_a1.json()["cached"] is False
        assert rec_a1.json()["recommendations"][0]["title"] == "Smoky Paneer Pepper Skillet"
        assert client_a.get("/api/recommendations").json()["cached"] is True

        # Account A thumbnail succeeds
        assert client_a.get(f"/api/videos/{vid_a}/thumbnail").status_code == 200

        # Account B sees zero of A's data, preferences, searches, or recommendations
        dash_b_empty = client_b.get("/api/dashboard")
        assert dash_b_empty.status_code == 200
        assert dash_b_empty.json()["summary"] == {
            "total_videos_uploaded": 0,
            "total_videos_analyzed": 0,
            "total_recipes_generated": 0,
            "incomplete_or_failed_count": 0,
            "total_translations_cached": 0,
        }
        assert dash_b_empty.json()["items"] == []

        prefs_b = client_b.get("/api/preferences")
        assert prefs_b.status_code == 200
        assert prefs_b.json()["dietary_tags"] == []
        assert prefs_b.json()["excluded_ingredients"] == []

        rec_b_empty = client_b.get("/api/recommendations")
        assert rec_b_empty.status_code == 200
        assert rec_b_empty.json()["recommendations"] == []
        assert rec_b_empty.json()["based_on_videos_count"] == 0

        # Spoofed query/header user_id cannot expose A's dashboard or video
        assert (
            client_b.get(f"/api/dashboard?user_id={user_a_id}").json()["items"] == []
        )

        # Direct API requests from B targeting A's video_id MUST fail cleanly (404)
        for method, path, body in (
            ("GET", f"/api/videos/{vid_a}", None),
            ("DELETE", f"/api/videos/{vid_a}", None),
            ("POST", f"/api/videos/{vid_a}/process", None),
            ("GET", f"/api/videos/{vid_a}/processing", None),
            ("POST", f"/api/videos/{vid_a}/transcribe", {}),
            ("GET", f"/api/videos/{vid_a}/transcription", None),
            ("POST", f"/api/videos/{vid_a}/analyze-visuals", None),
            ("GET", f"/api/videos/{vid_a}/visual-analysis", None),
            ("POST", f"/api/videos/{vid_a}/synthesize-recipe", None),
            ("GET", f"/api/videos/{vid_a}/recipe", None),
            ("POST", f"/api/videos/{vid_a}/translate-recipe", {"target_language": "hi"}),
            ("GET", f"/api/videos/{vid_a}/thumbnail", None),
            ("GET", f"/api/videos/{vid_a}/recommendations", None),
        ):
            resp = client_b.request(
                method,
                path,
                json=body,
                headers={"X-CSRF-Token": session_b["csrf_token"]},
            )
            assert resp.status_code == 404, f"Expected 404 for {method} {path}, got {resp.status_code}"

        # Account B uploads its own dish -> completely independent context & cache
        up_b = client_b.post(
            "/api/videos/upload",
            headers={"X-CSRF-Token": session_b["csrf_token"]},
            files={"file": ("idli_sambar.mp4", _make_mp4_bytes(), "video/mp4")},
        )
        assert up_b.status_code == 201
        vid_b = up_b.json()["video_id"]
        _seed_completed_pipeline(
            repo,
            processed_dir,
            video_id=vid_b,
            dish_title="South Indian Sambar",
            ingredients=["toor dal", "tamarind"],
        )
        client_b.put(
            "/api/preferences",
            headers={"X-CSRF-Token": session_b["csrf_token"]},
            json={
                "dietary_tags": ["Gluten-Free"],
                "excluded_ingredients": ["dairy"],
                "preferred_cuisines": ["South Indian"],
            },
        )
        client_b.get("/api/dashboard?search=Rasam")

        rec_b = client_b.get("/api/recommendations")
        assert rec_b.status_code == 200
        assert rec_b.json()["cached"] is False
        assert rec_b.json()["recommendations"][0]["title"] == "Coconut Tamarind Rasam"
        # Ensure B's Gemini context never contained A's dish, ingredients, searches, or preferences
        last_prompt = captured_prompts[-1]
        assert "Paneer Tikka Masala" not in last_prompt
        assert "Tikka" not in last_prompt
        assert "Punjabi" not in last_prompt
        assert vid_a not in last_prompt

        # Logout B, log back into A -> A still sees ONLY A's cached dish and preferences
        assert (
            client_b.post(
                "/api/auth/logout", headers={"X-CSRF-Token": session_b["csrf_token"]}
            ).status_code
            == 200
        )
        assert client_b.get("/api/auth/me").status_code == 401
        assert (
            client_a.post(
                "/api/auth/logout", headers={"X-CSRF-Token": session_a["csrf_token"]}
            ).status_code
            == 200
        )
        relogin_a = client_a.post(
            "/api/auth/login",
            json={"email": "chef_a@example.com", "password": "ChefAPassword2026!"},
        )
        assert relogin_a.status_code == 200
        rec_a_after = client_a.get("/api/recommendations")
        assert rec_a_after.status_code == 200
        assert rec_a_after.json()["cached"] is True
        assert rec_a_after.json()["recommendations"][0]["title"] == "Smoky Paneer Pepper Skillet"
        assert client_a.get("/api/preferences").json()["preferred_cuisines"] == ["Punjabi"]

        # Account A deletes its own video -> succeeds and removes A's files/records without affecting B
        del_a = client_a.delete(
            f"/api/videos/{vid_a}",
            headers={"X-CSRF-Token": relogin_a.json()["csrf_token"]},
        )
        assert del_a.status_code == 200
        assert client_a.get(f"/api/videos/{vid_a}").status_code == 404
        assert client_a.get("/api/dashboard").json()["summary"]["total_videos_uploaded"] == 0
        # B's record remains intact in repo
        assert repo.get_video(vid_b, user_id=user_b_id) is not None

        # Future Firebase UID identity linking resolves to the exact canonical Account B user_id
        linked = resolve_or_link_canonical_user(
            repo,
            ExternalIdentityClaims(
                provider="firebase",
                provider_subject="firebase-uid-chef-b",
                email="chef_b@example.com",
                email_verified=True,
                full_name="Account B Chef",
            ),
        )
        assert linked.user_id == user_b_id
        assert repo.get_video(vid_b, user_id=linked.user_id) is not None


def test_legacy_database_migration_preserves_existing_records_and_isolates_new_users(
    tmp_path: Path,
) -> None:
    backups_dir = Path(r"E:\Andaaz Se\backend\data\backups")
    backups = sorted(backups_dir.glob("andaaz_se_pre_p4_*.db"))
    test_db = tmp_path / "cloned_legacy.db"

    if backups:
        shutil.copyfile(backups[-1], test_db)
        expected_videos = 18
        expected_analyzed = 16
        expected_recipes = 10
        expected_translations = 1
    else:
        # Fallback self-contained legacy DB shape if running outside local workspace backup
        with sqlite3.connect(test_db) as conn:
            conn.execute(
                "CREATE TABLE videos (id TEXT PRIMARY KEY, original_filename TEXT NOT NULL, storage_key TEXT NOT NULL UNIQUE, file_size_bytes INTEGER NOT NULL, mime_type TEXT NOT NULL, uploaded_at TEXT NOT NULL, status TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE video_processing (video_id TEXT PRIMARY KEY, status TEXT NOT NULL, started_at TEXT, completed_at TEXT, error_code TEXT, error_message TEXT, metadata_json TEXT, audio_json TEXT, frames_json TEXT NOT NULL DEFAULT '[]')"
            )
            conn.execute(
                "CREATE TABLE video_visual_analyses (video_id TEXT PRIMARY KEY, analysis_id TEXT NOT NULL, provider TEXT NOT NULL, model_name TEXT NOT NULL, status TEXT NOT NULL, total_frames INTEGER NOT NULL DEFAULT 0, analyzed_frame_count INTEGER NOT NULL DEFAULT 0, results_json TEXT NOT NULL DEFAULT '[]', started_at TEXT, completed_at TEXT, error_code TEXT, error_message TEXT)"
            )
            conn.execute(
                "CREATE TABLE video_transcriptions (video_id TEXT PRIMARY KEY, provider TEXT NOT NULL, job_name TEXT, status TEXT NOT NULL, requested_language_mode TEXT NOT NULL, detected_language TEXT, detected_languages_json TEXT NOT NULL DEFAULT '[]', average_confidence REAL, transcript_text TEXT, segments_json TEXT NOT NULL DEFAULT '[]', language_limitations_note TEXT, started_at TEXT, completed_at TEXT, error_code TEXT, error_message TEXT)"
            )
            conn.execute(
                "CREATE TABLE video_recipes (video_id TEXT PRIMARY KEY, recipe_id TEXT NOT NULL, provider TEXT NOT NULL, model_name TEXT NOT NULL, status TEXT NOT NULL, audio_included INTEGER NOT NULL DEFAULT 0, visual_frames_used INTEGER NOT NULL DEFAULT 0, recipe_json TEXT, started_at TEXT, completed_at TEXT, error_code TEXT, error_message TEXT)"
            )
            conn.execute(
                "CREATE TABLE video_recipe_translations (video_id TEXT NOT NULL, target_language TEXT NOT NULL, source_recipe_id TEXT NOT NULL, language_label TEXT NOT NULL, provider TEXT NOT NULL, model_name TEXT NOT NULL, recipe_json TEXT NOT NULL, translated_at TEXT NOT NULL, PRIMARY KEY (video_id, target_language))"
            )
            conn.execute(
                "CREATE TABLE user_preferences (profile_key TEXT PRIMARY KEY, preferences_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE search_history (id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT NOT NULL, normalized_query TEXT NOT NULL, searched_at TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE recommendation_cache (cache_key TEXT PRIMARY KEY, scope TEXT NOT NULL, context_hash TEXT NOT NULL, provider TEXT NOT NULL, model_name TEXT NOT NULL, payload_json TEXT NOT NULL, generated_at TEXT NOT NULL)"
            )
            conn.execute(
                "INSERT INTO videos VALUES ('leg-1', 'dal.mp4', 'videos/2026/12/leg-1.mp4', 1000, 'video/mp4', '2026-12-18T10:00:00+00:00', 'media_ready')"
            )
        expected_videos = 1
        expected_analyzed = 0
        expected_recipes = 0
        expected_translations = 0

    first_run = migrate_legacy_owner(
        db_path=test_db,
        owner_email="initial_owner@example.com",
        owner_full_name="Initial Owner",
        owner_password="InitialOwnerPass2026!",
        backup_dir=tmp_path / "backups",
    )
    assert Path(first_run["backup_path"]).is_file()
    assert first_run["created_owner"] is True
    assert first_run["after_counts"]["videos"] == expected_videos
    assert first_run["after_counts"]["visual_analyses_completed"] == expected_analyzed
    assert first_run["after_counts"]["recipes_completed"] == expected_recipes
    assert first_run["after_counts"]["translations"] == expected_translations
    assert first_run["after_counts"]["videos_unassigned"] == 0

    # Repeatable / idempotent second execution assigns 0 new rows and preserves everything
    second_run = migrate_legacy_owner(
        db_path=test_db,
        owner_email="initial_owner@example.com",
        backup_dir=tmp_path / "backups",
    )
    assert second_run["created_owner"] is False
    assert second_run["assigned_counts"]["videos"] == 0
    assert second_run["after_counts"] == first_run["after_counts"]

    # Owner sees all migrated records via /api/dashboard; a brand-new user sees 0
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=test_db,
        auth_jwt_secret="migration-test-jwt-secret-min-32-chars!",
        auth_token_pepper="migration-test-pepper-min-32-chars!",
    )
    email_adapter = CaptureEmailAdapter(configured=True)
    app = create_app(settings)
    app.dependency_overrides[get_email_adapter] = lambda: email_adapter

    with TestClient(app) as owner_client, TestClient(app) as other_client:
        assert (
            owner_client.post(
                "/api/auth/login",
                json={
                    "email": "initial_owner@example.com",
                    "password": "InitialOwnerPass2026!",
                },
            ).status_code
            == 200
        )
        owner_dash = owner_client.get("/api/dashboard")
        assert owner_dash.status_code == 200
        assert owner_dash.json()["summary"]["total_videos_uploaded"] == expected_videos
        assert owner_dash.json()["summary"]["total_videos_analyzed"] == expected_analyzed
        assert owner_dash.json()["summary"]["total_recipes_generated"] == expected_recipes

        _register_verify_login(
            other_client,
            email_adapter,
            full_name="New User",
            email="newuser@example.com",
            password="NewUserPass2026!",
        )
        other_dash = other_client.get("/api/dashboard")
        assert other_dash.status_code == 200
        assert other_dash.json()["summary"]["total_videos_uploaded"] == 0
        assert other_dash.json()["items"] == []
