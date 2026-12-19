"""Orchestrates Phase 6 AI recipe synthesis from visual and transcription results."""

from datetime import datetime, timezone
import uuid

from fastapi import BackgroundTasks, status

from app.adapters.recipe.base import RecipeSynthesisAdapter
from app.adapters.repository.base import VideoRepository
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.schemas.recipe import (
    ACTIVE_RECIPE_SYNTHESIS_STATUSES,
    RecipeSynthesisRecord,
    RecipeSynthesisResponse,
    RecipeSynthesisStatus,
    RecipeTranslationRecord,
    RecipeTranslationResponse,
    SUPPORTED_RECIPE_LANGUAGES,
    resolve_recipe_language,
)
from app.schemas.transcription import TranscriptionStatus
from app.schemas.vision import VisualAnalysisStatus
from app.services.reliability import acquire_job_lock

logger = get_logger(__name__)


class RecipeSynthesisService:
    """Coordinates evidence gathering, Gemini recipe synthesis, and SQLite persistence."""

    def __init__(
        self,
        *,
        repository: VideoRepository,
        adapter: RecipeSynthesisAdapter,
        settings: Settings,
    ) -> None:
        self.repository = repository
        self.adapter = adapter
        self.settings = settings

    @staticmethod
    def _has_completed_evidence(visual_analysis, transcription) -> tuple[bool, bool, int]:
        visual_ready = bool(
            visual_analysis
            and visual_analysis.status == VisualAnalysisStatus.COMPLETED
            and len(visual_analysis.results) > 0
        )
        audio_ready = bool(
            transcription
            and transcription.status == TranscriptionStatus.COMPLETED
            and (transcription.transcript_text or transcription.segments)
        )
        frames_count = len(visual_analysis.results) if visual_ready else 0
        return visual_ready, audio_ready, frames_count

    def start_recipe_synthesis(
        self,
        video_id: str,
        background_tasks: BackgroundTasks,
        *,
        user_id: str,
    ) -> RecipeSynthesisResponse:
        """Validate ownership & prerequisites, persist job, and queue Gemini synthesis."""
        video = self.repository.get_video(video_id, user_id=user_id)
        if video is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        visual_analysis = self.repository.get_visual_analysis(video_id)
        transcription = self.repository.get_transcription(video_id)
        visual_ready, audio_ready, frames_count = self._has_completed_evidence(
            visual_analysis, transcription
        )

        if not visual_ready and not audio_ready:
            raise AppError(
                "Completed visual analysis or spoken transcription is required before synthesizing a recipe.",
                code="analysis_not_ready",
                status_code=status.HTTP_409_CONFLICT,
            )

        with acquire_job_lock("recipe_synthesis", video_id):
            existing = self.repository.get_recipe(video_id)
            if existing and existing.status in ACTIVE_RECIPE_SYNTHESIS_STATUSES:
                raise AppError(
                    f"Recipe synthesis is already in progress for video '{video_id}'.",
                    code="recipe_synthesis_in_progress",
                    status_code=status.HTTP_409_CONFLICT,
                )

            self.adapter.validate_configuration()

            now = datetime.now(timezone.utc)
            record = RecipeSynthesisRecord(
                video_id=video_id,
                recipe_id=str(uuid.uuid4()),
                provider=self.adapter.provider_name,
                model_name=self.adapter.model_name,
                status=RecipeSynthesisStatus.QUEUED,
                audio_included=audio_ready,
                visual_frames_used=frames_count,
                recipe=None,
                started_at=now,
                completed_at=None,
                error_code=None,
                error_message=None,
            )
            self.repository.upsert_recipe(record)

            background_tasks.add_task(self.run_recipe_synthesis, video_id)
            return RecipeSynthesisResponse.from_record(record)

    def run_recipe_synthesis(self, video_id: str) -> RecipeSynthesisResponse:
        """Execute structured recipe synthesis and persist result or error in SQLite."""
        record = self.repository.get_recipe(video_id) or RecipeSynthesisRecord(
            video_id=video_id,
            recipe_id=str(uuid.uuid4()),
            provider=self.adapter.provider_name,
            model_name=self.adapter.model_name,
            started_at=datetime.now(timezone.utc),
        )
        if record.started_at is None:
            record.started_at = datetime.now(timezone.utc)

        try:
            video = self.repository.get_video(video_id)
            if video is None:
                raise AppError(
                    f"Video '{video_id}' was not found.",
                    code="video_not_found",
                    status_code=status.HTTP_404_NOT_FOUND,
                )

            media = self.repository.get_processing(video_id)
            visual_analysis = self.repository.get_visual_analysis(video_id)
            transcription = self.repository.get_transcription(video_id)
            visual_ready, audio_ready, frames_count = self._has_completed_evidence(
                visual_analysis, transcription
            )

            if not visual_ready and not audio_ready:
                raise AppError(
                    "Completed visual analysis or spoken transcription is required before synthesizing a recipe.",
                    code="analysis_not_ready",
                    status_code=status.HTTP_409_CONFLICT,
                )

            record.status = RecipeSynthesisStatus.SYNTHESIZING
            record.audio_included = audio_ready
            record.visual_frames_used = frames_count
            record.error_code = None
            record.error_message = None
            self.repository.upsert_recipe(record)

            synthesized = self.adapter.synthesize_recipe(
                video=video,
                media=media,
                visual_analysis=visual_analysis,
                transcription=transcription,
            )

            record.recipe = synthesized
            record.status = RecipeSynthesisStatus.COMPLETED
            record.completed_at = datetime.now(timezone.utc)
            self.repository.upsert_recipe(record)
            logger.info(
                "Completed recipe_id=%s for video_id=%s frames=%d audio=%s model=%s",
                record.recipe_id,
                video_id,
                frames_count,
                audio_ready,
                record.model_name,
            )

        except AppError as exc:
            logger.warning(
                "Recipe synthesis failed for video_id=%s [%s]: %s",
                video_id,
                exc.code,
                exc.message,
            )
            record.status = RecipeSynthesisStatus.FAILED
            record.completed_at = datetime.now(timezone.utc)
            record.error_code = exc.code
            record.error_message = exc.message
            self.repository.upsert_recipe(record)
        except Exception as exc:
            logger.exception(
                "Unexpected recipe synthesis failure for video_id=%s: %s",
                video_id,
                exc,
            )
            record.status = RecipeSynthesisStatus.FAILED
            record.completed_at = datetime.now(timezone.utc)
            record.error_code = "recipe_synthesis_error"
            record.error_message = (
                "Unexpected error occurred while synthesizing your recipe."
            )
            self.repository.upsert_recipe(record)

        return RecipeSynthesisResponse.from_record(record)

    def get_recipe(self, video_id: str, *, user_id: str) -> RecipeSynthesisResponse:
        """Return persisted recipe synthesis status, structured recipe, and errors for user_id."""
        video = self.repository.get_video(video_id, user_id=user_id)
        if video is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        record = self.repository.get_recipe(video_id)
        if record is None:
            return RecipeSynthesisResponse(
                video_id=video_id,
                provider=self.adapter.provider_name,
                model_name=self.adapter.model_name,
                status=RecipeSynthesisStatus.NOT_STARTED,
            )
        return RecipeSynthesisResponse.from_record(record)

    def translate_recipe(
        self,
        video_id: str,
        target_language: str,
        *,
        user_id: str,
    ) -> RecipeTranslationResponse:
        """Translate a user-owned completed recipe into target_language with SQLite caching."""
        video = self.repository.get_video(video_id, user_id=user_id)
        if video is None:
            raise AppError(
                f"Video '{video_id}' was not found.",
                code="video_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        resolved = resolve_recipe_language(target_language)
        if resolved is None:
            supported_names = ", ".join(SUPPORTED_RECIPE_LANGUAGES.values())
            raise AppError(
                f"Language '{target_language}' is not supported. Supported languages: {supported_names}.",
                code="unsupported_language",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        lang_code, lang_name = resolved

        record = self.repository.get_recipe(video_id)
        if (
            record is None
            or record.status != RecipeSynthesisStatus.COMPLETED
            or record.recipe is None
        ):
            raise AppError(
                "A completed recipe is required before translating.",
                code="recipe_not_ready",
                status_code=status.HTTP_409_CONFLICT,
            )

        if lang_code == "en":
            return RecipeTranslationResponse(
                video_id=video_id,
                recipe_id=record.recipe_id,
                target_language="en",
                language_label=SUPPORTED_RECIPE_LANGUAGES["en"],
                provider=record.provider,
                model_name=record.model_name,
                cached=True,
                recipe=record.recipe,
                translated_at=record.completed_at or datetime.now(timezone.utc),
            )

        cached = self.repository.get_recipe_translation(video_id, lang_code)
        if cached is not None and cached.source_recipe_id == record.recipe_id:
            return RecipeTranslationResponse.from_record(cached, cached=True)

        self.adapter.validate_configuration()

        translated_payload = self.adapter.translate_recipe(
            recipe=record.recipe,
            target_language=lang_code,
            target_language_name=lang_name,
        )

        translation_record = RecipeTranslationRecord(
            video_id=video_id,
            source_recipe_id=record.recipe_id,
            target_language=lang_code,
            language_label=lang_name,
            provider=self.adapter.provider_name,
            model_name=self.adapter.model_name,
            recipe=translated_payload,
            translated_at=datetime.now(timezone.utc),
        )
        self.repository.upsert_recipe_translation(translation_record)
        logger.info(
            "Translated recipe_id=%s for video_id=%s to %s (%s)",
            record.recipe_id,
            video_id,
            lang_code,
            lang_name,
        )
        return RecipeTranslationResponse.from_record(translation_record, cached=False)
