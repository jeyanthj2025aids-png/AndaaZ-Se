"""Pydantic schemas for multi-user authentication, sessions, and verification flows."""

from datetime import datetime
from enum import Enum
import re

from pydantic import BaseModel, Field, field_validator, model_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(value: str) -> str:
    cleaned = (value or "").strip().lower()
    if not cleaned or len(cleaned) > 254 or not _EMAIL_RE.match(cleaned):
        raise ValueError("Enter a valid email address.")
    return cleaned


def validate_app_password_strength(password: str) -> str:
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    if len(password) > 128:
        raise ValueError("Password must not exceed 128 characters.")
    if not any(ch.isalpha() for ch in password) or not any(
        ch.isdigit() for ch in password
    ):
        raise ValueError("Password must include both letters and numbers.")
    return password


class AuthTokenPurpose(str, Enum):
    """Supported single-use security token purposes."""

    VERIFY_EMAIL = "verify_email"
    PASSWORD_RESET = "password_reset"


class UserRecord(BaseModel):
    """Internal persisted user model (never returned directly from API routes)."""

    user_id: str
    full_name: str
    email: str
    password_hash: str | None = None
    email_verified: bool = False
    email_verified_at: datetime | None = None
    is_active: bool = True
    failed_login_attempts: int = 0
    locked_until: datetime | None = None
    created_at: datetime
    updated_at: datetime


class UserPublic(BaseModel):
    """Safe user profile serialized to authenticated clients."""

    user_id: str
    full_name: str
    email: str
    email_verified: bool
    provider: str = "local"
    created_at: datetime


class AuthenticatedUser(BaseModel):
    """Canonical identity injected into protected FastAPI routes."""

    user_id: str
    session_id: str
    full_name: str
    email: str
    email_verified: bool
    provider: str = "local"
    created_at: datetime


class AuthSessionRecord(BaseModel):
    """Server-side persisted refresh session."""

    session_id: str
    user_id: str
    refresh_token_hash: str
    remember_me: bool = False
    user_agent: str | None = None
    ip_address: str | None = None
    expires_at: datetime
    revoked_at: datetime | None = None
    created_at: datetime
    last_used_at: datetime


class AuthTokenRecord(BaseModel):
    """Persisted hashed single-use email verification or password reset token."""

    token_id: str
    user_id: str
    token_hash: str
    purpose: AuthTokenPurpose
    expires_at: datetime
    consumed_at: datetime | None = None
    created_at: datetime


class RegisterRequest(BaseModel):
    """Request body for POST /api/auth/register."""

    full_name: str = Field(min_length=2, max_length=120)
    email: str
    password: str
    confirm_password: str

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return normalize_email(value)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_app_password_strength(value)

    @model_validator(mode="after")
    def passwords_must_match(self) -> "RegisterRequest":
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class LoginRequest(BaseModel):
    """Request body for POST /api/auth/login."""

    email: str
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return normalize_email(value)


class VerifyEmailRequest(BaseModel):
    """Request body for POST /api/auth/verify-email."""

    token: str = Field(min_length=16, max_length=512)


class EmailOnlyRequest(BaseModel):
    """Request body for resend-verification and forgot-password."""

    email: str

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return normalize_email(value)


class ResetPasswordRequest(BaseModel):
    """Request body for POST /api/auth/reset-password."""

    token: str = Field(min_length=16, max_length=512)
    new_password: str
    confirm_password: str

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return validate_app_password_strength(value)

    @model_validator(mode="after")
    def passwords_must_match(self) -> "ResetPasswordRequest":
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class RegisterResponse(BaseModel):
    """Response returned by POST /api/auth/register."""

    user: UserPublic
    verification_required: bool = True
    verification_email_sent: bool
    email_delivery_status: str
    message: str


class AuthSessionResponse(BaseModel):
    """Response returned by login and token refresh."""

    user: UserPublic
    access_token_expires_in_seconds: int
    csrf_token: str
    message: str


class AuthActionResponse(BaseModel):
    """Generic response for verification, recovery, and logout actions."""

    status: str
    message: str
    email_sent: bool | None = None
    email_delivery_status: str | None = None
