"""Google Gemini structured recipe synthesis adapter using google-genai."""

import json

from google import genai
from google.genai import errors as genai_errors

from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.gemini import (
    create_gemini_client,
    generate_structured_with_gemini,
    map_gemini_api_error,
    validate_gemini_configuration,
)
from app.core.logging import get_logger
from app.schemas.media import MediaProcessingRecord
from app.schemas.recipe import SynthesizedRecipePayload
from app.schemas.transcription import TranscriptionRecord, TranscriptionStatus
from app.schemas.video import VideoRecord
from app.schemas.vision import VisualAnalysisRecord, VisualAnalysisStatus

logger = get_logger(__name__)

_SYSTEM_INSTRUCTION = (
    "You are a culinary recipe synthesis specialist for Andaaz Se. "
    "Generate a clear, structured, authentic recipe ONLY from the supplied "
    "visual frame analysis and optional spoken audio transcript. "
    "Strict rules:\n"
    "1. NEVER invent ingredients, exact quantities, prep times, cook times, "
    "servings, or cooking steps not supported by the visual observations or transcript.\n"
    "2. Set prep_time, cook_time, and servings to null whenever they cannot be reliably determined.\n"
    "3. Classify every ingredient source accurately as 'visually_observed', 'spoken', or 'inferred'. "
    "Only use 'inferred' when a cooking step unmistakably implies an ingredient (and mark its certainty 'uncertain' or 'approximate').\n"
    "4. Mark certainty accurately ('certain', 'approximate', or 'uncertain') on every ingredient and cooking step.\n"
    "5. Preserve real source video timestamps (evidence_timestamps, timestamp_seconds) and frame indices (evidence_frame_indices).\n"
    "6. When spoken audio is missing or unavailable, set missing_audio_used to true and note that spoken measurements/names were not captured.\n"
    "7. Include practical uncertainty notes in tips_and_uncertainties whenever quantities, heat levels, or off-camera steps are unclear."
)

_TRANSLATION_SYSTEM_INSTRUCTION = (
    "You are a multilingual culinary translator for Andaaz Se. "
    "Translate the supplied structured cooking recipe into the requested target language "
    "using natural, fluent culinary phrasing rather than awkward word-for-word translation.\n"
    "Strict preservation rules:\n"
    "1. Preserve the exact number and order of ingredients and cooking instruction steps.\n"
    "2. NEVER change numeric quantities, measurement units (g, kg, ml, tsp, tbsp, cup), "
    "cooking temperatures, duration numbers, timestamps, source labels, or certainty levels.\n"
    "3. Keep prep_time, cook_time, and servings as null whenever the original is null; "
    "when present, preserve all digits and timings accurately.\n"
    "4. Keep commonly recognized culinary terms understandable and natural in the target language.\n"
    "5. Translate dish_title, short_description, ingredient names, preparation_note, "
    "notes, step title, step instruction, duration_note text, tips_and_uncertainties, "
    "uncertainty_note, and confidence_summary."
)

_TRANSIENT_API_STATUS_CODES = {429, 500, 503}


class GeminiRecipeAdapter:
    """Synthesizes structured recipes from visual + audio analysis using Gemini."""

    provider_name = "gemini"

    def __init__(
        self,
        settings: Settings,
        *,
        client: genai.Client | None = None,
        retry_delays: tuple[float, ...] = (1.5, 3.0),
    ) -> None:
        self.settings = settings
        self.model_name = settings.gemini_model
        self._client = client
        self._retry_delays = retry_delays

    def validate_configuration(self) -> None:
        """Ensure GEMINI_API_KEY is configured before starting recipe synthesis."""
        validate_gemini_configuration(self.settings, client=self._client)

    def _get_client(self) -> genai.Client:
        if self._client is not None:
            return self._client
        self._client = create_gemini_client(self.settings)
        return self._client

    @staticmethod
    def _build_prompt(
        *,
        video: VideoRecord,
        media: MediaProcessingRecord | None,
        visual_analysis: VisualAnalysisRecord | None,
        transcription: TranscriptionRecord | None,
    ) -> str:
        duration_sec = (
            media.metadata.duration_seconds
            if media and media.metadata
            else None
        )
        has_transcript = bool(
            transcription
            and transcription.status == TranscriptionStatus.COMPLETED
            and (transcription.transcript_text or transcription.segments)
        )

        visual_frames = []
        if (
            visual_analysis
            and visual_analysis.status == VisualAnalysisStatus.COMPLETED
            and visual_analysis.results
        ):
            for frame in visual_analysis.results:
                visual_frames.append(
                    {
                        "frame_index": frame.frame_index,
                        "timestamp_seconds": frame.timestamp_seconds,
                        "cooking_stage": frame.cooking_stage,
                        "visible_ingredients": [
                            ing.model_dump() for ing in frame.visible_ingredients
                        ],
                        "cooking_actions": [
                            act.model_dump() for act in frame.cooking_actions
                        ],
                        "utensils": frame.utensils,
                        "cooking_equipment": frame.cooking_equipment,
                        "food_appearance_changes": frame.food_appearance_changes,
                        "observations": frame.observations,
                        "uncertainty_notes": frame.uncertainty_notes,
                        "confidence": frame.confidence,
                    }
                )

        evidence_bundle = {
            "video_context": {
                "original_filename": video.original_filename,
                "duration_seconds": duration_sec,
            },
            "visual_analysis": {
                "available": len(visual_frames) > 0,
                "analyzed_frame_count": len(visual_frames),
                "frames": visual_frames,
            },
            "audio_transcription": {
                "available": has_transcript,
                "language": transcription.detected_language
                if has_transcript and transcription
                else None,
                "transcript_text": transcription.transcript_text
                if has_transcript and transcription
                else None,
                "segments": [
                    seg.model_dump() for seg in (transcription.segments or [])
                ]
                if has_transcript and transcription
                else [],
            },
        }

        return (
            "Synthesize a structured cooking recipe grounded strictly in the following "
            "verified visual and spoken evidence JSON. Do not invent unseen ingredients, "
            "unsupported measurements, or prep/cook/servings values when uncertain "
            "(leave them null). Preserve evidence timestamps and frame indices.\n\n"
            f"EVIDENCE_JSON:\n{json.dumps(evidence_bundle, ensure_ascii=False)}"
        )

    @staticmethod
    def _map_api_error(exc: genai_errors.APIError) -> AppError:
        return map_gemini_api_error(exc, action_label="recipe synthesis")

    def _generate_structured_recipe(
        self,
        *,
        prompt: str,
        system_instruction: str,
        temperature: float,
        context_label: str,
    ) -> SynthesizedRecipePayload:
        """Invoke Gemini structured output with unified transient retry and error mapping."""
        return generate_structured_with_gemini(
            client=self._get_client(),
            model_name=self.model_name,
            prompt=prompt,
            system_instruction=system_instruction,
            schema_cls=SynthesizedRecipePayload,
            temperature=temperature,
            retry_delays=self._retry_delays,
            context_label=context_label,
            action_label="recipe synthesis",
        )

    @staticmethod
    def _pin_original_recipe_invariants(
        original: SynthesizedRecipePayload,
        translated: SynthesizedRecipePayload,
    ) -> SynthesizedRecipePayload:
        """Preserve exact measurements, timestamps, frame indices, and certainty metadata."""
        if len(translated.ingredients) != len(original.ingredients):
            raise AppError(
                "Translated recipe ingredient count did not match the original recipe.",
                code="gemini_invalid_response",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        if len(translated.instructions) != len(original.instructions):
            raise AppError(
                "Translated recipe step count did not match the original recipe.",
                code="gemini_invalid_response",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        pinned_ingredients = [
            trans_ing.model_copy(
                update={
                    "quantity": orig_ing.quantity,
                    "unit": orig_ing.unit,
                    "source": orig_ing.source,
                    "certainty": orig_ing.certainty,
                    "evidence_timestamps": list(orig_ing.evidence_timestamps),
                }
            )
            for orig_ing, trans_ing in zip(
                original.ingredients, translated.ingredients
            )
        ]

        pinned_steps = [
            trans_step.model_copy(
                update={
                    "step_number": orig_step.step_number,
                    "timestamp_seconds": orig_step.timestamp_seconds,
                    "sources": list(orig_step.sources),
                    "evidence_frame_indices": list(orig_step.evidence_frame_indices),
                    "certainty": orig_step.certainty,
                }
            )
            for orig_step, trans_step in zip(
                original.instructions, translated.instructions
            )
        ]

        return translated.model_copy(
            update={
                "prep_time": translated.prep_time if original.prep_time else None,
                "cook_time": translated.cook_time if original.cook_time else None,
                "servings": translated.servings if original.servings else None,
                "ingredients": pinned_ingredients,
                "instructions": pinned_steps,
                "missing_audio_used": original.missing_audio_used,
            }
        )

    def synthesize_recipe(
        self,
        *,
        video: VideoRecord,
        media: MediaProcessingRecord | None,
        visual_analysis: VisualAnalysisRecord | None,
        transcription: TranscriptionRecord | None,
    ) -> SynthesizedRecipePayload:
        """Call Gemini to synthesize a structured, evidence-backed recipe."""
        prompt = self._build_prompt(
            video=video,
            media=media,
            visual_analysis=visual_analysis,
            transcription=transcription,
        )
        payload = self._generate_structured_recipe(
            prompt=prompt,
            system_instruction=_SYSTEM_INSTRUCTION,
            temperature=0.15,
            context_label=f"recipe synthesis for video_id={video.video_id}",
        )

        has_transcript = bool(
            transcription
            and transcription.status == TranscriptionStatus.COMPLETED
            and (transcription.transcript_text or transcription.segments)
        )
        if not has_transcript and not payload.missing_audio_used:
            payload.missing_audio_used = True

        return payload

    def translate_recipe(
        self,
        *,
        recipe: SynthesizedRecipePayload,
        target_language: str,
        target_language_name: str,
    ) -> SynthesizedRecipePayload:
        """Translate a structured recipe into target_language using Gemini."""
        prompt = (
            f"Translate the following structured cooking recipe into natural "
            f"{target_language_name} (ISO code: {target_language}). Preserve every "
            f"ingredient quantity, measurement unit, temperature, duration number, "
            f"timestamp, source, and certainty exactly.\n\n"
            f"RECIPE_JSON:\n{recipe.model_dump_json()}"
        )
        translated = self._generate_structured_recipe(
            prompt=prompt,
            system_instruction=_TRANSLATION_SYSTEM_INSTRUCTION,
            temperature=0.1,
            context_label=f"recipe translation ({target_language})",
        )
        return self._pin_original_recipe_invariants(recipe, translated)
