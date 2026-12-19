"""Pydantic schemas for Gemini vision analysis of extracted video frames."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class VisualAnalysisStatus(str, Enum):
    """Real lifecycle states for frame visual analysis."""

    NOT_STARTED = "not_started"
    QUEUED = "queued"
    ANALYZING_FRAMES = "analyzing_frames"
    COMPLETED = "completed"
    FAILED = "failed"


ACTIVE_VISUAL_ANALYSIS_STATUSES = {
    VisualAnalysisStatus.QUEUED,
    VisualAnalysisStatus.ANALYZING_FRAMES,
}


class UncertaintyLabel(str, Enum):
    """Explicit certainty markers for visually detected ingredients and quantities."""

    CERTAIN = "certain"
    APPROXIMATE = "approximate"
    UNCERTAIN = "uncertain"


class VisualIngredient(BaseModel):
    """Ingredient observed in a cooking video frame."""

    name: str = Field(min_length=1)
    estimated_quantity: str | None = None
    unit: str | None = None
    uncertainty_label: UncertaintyLabel = UncertaintyLabel.UNCERTAIN


class VisualCookingAction(BaseModel):
    """Cooking action observed at a specific frame timestamp."""

    action: str = Field(min_length=1)
    description: str = Field(min_length=1)
    timestamp_seconds: float = Field(ge=0.0)


class FrameVisualAnalysis(BaseModel):
    """Structured visual analysis result for a single extracted JPEG frame."""

    frame_index: int = Field(ge=1)
    frame_storage_key: str
    timestamp_seconds: float = Field(ge=0.0)
    visible_ingredients: list[VisualIngredient] = Field(default_factory=list)
    cooking_actions: list[VisualCookingAction] = Field(default_factory=list)
    utensils: list[str] = Field(default_factory=list)
    cooking_equipment: list[str] = Field(default_factory=list)
    cooking_stage: str = Field(min_length=1)
    food_appearance_changes: str | None = None
    observations: str = Field(min_length=1)
    uncertainty_notes: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class VisualAnalysisRecord(BaseModel):
    """Persisted visual analysis job state and per-frame results."""

    video_id: str
    analysis_id: str
    provider: str = "gemini"
    model_name: str
    status: VisualAnalysisStatus = VisualAnalysisStatus.NOT_STARTED
    total_frames: int = Field(default=0, ge=0)
    analyzed_frame_count: int = Field(default=0, ge=0)
    results: list[FrameVisualAnalysis] = Field(default_factory=list)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None


class VisualAnalysisResponse(BaseModel):
    """Public API response for POST /analyze-visuals and GET /visual-analysis."""

    video_id: str
    analysis_id: str | None = None
    provider: str = "gemini"
    model_name: str | None = None
    status: VisualAnalysisStatus
    total_frames: int = Field(default=0, ge=0)
    analyzed_frame_count: int = Field(default=0, ge=0)
    results: list[FrameVisualAnalysis] = Field(default_factory=list)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_code: str | None = None
    error_message: str | None = None

    @classmethod
    def from_record(cls, record: VisualAnalysisRecord) -> "VisualAnalysisResponse":
        """Build API response from a persisted VisualAnalysisRecord."""
        return cls(
            video_id=record.video_id,
            analysis_id=record.analysis_id,
            provider=record.provider,
            model_name=record.model_name,
            status=record.status,
            total_frames=record.total_frames,
            analyzed_frame_count=record.analyzed_frame_count,
            results=record.results,
            started_at=record.started_at,
            completed_at=record.completed_at,
            error_code=record.error_code,
            error_message=record.error_message,
        )
