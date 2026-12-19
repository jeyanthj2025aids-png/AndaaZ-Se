"""Provider-agnostic identity resolution abstraction for future Firebase Auth compatibility."""

from datetime import datetime, timezone
from typing import Protocol
import uuid

from pydantic import BaseModel

from app.adapters.repository.base import VideoRepository
from app.core.exceptions import AppError
from app.schemas.auth import AuthenticatedUser, UserRecord


class ExternalIdentityClaims(BaseModel):
    """Normalized claims produced by any authentication provider (local JWT, Firebase, etc.)."""

    provider: str
    provider_subject: str
    email: str
    email_verified: bool
    full_name: str = "Andaaz Se Chef"


class IdentityVerifier(Protocol):
    """Pluggable verifier mapping raw credentials/tokens to canonical ExternalIdentityClaims."""

    provider_name: str

    def verify_bearer_token(self, raw_token: str) -> ExternalIdentityClaims:
        """Verify provider token and return normalized identity claims."""
        ...


def resolve_or_link_canonical_user(
    repository: VideoRepository,
    claims: ExternalIdentityClaims,
) -> AuthenticatedUser:
    """Map an external provider UID (e.g., Firebase UID) to an internal canonical users.id."""
    user = repository.get_user_by_identity(claims.provider, claims.provider_subject)
    now = datetime.now(timezone.utc)

    if user is None:
        existing_by_email = repository.get_user_by_email(claims.email)
        if existing_by_email is not None:
            if not claims.email_verified:
                raise AppError(
                    "External identity email must be verified before linking to an existing account.",
                    code="email_not_verified",
                    status_code=403,
                )
            repository.link_auth_identity(
                user_id=existing_by_email.user_id,
                provider=claims.provider,
                provider_subject=claims.provider_subject,
                created_at=now,
            )
            user = existing_by_email
        else:
            new_user = UserRecord(
                user_id=str(uuid.uuid4()),
                full_name=claims.full_name.strip() or "Andaaz Se Chef",
                email=claims.email.strip().lower(),
                password_hash=None,
                email_verified=claims.email_verified,
                email_verified_at=now if claims.email_verified else None,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            user = repository.create_user(
                new_user,
                provider=claims.provider,
                provider_subject=claims.provider_subject,
            )

    if not user.is_active:
        raise AppError("Account is unavailable.", code="unauthorized", status_code=401)

    return AuthenticatedUser(
        user_id=user.user_id,
        session_id=f"{claims.provider}:{claims.provider_subject}",
        full_name=user.full_name,
        email=user.email,
        email_verified=user.email_verified,
        provider=claims.provider,
        created_at=user.created_at,
    )
