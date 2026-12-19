"""Tests for GET /api/health and application error handling."""

from fastapi import APIRouter
from fastapi.testclient import TestClient

from app.core.config import (
    AppEnvironment,
    RepositoryBackend,
    Settings,
    StorageBackend,
)
from app.core.exceptions import AppError
from app.main import create_app


def test_health_endpoint_returns_live_metadata() -> None:
    """GET /api/health returns service status, environment, and configured modules."""
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        app_version="0.1.0",
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.SQLITE,
    )
    app = create_app(settings=settings)

    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["service"] == "Andaaz Se"
    assert body["version"] == "0.1.0"
    assert body["environment"] == "test"
    assert body["uptime_seconds"] >= 0.0
    assert body["modules"] == {
        "storage": "local",
        "repository": "sqlite",
        "ai_provider": "gemini",
        "stt_provider": "aws_transcribe",
    }
    assert "timestamp" in body


def test_cors_header_allows_configured_frontend_origin() -> None:
    """Configured frontend origin receives Access-Control-Allow-Origin header."""
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.TEST,
        cors_origins=["http://localhost:5173"],
    )
    app = create_app(settings=settings)

    with TestClient(app) as client:
        response = client.get(
            "/api/health",
            headers={"Origin": "http://localhost:5173"},
        )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_app_error_uses_standard_error_envelope() -> None:
    """Custom AppError instances serialize into the standard ErrorResponse envelope."""
    settings = Settings(_env_file=None, app_env=AppEnvironment.TEST)
    app = create_app(settings=settings)

    probe_router = APIRouter()

    @probe_router.get("/api/_test-error")
    def trigger_error() -> None:
        raise AppError("Invalid state", code="invalid_state", status_code=409)

    app.include_router(probe_router)

    with TestClient(app) as client:
        response = client.get("/api/_test-error")

    assert response.status_code == 409
    assert response.json() == {
        "status": "error",
        "error": {
            "code": "invalid_state",
            "message": "Invalid state",
            "details": None,
        },
    }
