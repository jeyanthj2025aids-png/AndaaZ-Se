"""Provider-agnostic vision analysis adapter contract."""

from pathlib import Path
from typing import Protocol

from app.schemas.media import ExtractedFrame
from app.schemas.vision import FrameVisualAnalysis


class VisionAdapter(Protocol):
    """Contract for multimodal frame analysis providers (e.g., Gemini)."""

    provider_name: str
    model_name: str

    def validate_configuration(self) -> None:
        """Verify provider API key and model configuration are valid."""
        ...

    def analyze_frame(
        self,
        frame: ExtractedFrame,
        frame_path: Path,
        *,
        previous_summary: str | None = None,
    ) -> FrameVisualAnalysis:
        """Analyze one extracted JPEG cooking frame and return structured observations."""
        ...
