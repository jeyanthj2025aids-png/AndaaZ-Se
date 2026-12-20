"""Application configuration with strict development/production separation."""

from enum import Enum
from functools import lru_cache
import os
from pathlib import Path
import secrets

from pydantic import Field, PrivateAttr, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = Path(__file__).resolve().parents[3]


class AppEnvironment(str, Enum):
    """Supported runtime environments."""

    DEVELOPMENT = "development"
    PRODUCTION = "production"
    TEST = "test"


class StorageBackend(str, Enum):
    """Supported video/media storage backends."""

    LOCAL = "local"
    S3 = "s3"
    R2 = "r2"


class RepositoryBackend(str, Enum):
    """Supported recipe/job persistence backends."""

    SQLITE = "sqlite"
    POSTGRESQL = "postgresql"
    DYNAMODB = "dynamodb"


class AIProvider(str, Enum):
    """Supported multimodal/LLM recipe generation providers."""

    GEMINI = "gemini"


class VisionProvider(str, Enum):
    """Supported visual frame analysis providers."""

    GEMINI = "gemini"
    GROQ = "groq"
    CLOUDFLARE = "cloudflare"


class STTProvider(str, Enum):
    """Supported speech-to-text providers."""

    AWS_TRANSCRIBE = "aws_transcribe"
    ASSEMBLYAI = "assemblyai"


class EmailProvider(str, Enum):
    """Supported transactional email delivery backends."""

    NONE = "none"
    SMTP = "smtp"


def _resolve_env_files() -> list[str]:
    """Resolve environment-specific and secret .env files without mixing dev and prod."""
    env_name = os.getenv("APP_ENV", AppEnvironment.DEVELOPMENT.value).lower()
    if env_name == AppEnvironment.TEST.value:
        return []
    candidates = [
        BACKEND_DIR / f".env.{env_name}",
        ROOT_DIR / ".env",
        BACKEND_DIR / ".env",
    ]
    return [str(path) for path in candidates if path.is_file()]


class Settings(BaseSettings):
    """Validated application settings loaded from environment variables and env files."""

    model_config = SettingsConfigDict(
        env_file=_resolve_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="Andaaz Se", min_length=1)
    app_env: AppEnvironment = Field(default=AppEnvironment.DEVELOPMENT)
    app_version: str = Field(default="0.1.0", min_length=1)
    log_level: str = Field(default="INFO")

    api_host: str = Field(default="127.0.0.1")
    api_port: int = Field(default=8000, ge=1, le=65535)
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    storage_backend: StorageBackend = Field(default=StorageBackend.LOCAL)
    repository_backend: RepositoryBackend = Field(default=RepositoryBackend.SQLITE)
    ai_provider: AIProvider = Field(default=AIProvider.GEMINI)
    vision_provider: VisionProvider = Field(default=VisionProvider.GEMINI)
    stt_provider: STTProvider = Field(default=STTProvider.AWS_TRANSCRIBE)

    max_upload_size_mb: int = Field(default=200, ge=1, le=5120)
    max_upload_size_bytes: int | None = Field(default=None, ge=1)
    allowed_video_extensions: list[str] = Field(
        default_factory=lambda: [".mp4", ".mov", ".webm"]
    )
    local_storage_dir: Path = Field(default=BACKEND_DIR / "data" / "uploads")
    processing_storage_dir: Path = Field(default=BACKEND_DIR / "data" / "processed")
    sqlite_db_path: Path = Field(default=BACKEND_DIR / "data" / "andaaz_se.db")
    database_url: SecretStr | None = Field(default=None)

    ffmpeg_path: str = Field(default="ffmpeg", min_length=1)
    ffprobe_path: str = Field(default="ffprobe", min_length=1)
    frame_sample_interval_seconds: float = Field(default=10.0, gt=0.0, le=600.0)
    max_extracted_frames: int = Field(default=24, ge=1, le=500)
    frame_max_width: int = Field(default=1280, ge=160, le=3840)
    frame_jpeg_quality: int = Field(default=4, ge=2, le=31)
    media_process_timeout_seconds: int = Field(default=120, ge=1, le=3600)

    aws_region: str | None = Field(default=None)
    s3_bucket_name: str | None = Field(default=None)
    s3_endpoint_url: str | None = Field(default=None)
    s3_access_key_id: SecretStr | None = Field(default=None)
    s3_secret_access_key: SecretStr | None = Field(default=None)
    aws_transcribe_s3_bucket: str | None = Field(default=None)
    aws_transcribe_s3_prefix: str = Field(default="transcribe-staging")
    aws_transcribe_cleanup_staging: bool = Field(default=True)
    aws_transcribe_poll_interval_seconds: float = Field(default=3.0, ge=0.2, le=30.0)
    aws_transcribe_timeout_seconds: int = Field(default=300, ge=10, le=3600)
    supported_stt_languages: list[str] = Field(
        default_factory=lambda: ["ta-IN", "en-IN", "hi-IN"]
    )

    assemblyai_api_key: SecretStr | None = Field(default=None)
    assemblyai_base_url: str = Field(default="https://api.assemblyai.com")
    assemblyai_poll_interval_seconds: float = Field(default=3.0, ge=0.2, le=30.0)
    assemblyai_timeout_seconds: int = Field(default=300, ge=10, le=3600)
    assemblyai_request_timeout_seconds: float = Field(default=60.0, ge=5.0, le=300.0)

    gemini_api_key: SecretStr | None = Field(default=None)
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    gemini_timeout_seconds: int = Field(default=60, ge=5, le=600)

    groq_api_key: SecretStr | None = Field(default=None)
    groq_vision_model: str = Field(default="qwen/qwen3.8-27b")
    groq_base_url: str = Field(default="https://api.groq.com/openai/v1")
    groq_timeout_seconds: int = Field(default=60, ge=5, le=600)

    cloudflare_api_token: SecretStr | None = Field(default=None)
    cloudflare_account_id: SecretStr | None = Field(default=None)
    cloudflare_vision_model: str = Field(
        default="@cf/meta/llama-3.2-11b-vision-instruct"
    )
    cloudflare_base_url: str = Field(default="https://api.cloudflare.com/client/v4")
    cloudflare_timeout_seconds: int = Field(default=60, ge=5, le=600)

    auth_jwt_secret: SecretStr | None = Field(default=None)
    auth_token_pepper: SecretStr | None = Field(default=None)
    auth_access_token_ttl_minutes: int = Field(default=15, ge=1, le=120)
    auth_refresh_token_ttl_days: int = Field(default=14, ge=1, le=90)
    auth_remember_me_ttl_days: int = Field(default=30, ge=1, le=180)
    auth_email_verification_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    auth_password_reset_ttl_minutes: int = Field(default=30, ge=5, le=240)
    auth_login_max_attempts: int = Field(default=5, ge=2, le=25)
    auth_login_window_seconds: int = Field(default=300, ge=30, le=3600)
    auth_login_lockout_seconds: int = Field(default=300, ge=30, le=3600)
    auth_register_max_attempts: int = Field(default=10, ge=2, le=100)
    auth_register_window_seconds: int = Field(default=300, ge=30, le=3600)
    upload_rate_limit_max_requests: int = Field(default=20, ge=2, le=500)
    upload_rate_limit_window_seconds: int = Field(default=300, ge=30, le=3600)
    ai_rate_limit_max_requests: int = Field(default=30, ge=2, le=500)
    ai_rate_limit_window_seconds: int = Field(default=300, ge=30, le=3600)
    stale_job_timeout_seconds: int = Field(default=900, ge=0, le=86400)
    auth_cookie_secure: bool | None = Field(default=None)
    auth_cookie_samesite: str = Field(default="lax")
    auth_cookie_domain: str | None = Field(default=None)
    auth_require_email_verification: bool | None = Field(default=None)
    frontend_base_url: str = Field(default="http://localhost:5173")

    email_provider: EmailProvider = Field(default=EmailProvider.NONE)
    smtp_host: str | None = Field(default=None)
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str | None = Field(default=None)
    smtp_password: SecretStr | None = Field(default=None)
    smtp_from_email: str | None = Field(default=None)
    smtp_use_tls: bool = Field(default=True)
    _ephemeral_dev_auth_secret: str | None = PrivateAttr(default=None)

    @field_validator(
        "database_url",
        "s3_access_key_id",
        "s3_secret_access_key",
        "gemini_api_key",
        "groq_api_key",
        "cloudflare_api_token",
        "cloudflare_account_id",
        "assemblyai_api_key",
        mode="before",
    )
    @classmethod
    def normalize_blank_api_key(cls, value: object) -> object:
        """Treat blank API key values as unset."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("s3_endpoint_url", "s3_bucket_name", "auth_cookie_domain", mode="before")
    @classmethod
    def normalize_blank_optional_str(cls, value: object) -> object:
        """Treat blank optional configuration strings as unset."""
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("gemini_model", mode="before")
    @classmethod
    def normalize_gemini_model(cls, value: object) -> str:
        """Fallback to default Gemini vision model if GEMINI_MODEL is left blank."""
        if value is None:
            return "gemini-3.5-flash-lite"
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or "gemini-3.5-flash-lite"
        return str(value)

    @field_validator("groq_vision_model", mode="before")
    @classmethod
    def normalize_groq_vision_model(cls, value: object) -> str:
        """Fallback to verified Groq vision model if GROQ_VISION_MODEL is left blank."""
        if value is None:
            return "qwen/qwen3.8-27b"
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or "qwen/qwen3.8-27b"
        return str(value)

    @field_validator("cloudflare_vision_model", mode="before")
    @classmethod
    def normalize_cloudflare_vision_model(cls, value: object) -> str:
        """Fallback to verified Cloudflare vision model if CLOUDFLARE_VISION_MODEL is left blank."""
        if value is None:
            return "@cf/meta/llama-3.2-11b-vision-instruct"
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or "@cf/meta/llama-3.2-11b-vision-instruct"
        return str(value)

    @staticmethod
    def _extract_secret(secret: SecretStr | None) -> str | None:
        if secret is None:
            return None
        val = secret.get_secret_value().strip()
        return val or None

    @property
    def effective_database_url(self) -> str | None:
        """Return configured SQL/PostgreSQL connection string when set, else None."""
        return self._extract_secret(self.database_url)

    @property
    def effective_s3_access_key_id(self) -> str | None:
        """Return configured R2/S3 access key ID when set, else None."""
        return self._extract_secret(self.s3_access_key_id)

    @property
    def effective_s3_secret_access_key(self) -> str | None:
        """Return configured R2/S3 secret access key when set, else None."""
        return self._extract_secret(self.s3_secret_access_key)

    @property
    def effective_gemini_api_key(self) -> str | None:
        """Return raw Gemini API key string when configured, else None."""
        return self._extract_secret(self.gemini_api_key)

    @property
    def effective_groq_api_key(self) -> str | None:
        """Return raw Groq API key string when configured, else None."""
        return self._extract_secret(self.groq_api_key)

    @property
    def effective_cloudflare_api_token(self) -> str | None:
        """Return raw Cloudflare API token string when configured, else None."""
        return self._extract_secret(self.cloudflare_api_token)

    @property
    def effective_cloudflare_account_id(self) -> str | None:
        """Return raw Cloudflare account ID string when configured, else None."""
        return self._extract_secret(self.cloudflare_account_id)

    @property
    def effective_assemblyai_api_key(self) -> str | None:
        """Return raw AssemblyAI API key string when configured, else None."""
        return self._extract_secret(self.assemblyai_api_key)

    @property
    def effective_stt_poll_interval_seconds(self) -> float:
        """Return polling interval for the active speech-to-text provider."""
        if self.stt_provider == STTProvider.ASSEMBLYAI:
            return self.assemblyai_poll_interval_seconds
        return self.aws_transcribe_poll_interval_seconds

    @property
    def effective_stt_timeout_seconds(self) -> int:
        """Return job timeout in seconds for the active speech-to-text provider."""
        if self.stt_provider == STTProvider.ASSEMBLYAI:
            return self.assemblyai_timeout_seconds
        return self.aws_transcribe_timeout_seconds

    @property
    def effective_transcribe_bucket(self) -> str | None:
        """Return configured S3 bucket for Amazon Transcribe staging."""
        bucket = (self.aws_transcribe_s3_bucket or self.s3_bucket_name or "").strip()
        return bucket or None

    @property
    def effective_auth_jwt_secret(self) -> str:
        """Return configured signing secret; require explicit 32+ char secret in production."""
        if self.auth_jwt_secret is not None:
            secret = self.auth_jwt_secret.get_secret_value().strip()
            if len(secret) >= 32 or not self.is_production:
                if secret:
                    return secret
        if self.is_production:
            from app.core.exceptions import AppError

            raise AppError(
                "Production authentication requires AUTH_JWT_SECRET (>= 32 characters).",
                code="auth_configuration_error",
                status_code=503,
            )
        if self._ephemeral_dev_auth_secret is None:
            object.__setattr__(
                self, "_ephemeral_dev_auth_secret", secrets.token_urlsafe(48)
            )
        return self._ephemeral_dev_auth_secret

    @property
    def effective_auth_token_pepper(self) -> str:
        """Return dedicated HMAC pepper for stored tokens, or derive from JWT secret."""
        if self.auth_token_pepper is not None:
            pepper = self.auth_token_pepper.get_secret_value().strip()
            if pepper:
                return pepper
        return self.effective_auth_jwt_secret

    @property
    def effective_auth_cookie_secure(self) -> bool:
        """Use Secure cookies in production or when explicitly enabled."""
        if self.auth_cookie_secure is not None:
            return self.auth_cookie_secure
        return self.is_production

    @property
    def effective_require_email_verification(self) -> bool:
        """Require email verification in prod/tests or when SMTP is configured; skip in local dev without SMTP."""
        if self.auth_require_email_verification is not None:
            return self.auth_require_email_verification
        if self.is_production or self.app_env == AppEnvironment.TEST:
            return True
        return self.email_provider == EmailProvider.SMTP

    @property
    def effective_smtp_password(self) -> str | None:
        """Return SMTP password when configured, else None."""
        if self.smtp_password is None:
            return None
        val = self.smtp_password.get_secret_value().strip()
        return val or None

    @field_validator(
        "local_storage_dir",
        "processing_storage_dir",
        "sqlite_db_path",
        mode="before",
    )
    @classmethod
    def resolve_backend_relative_path(cls, value: str | Path) -> Path:
        """Resolve relative data paths against the backend directory."""
        path = Path(value)
        if not path.is_absolute():
            return (BACKEND_DIR / path).resolve()
        return path.resolve()

    @field_validator("allowed_video_extensions")
    @classmethod
    def normalize_extensions(cls, value: list[str]) -> list[str]:
        """Ensure extensions are lowercase and start with a dot."""
        normalized: list[str] = []
        for ext in value:
            cleaned = ext.strip().lower()
            if not cleaned:
                continue
            if not cleaned.startswith("."):
                cleaned = f".{cleaned}"
            if cleaned not in normalized:
                normalized.append(cleaned)
        if not normalized:
            raise ValueError("ALLOWED_VIDEO_EXTENSIONS must contain at least one extension.")
        return normalized

    @property
    def effective_max_upload_bytes(self) -> int:
        """Return effective maximum allowed upload size in bytes."""
        if self.max_upload_size_bytes is not None:
            return self.max_upload_size_bytes
        return self.max_upload_size_mb * 1024 * 1024

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Normalize and validate standard Python logging level names."""
        normalized = value.strip().upper()
        valid_levels = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in valid_levels:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(valid_levels)}")
        return normalized

    @field_validator("auth_cookie_samesite", mode="before")
    @classmethod
    def validate_auth_cookie_samesite(cls, value: object) -> str:
        """Normalize and validate SameSite policy for authentication cookies."""
        normalized = str(value or "lax").strip().lower()
        if normalized not in {"lax", "strict", "none"}:
            raise ValueError("AUTH_COOKIE_SAMESITE must be 'lax', 'strict', or 'none'.")
        return normalized

    @model_validator(mode="after")
    def validate_environment_constraints(self) -> "Settings":
        """Enforce safe production configuration boundaries."""
        if self.auth_cookie_samesite == "none" and not self.effective_auth_cookie_secure:
            raise ValueError(
                "AUTH_COOKIE_SAMESITE='none' requires AUTH_COOKIE_SECURE=true (HTTPS)."
            )
        if self.local_storage_dir.resolve() == self.processing_storage_dir.resolve():
            raise ValueError(
                "LOCAL_STORAGE_DIR and PROCESSING_STORAGE_DIR must be distinct directories."
            )
        if self.app_env == AppEnvironment.PRODUCTION:
            if not self.cors_origins or "*" in self.cors_origins:
                raise ValueError(
                    "Production environment requires explicit CORS_ORIGINS without '*'."
                )
            if self.storage_backend == StorageBackend.R2 and (
                not self.s3_endpoint_url or not self.s3_bucket_name
            ):
                raise ValueError(
                    "Production Cloudflare R2 storage requires S3_ENDPOINT_URL and S3_BUCKET_NAME."
                )
            if self.repository_backend == RepositoryBackend.SQLITE:
                raise ValueError(
                    "Production environment cannot use SQLite; configure PostgreSQL or DynamoDB."
                )
            if (
                self.repository_backend == RepositoryBackend.POSTGRESQL
                and not self.effective_database_url
            ):
                raise ValueError(
                    "Production PostgreSQL backend requires DATABASE_URL."
                )
        return self

    @property
    def is_production(self) -> bool:
        """Return True when running in production mode."""
        return self.app_env == AppEnvironment.PRODUCTION


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance for the current process."""
    return Settings()
