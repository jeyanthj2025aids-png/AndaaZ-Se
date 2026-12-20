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


def test_production_rejects_sqlite_and_wildcard_cors_and_allows_local_storage() -> None:
    """Production settings reject SQLite or wildcard CORS, while permitting local storage."""
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env=AppEnvironment.PRODUCTION,
            cors_origins=["*"],
            storage_backend=StorageBackend.LOCAL,
            repository_backend=RepositoryBackend.POSTGRESQL,
            database_url="postgresql://user:pass@db.example.com:5432/andaaz_se",
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env=AppEnvironment.PRODUCTION,
            cors_origins=["https://andaazse.example"],
            storage_backend=StorageBackend.LOCAL,
            repository_backend=RepositoryBackend.SQLITE,
        )

    prod_local = Settings(
        _env_file=None,
        app_env=AppEnvironment.PRODUCTION,
        cors_origins=["https://andaazse.example"],
        storage_backend=StorageBackend.LOCAL,
        repository_backend=RepositoryBackend.POSTGRESQL,
        database_url="postgresql://user:pass@db.example.com:5432/andaaz_se",
        auth_cookie_samesite="none",
    )
    assert prod_local.is_production is True
    assert prod_local.storage_backend == StorageBackend.LOCAL
    assert prod_local.effective_auth_cookie_secure is True


def test_production_accepts_valid_cloud_configuration() -> None:
    """Production settings succeed with R2/S3, PostgreSQL/DynamoDB, and explicit CORS origin."""
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.PRODUCTION,
        cors_origins=["https://andaazse.example"],
        storage_backend=StorageBackend.R2,
        repository_backend=RepositoryBackend.POSTGRESQL,
        database_url="postgresql://user:pass@db.example.com:5432/andaaz_se",
        s3_endpoint_url="https://account.r2.cloudflarestorage.com",
        s3_access_key_id="r2-key-id",
        s3_secret_access_key="r2-secret",
        s3_bucket_name="andaaz-se-prod",
        auth_cookie_domain=".andaazse.example",
    )
    assert settings.is_production is True
    assert settings.storage_backend == StorageBackend.R2
    assert settings.repository_backend == RepositoryBackend.POSTGRESQL
    assert (
        settings.effective_database_url
        == "postgresql://user:pass@db.example.com:5432/andaaz_se"
    )
    assert settings.s3_endpoint_url == "https://account.r2.cloudflarestorage.com"
    assert settings.effective_s3_access_key_id == "r2-key-id"
    assert settings.effective_s3_secret_access_key == "r2-secret"
    assert settings.s3_bucket_name == "andaaz-se-prod"
    assert settings.auth_cookie_domain == ".andaazse.example"


def test_blank_optional_production_settings_normalize_to_none() -> None:
    """Blank optional strings and secrets normalize to None without breaking dev defaults."""
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.DEVELOPMENT,
        database_url="   ",
        s3_endpoint_url="  ",
        s3_access_key_id="",
        s3_secret_access_key="",
        s3_bucket_name=" ",
        auth_cookie_domain=" ",
    )
    assert settings.effective_database_url is None
    assert settings.s3_endpoint_url is None
    assert settings.effective_s3_access_key_id is None
    assert settings.effective_s3_secret_access_key is None
    assert settings.s3_bucket_name is None
    assert settings.auth_cookie_domain is None


def test_cookie_samesite_and_production_cloud_validation() -> None:
    """Validate SameSite rules and required PostgreSQL/R2 production settings."""
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env=AppEnvironment.DEVELOPMENT,
            auth_cookie_samesite="invalid",
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env=AppEnvironment.DEVELOPMENT,
            auth_cookie_samesite="none",
            auth_cookie_secure=False,
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env=AppEnvironment.PRODUCTION,
            cors_origins=["https://app.example.com"],
            storage_backend=StorageBackend.R2,
            s3_endpoint_url="https://acc.r2.cloudflarestorage.com",
            s3_bucket_name="bucket",
            repository_backend=RepositoryBackend.POSTGRESQL,
            database_url=None,
        )

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env=AppEnvironment.PRODUCTION,
            cors_origins=["https://app.example.com"],
            storage_backend=StorageBackend.R2,
            s3_endpoint_url=None,
            s3_bucket_name="bucket",
            repository_backend=RepositoryBackend.POSTGRESQL,
            database_url="postgresql://u:p@host:5432/db",
        )

    cross_domain = Settings(
        _env_file=None,
        app_env=AppEnvironment.PRODUCTION,
        cors_origins=["https://app.example.com"],
        storage_backend=StorageBackend.R2,
        s3_endpoint_url="https://acc.r2.cloudflarestorage.com",
        s3_bucket_name="bucket",
        repository_backend=RepositoryBackend.POSTGRESQL,
        database_url="postgresql://u:p@host:5432/db",
        auth_cookie_samesite="None",
    )
    assert cross_domain.auth_cookie_samesite == "none"
    assert cross_domain.effective_auth_cookie_secure is True

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env=AppEnvironment.PRODUCTION,
            cors_origins=["https://app.example.com"],
            storage_backend=StorageBackend.LOCAL,
            local_storage_dir="/tmp/same-dir",
            processing_storage_dir="/tmp/same-dir",
            repository_backend=RepositoryBackend.POSTGRESQL,
            database_url="postgresql://u:p@host:5432/db",
        )
