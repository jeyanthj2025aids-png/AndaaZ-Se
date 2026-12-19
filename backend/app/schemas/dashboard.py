"""Pydantic schemas for User Dashboard & Activity History."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class DashboardActivityStatus(str, Enum):
    """Verified high-level activity statuses derived from real backend records."""

    UPLOADED = "Uploaded"
    PROCESSING = "Processing"
    ANALYSING = "Analysing"
    RECIPE_GENERATED = "Recipe Generated"
    FAILED = "Failed"


class DashboardSummary(BaseModel):
    """Aggregate statistics derived strictly from SQLite records."""

    total_videos_uploaded: int = Field(ge=0)
    total_videos_analyzed: int = Field(ge=0)
    total_recipes_generated: int = Field(ge=0)
    incomplete_or_failed_count: int = Field(ge=0)
    total_translations_cached: int = Field(ge=0)


class DashboardActivityItem(BaseModel):
    """Single historical cooking video entry and associated pipeline states."""

    video_id: str
    original_filename: str
    mime_type: str
    file_size_bytes: int = Field(ge=1)
    uploaded_at: datetime
    duration_seconds: float | None = None
    processing_status: str
    visual_analysis_status: str
    transcription_status: str
    recipe_status: str
    activity_status: DashboardActivityStatus
    recipe_id: str | None = None
    recipe_title: str | None = None
    recipe_description: str | None = None
    analyzed_frame_count: int = Field(ge=0)
    available_languages: list[str] = Field(default_factory=list)
    active_language: str | None = None
    thumbnail_url: str | None = None


class DashboardPagination(BaseModel):
    """Pagination metadata for historical activity queries."""

    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    has_more: bool = False


class DashboardResponse(BaseModel):
    """Response schema for GET /api/dashboard."""

    summary: DashboardSummary
    items: list[DashboardActivityItem] = Field(default_factory=list)
    pagination: DashboardPagination
