"""Tests for development and production configuration validation."""

import pytest
from pydantic import ValidationError

from app.core.config import (
    AIProvider,
    AppEnvironment,
    RepositoryBackend,
    STTProvider,
    Settings,
    StorageBackend,
)


def test_development_defaults() -> None:
    """Development settings default to local storage, SQLite, Gemini, and AWS Transcribe."""
    settings = Settings(_env_file=None, app_env=AppEnvironment.DEVELOPMENT)
    assert settings.app_env == AppEnvironment.DEVELOPMENT
    assert settings.storage_backend == StorageBackend.LOCAL
    assert settings.repository_backend == RepositoryBackend.SQLITE
    assert settings.ai_provider == AIProvider.GEMINI
    assert settings.stt_provider == STTProvider.AWS_TRANSCRIBE
    assert settings.is_production is False


def test_production_rejects_local_backends_and_wildcard_cors() -> None:
    """Production settings reject local storage, SQLite, or wildcard CORS."""
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env=AppEnvironment.PRODUCTION,
            cors_origins=["*"],
            storage_backend=StorageBackend.S3,
            repository_backend=RepositoryBackend.DYNAMODB,
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env=AppEnvironment.PRODUCTION,
            cors_origins=["https://andaazse.example"],
            storage_backend=StorageBackend.LOCAL,
            repository_backend=RepositoryBackend.DYNAMODB,
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env=AppEnvironment.PRODUCTION,
            cors_origins=["https://andaazse.example"],
            storage_backend=StorageBackend.S3,
            repository_backend=RepositoryBackend.SQLITE,
        )


def test_production_accepts_valid_cloud_configuration() -> None:
    """Production settings succeed with S3, DynamoDB, and explicit CORS origin."""
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.PRODUCTION,
        cors_origins=["https://andaazse.example"],
        storage_backend=StorageBackend.S3,
        repository_backend=RepositoryBackend.DYNAMODB,
    )
    assert settings.is_production is True
    assert settings.storage_backend == StorageBackend.S3
    assert settings.repository_backend == RepositoryBackend.DYNAMODB
