"""Common API response, error, and health-check schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Structured error payload."""

    code: str
    message: str
    details: Any | None = None


class ErrorResponse(BaseModel):
    """Standard error envelope."""

    status: str = Field(default="error")
    error: ErrorDetail


class ConfiguredModules(BaseModel):
    """Active adapter configuration identifiers exposed safely (no secrets)."""

    storage: str
    repository: str
    ai_provider: str
    stt_provider: str


class CapabilityStatus(BaseModel):
    """Availability status for a backend analysis capability."""

    available: bool
    reason: str


class ServiceCapabilities(BaseModel):
    """Live capability flags derived from backend configuration (no secrets)."""

    audio: CapabilityStatus
    visual: CapabilityStatus


class HealthResponse(BaseModel):
    """Response model for GET /api/health."""

    status: str = Field(description="Current API operational state.")
    service: str
    version: str
    environment: str
    timestamp: datetime
    uptime_seconds: float = Field(ge=0.0)
    modules: ConfiguredModules
    capabilities: ServiceCapabilities


class LivenessResponse(BaseModel):
    """Response model for GET /api/health/live."""

    status: str = Field(default="alive")
    service: str
    version: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    """Response model for GET /api/health/ready."""

    status: str
    service: str
    version: str
    environment: str
    timestamp: datetime
    checks: dict[str, str]
