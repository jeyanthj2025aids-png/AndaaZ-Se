"""Pydantic schemas for Phase 6 Gemini structured recipe synthesis."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from app.schemas.vision import UncertaintyLabel


class RecipeSynthesisStatus(str, Enum):
    """Real lifecycle states for structured recipe synthesis."""

    NOT_STARTED = "not_started"
    QUEUED = "queued"
    SYNTHESIZING = "synthesizing"
    COMPLETED = "completed"
    FAILED = "failed"


ACTIVE_RECIPE_SYNTHESIS_STATUSES = {
    RecipeSynthesisStatus.QUEUED,
    RecipeSynthesisStatus.SYNTHESIZING,
}


class RecipeInformationSource(str, Enum):
    """Provenance distinguishing observed, spoken, and inferred recipe data."""

    VISUALLY_OBSERVED = "visually_observed"
    SPOKEN = "spoken"
    INFERRED = "inferred"


class SynthesizedIngredient(BaseModel):
    """Structured recipe ingredient grounded in visual/audio evidence."""

    name: str = Field(min_length=1)
    quantity: str | None = None
    unit: str | None = None
    preparation_note: str | None = None
    source: RecipeInformationSource = RecipeInformationSource.VISUALLY_OBSERVED
    certainty: UncertaintyLabel = UncertaintyLabel.UNCERTAIN
    evidence_timestamps: list[float] = Field(default_factory=list)
    notes: str | None = None


class SynthesizedCookingStep(BaseModel):
    """Ordered cooking instruction with evidence timestamps and uncertainty markers."""

    step_number: int = Field(ge=1)
    title: str = Field(min_length=1)
    instruction: str = Field(min_length=1)
    timestamp_seconds: float | None = Field(default=None, ge=0.0)
    duration_note: str | None = None
    sources: list[RecipeInformationSource] = Field(default_factory=list)
    evidence_frame_indices: list[int] = Field(default_factory=list)
    certainty: UncertaintyLabel = UncertaintyLabel.APPROXIMATE
    uncertainty_note: str | None = None


class SynthesizedRecipePayload(BaseModel):
    """Complete structured recipe synthesized from video analysis and optional transcript."""

    dish_title: str = Field(min_length=1)
    short_description: str = Field(min_length=1)
    prep_time: str | None = None
    cook_time: str | None = None
    servings: str | None = None
    ingredients: list[SynthesizedIngredient] = Field(default_factory=list)
    instructions: list[SynthesizedCookingStep] = Field(default_factory=list)
    tips_and_uncertainties: list[str] = Field(default_factory=list)
    missing_audio_used: bool = False
    confidence_summary: str | None = None


class RecipeSynthesisRecord(BaseModel):
    """Persisted recipe synthesis job state and structured output."""

    video_id: str
    recipe_id: str
    provider: str = "gemini"
    model_name: str
    status: RecipeSynthesisStatus = RecipeSynthesisStatus.NOT_STARTED
    audio_included: bool = False
    visual_frames_used: int = Field(default=0, ge=0)
    recipe: SynthesizedRecipePayload | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None


class RecipeSynthesisResponse(BaseModel):
    """Public API response for POST /synthesize-recipe and GET /recipe."""

    video_id: str
    recipe_id: str | None = None
    provider: str = "gemini"
    model_name: str | None = None
    status: RecipeSynthesisStatus
    audio_included: bool = False
    visual_frames_used: int = Field(default=0, ge=0)
    recipe: SynthesizedRecipePayload | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None

    @classmethod
    def from_record(cls, record: RecipeSynthesisRecord) -> "RecipeSynthesisResponse":
        """Build public API response from a persisted RecipeSynthesisRecord."""
        return cls(
            video_id=record.video_id,
            recipe_id=record.recipe_id,
            provider=record.provider,
            model_name=record.model_name,
            status=record.status,
            audio_included=record.audio_included,
            visual_frames_used=record.visual_frames_used,
            recipe=record.recipe,
            started_at=record.started_at,
            completed_at=record.completed_at,
            error_code=record.error_code,
            error_message=record.error_message,
        )


SUPPORTED_RECIPE_LANGUAGES: dict[str, str] = {
    "en": "English",
    "ta": "Tamil",
    "hi": "Hindi",
    "kn": "Kannada",
    "mr": "Marathi",
    "ml": "Malayalam",
}

_LANGUAGE_ALIASES: dict[str, str] = {
    **{code: code for code in SUPPORTED_RECIPE_LANGUAGES},
    **{name.lower(): code for code, name in SUPPORTED_RECIPE_LANGUAGES.items()},
}


def resolve_recipe_language(raw_language: str) -> tuple[str, str] | None:
    """Resolve a language code or display name to (code, English display name), or None."""
    cleaned = (raw_language or "").strip().lower()
    code = _LANGUAGE_ALIASES.get(cleaned)
    if not code:
        return None
    return code, SUPPORTED_RECIPE_LANGUAGES[code]


class RecipeTranslationRequest(BaseModel):
    """Request payload for translating an existing synthesized recipe."""

    target_language: str = Field(min_length=1, max_length=40)


class RecipeTranslationRecord(BaseModel):
    """Persisted cached translation of a synthesized recipe."""

    video_id: str
    source_recipe_id: str
    target_language: str
    language_label: str
    provider: str = "gemini"
    model_name: str
    recipe: SynthesizedRecipePayload
    translated_at: datetime


class RecipeTranslationResponse(BaseModel):
    """Public API response for POST /translate-recipe."""

    video_id: str
    recipe_id: str
    target_language: str
    language_label: str
    provider: str = "gemini"
    model_name: str
    cached: bool = False
    recipe: SynthesizedRecipePayload
    translated_at: datetime

    @classmethod
    def from_record(
        cls, record: RecipeTranslationRecord, *, cached: bool
    ) -> "RecipeTranslationResponse":
        """Build public translation API response from a persisted translation record."""
        return cls(
            video_id=record.video_id,
            recipe_id=record.source_recipe_id,
            target_language=record.target_language,
            language_label=record.language_label,
            provider=record.provider,
            model_name=record.model_name,
            cached=cached,
            recipe=record.recipe,
            translated_at=record.translated_at,
        )
