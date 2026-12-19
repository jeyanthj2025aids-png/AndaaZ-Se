"""Provider-agnostic structured recipe synthesis adapter contract."""

from typing import Protocol

from app.schemas.media import MediaProcessingRecord
from app.schemas.recipe import SynthesizedRecipePayload
from app.schemas.transcription import TranscriptionRecord
from app.schemas.video import VideoRecord
from app.schemas.vision import VisualAnalysisRecord


class RecipeSynthesisAdapter(Protocol):
    """Contract for LLM providers generating grounded recipes from video evidence."""

    provider_name: str
    model_name: str

    def validate_configuration(self) -> None:
        """Verify provider API key and model configuration are valid."""
        ...

    def synthesize_recipe(
        self,
        *,
        video: VideoRecord,
        media: MediaProcessingRecord | None,
        visual_analysis: VisualAnalysisRecord | None,
        transcription: TranscriptionRecord | None,
    ) -> SynthesizedRecipePayload:
        """Synthesize a structured recipe grounded strictly in real analysis outputs."""
        ...

    def translate_recipe(
        self,
        *,
        recipe: SynthesizedRecipePayload,
        target_language: str,
        target_language_name: str,
    ) -> SynthesizedRecipePayload:
        """Translate a structured recipe into target_language while preserving facts and measures."""
        ...
