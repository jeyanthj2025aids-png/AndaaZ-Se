"""Application authentication service: Argon2id, verification, recovery, and sessions."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi import status

from app.adapters.email.base import EmailAdapter
from app.adapters.repository.base import VideoRepository
from app.core.config import Settings
from app.core.exceptions import AppError, DuplicateRecordError
from app.core.logging import get_logger
from app.core.security import (
    PersistentRateLimiter,
    SlidingWindowRateLimiter,
    create_access_token,
    decode_access_token,
    generate_opaque_token,
    hash_password,
    hash_rate_limit_identifier,
    hash_token,
    verify_password,
)
from app.schemas.auth import (
    AuthActionResponse,
    AuthenticatedUser,
    AuthSessionRecord,
    AuthSessionResponse,
    AuthTokenPurpose,
    AuthTokenRecord,
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    UserPublic,
    UserRecord,
)

logger = get_logger(__name__)

# Pre-computed Argon2id dummy hash to equalize timing when login email does not exist.
_TIMING_EQUALIZER_HASH = hash_password("AndaazSeDummyTimingEqualizer!2026")


class AuthService:
    """Orchestrates registration, Argon2id login, email verification, recovery, and sessions."""

    def __init__(
        self,
        *,
        repository: VideoRepository,
        email_adapter: EmailAdapter,
        settings: Settings,
        rate_limiter: PersistentRateLimiter | SlidingWindowRateLimiter | None = None,
    ) -> None:
        self.repository = repository
        self.email_adapter = email_adapter
        self.settings = settings
        self.rate_limiter = rate_limiter or SlidingWindowRateLimiter(
            max_attempts=settings.auth_login_max_attempts,
            window_seconds=settings.auth_login_window_seconds,
        )

    def _rate_key(self, namespace: str, *identifiers: str) -> str:
        pepper = self.settings.effective_auth_token_pepper
        hashed_parts = [
            hash_rate_limit_identifier(part, pepper=pepper) for part in identifiers
        ]
        return f"{namespace}:{':'.join(hashed_parts)}"

    @staticmethod
    def _rate_limit_error(message: str, retry_after_seconds: int) -> AppError:
        retry = max(1, int(retry_after_seconds or 1))
        return AppError(
            message,
            code="rate_limit_exceeded",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            details={"retry_after_seconds": retry},
            headers={"Retry-After": str(retry)},
        )

    @staticmethod
    def _to_public(user: UserRecord, *, provider: str = "local") -> UserPublic:
        return UserPublic(
            user_id=user.user_id,
            full_name=user.full_name,
            email=user.email,
            email_verified=user.email_verified,
            provider=provider,
            created_at=user.created_at,
        )

    def _build_frontend_link(self, hash_path: str, raw_token: str) -> str:
        base = self.settings.frontend_base_url.rstrip("/")
        return f"{base}/#/{hash_path}?token={raw_token}"

    def _issue_action_token(
        self, *, user_id: str, purpose: AuthTokenPurpose, ttl_minutes: int
    ) -> str:
        now = datetime.now(timezone.utc)
        raw_token = generate_opaque_token(32)
        digest = hash_token(raw_token, self.settings.effective_auth_token_pepper)
        record = AuthTokenRecord(
            token_id=str(uuid.uuid4()),
            user_id=user_id,
            token_hash=digest,
            purpose=purpose,
            expires_at=now + timedelta(minutes=ttl_minutes),
            consumed_at=None,
            created_at=now,
        )
        self.repository.create_auth_token(record)
        return raw_token

    def register(
        self, payload: RegisterRequest, *, client_ip: str | None = None
    ) -> RegisterResponse:
        """Create a new local user with Argon2id hash and dispatch verification email if configured."""
        reg_key = self._rate_key("register:ip", client_ip or "unknown")
        allowed, retry_after = self.rate_limiter.consume(
            reg_key,
            max_attempts=self.settings.auth_register_max_attempts,
            window_seconds=self.settings.auth_register_window_seconds,
        )
        if not allowed:
            raise self._rate_limit_error(
                "Too many registration attempts. Please wait briefly and try again.",
                retry_after,
            )

        existing = self.repository.get_user_by_email(payload.email)
        if existing is not None:
            raise AppError(
                "An account with this email address already exists.",
                code="email_already_registered",
                status_code=status.HTTP_409_CONFLICT,
            )

        now = datetime.now(timezone.utc)
        user = UserRecord(
            user_id=str(uuid.uuid4()),
            full_name=payload.full_name,
            email=payload.email,
            password_hash=hash_password(payload.password),
            email_verified=False,
            email_verified_at=None,
            is_active=True,
            failed_login_attempts=0,
            locked_until=None,
            created_at=now,
            updated_at=now,
        )
        try:
            self.repository.create_user(user, provider="local")
        except DuplicateRecordError as exc:
            raise AppError(
                "An account with this email address already exists.",
                code="email_already_registered",
                status_code=status.HTTP_409_CONFLICT,
            ) from exc

        if not self.settings.effective_require_email_verification:
            logger.info(
                "Registered user_id=%s in local development mode (email verification disabled without SMTP)",
                user.user_id,
            )
            return RegisterResponse(
                user=self._to_public(user, provider="local"),
                verification_required=False,
                verification_email_sent=False,
                email_delivery_status="not_required_in_dev",
                message="Account created. You can sign in right away with your email and password.",
            )

        raw_token = self._issue_action_token(
            user_id=user.user_id,
            purpose=AuthTokenPurpose.VERIFY_EMAIL,
            ttl_minutes=self.settings.auth_email_verification_ttl_minutes,
        )

        if not self.email_adapter.is_configured():
            config_note = self.email_adapter.configuration_error() or (
                "Email provider is not configured."
            )
            logger.info(
                "Registered unverified user_id=%s without sending email (email provider unconfigured)",
                user.user_id,
            )
            return RegisterResponse(
                user=self._to_public(user, provider="local"),
                verification_email_sent=False,
                email_delivery_status="provider_not_configured",
                message=(
                    "Account created, but verification email was not sent. "
                    f"{config_note}"
                ),
            )

        verification_url = self._build_frontend_link("verify-email", raw_token)
        self.email_adapter.send_verification_email(
            recipient_email=user.email,
            full_name=user.full_name,
            verification_url=verification_url,
            expires_minutes=self.settings.auth_email_verification_ttl_minutes,
        )
        logger.info("Registered user_id=%s and sent verification email", user.user_id)
        return RegisterResponse(
            user=self._to_public(user, provider="local"),
            verification_email_sent=True,
            email_delivery_status="sent",
            message=(
                "Account created. Please check your inbox and verify your email address "
                "before signing in."
            ),
        )

    def _mint_session_bundle(
        self,
        *,
        user: UserRecord,
        provider: str,
        remember_me: bool,
        client_ip: str | None,
        user_agent: str | None,
    ) -> tuple[AuthSessionResponse, str, str, str, int]:
        now = datetime.now(timezone.utc)
        refresh_days = (
            self.settings.auth_remember_me_ttl_days
            if remember_me
            else self.settings.auth_refresh_token_ttl_days
        )
        refresh_ttl_seconds = refresh_days * 24 * 60 * 60
        raw_refresh = generate_opaque_token(32)
        refresh_hash = hash_token(raw_refresh, self.settings.effective_auth_token_pepper)

        session_id = str(uuid.uuid4())
        session = AuthSessionRecord(
            session_id=session_id,
            user_id=user.user_id,
            refresh_token_hash=refresh_hash,
            remember_me=remember_me,
            user_agent=(user_agent or "")[:255] or None,
            ip_address=(client_ip or "")[:64] or None,
            expires_at=now + timedelta(seconds=refresh_ttl_seconds),
            revoked_at=None,
            created_at=now,
            last_used_at=now,
        )
        self.repository.create_auth_session(session)

        access_token = create_access_token(
            user_id=user.user_id,
            session_id=session_id,
            email=user.email,
            email_verified=user.email_verified,
            provider=provider,
            secret=self.settings.effective_auth_jwt_secret,
            ttl_minutes=self.settings.auth_access_token_ttl_minutes,
            now=now,
        )
        csrf_token = generate_opaque_token(24)

        response_body = AuthSessionResponse(
            user=self._to_public(user, provider=provider),
            access_token_expires_in_seconds=self.settings.auth_access_token_ttl_minutes * 60,
            csrf_token=csrf_token,
            message="Signed in successfully.",
        )
        return response_body, access_token, raw_refresh, csrf_token, refresh_ttl_seconds

    def login(
        self,
        payload: LoginRequest,
        *,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[AuthSessionResponse, str, str, str, int]:
        """Authenticate email + password with rate limiting, lockout protection, and verified check."""
        ip_key = self._rate_key("login:ip", client_ip or "unknown")
        email_key = self._rate_key("login:email", payload.email)

        if self.rate_limiter.is_limited(ip_key):
            raise self._rate_limit_error(
                "Too many failed sign-in attempts. Please wait briefly and try again.",
                self.rate_limiter.retry_after(ip_key),
            )
        if self.rate_limiter.is_limited(email_key):
            raise self._rate_limit_error(
                "Too many failed sign-in attempts. Please wait briefly and try again.",
                self.rate_limiter.retry_after(email_key),
            )

        now = datetime.now(timezone.utc)
        user = self.repository.get_user_by_email(payload.email)

        if user is not None and user.locked_until and user.locked_until > now:
            self.rate_limiter.record_failure(ip_key)
            lock_remaining = max(1, int((user.locked_until - now).total_seconds()))
            raise self._rate_limit_error(
                "Too many failed sign-in attempts. Please wait briefly and try again.",
                lock_remaining,
            )

        if user is None:
            verify_password(_TIMING_EQUALIZER_HASH, payload.password)
            self.rate_limiter.record_failure(ip_key)
            self.rate_limiter.record_failure(email_key)
            raise AppError(
                "Invalid email address or password.",
                code="invalid_credentials",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        valid_pwd, needs_rehash = verify_password(user.password_hash, payload.password)
        if not valid_pwd or not user.is_active:
            self.rate_limiter.record_failure(ip_key)
            self.rate_limiter.record_failure(email_key)
            next_attempts = user.failed_login_attempts + 1
            locked_until = None
            if next_attempts >= self.settings.auth_login_max_attempts:
                locked_until = now + timedelta(
                    seconds=self.settings.auth_login_lockout_seconds
                )
            self.repository.record_failed_login(
                user.user_id,
                attempts=next_attempts,
                locked_until=locked_until,
                updated_at=now,
            )
            raise AppError(
                "Invalid email address or password.",
                code="invalid_credentials",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.email_verified and self.settings.effective_require_email_verification:
            raise AppError(
                "Please verify your email address before signing in.",
                code="email_not_verified",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        new_hash = hash_password(payload.password) if needs_rehash else None
        self.repository.reset_login_failures(
            user.user_id, updated_at=now, new_password_hash=new_hash
        )
        self.rate_limiter.reset(ip_key)
        self.rate_limiter.reset(email_key)

        provider = self.repository.get_primary_provider_for_user(user.user_id)
        logger.info("Authenticated session started for user_id=%s", user.user_id)
        return self._mint_session_bundle(
            user=user,
            provider=provider,
            remember_me=payload.remember_me,
            client_ip=client_ip,
            user_agent=user_agent,
        )

    def verify_email(self, raw_token: str) -> AuthActionResponse:
        """Validate and consume a single-use email verification token."""
        now = datetime.now(timezone.utc)
        digest = hash_token(raw_token.strip(), self.settings.effective_auth_token_pepper)
        record = self.repository.get_auth_token_by_hash(
            digest, AuthTokenPurpose.VERIFY_EMAIL
        )
        if (
            record is None
            or record.consumed_at is not None
            or record.expires_at <= now
        ):
            raise AppError(
                "Verification link is invalid or has expired.",
                code="invalid_or_expired_token",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        consumed = self.repository.consume_auth_token(record.token_id, consumed_at=now)
        if not consumed:
            raise AppError(
                "Verification link has already been used.",
                code="invalid_or_expired_token",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        updated_user = self.repository.mark_user_verified(
            record.user_id, verified_at=now
        )
        if updated_user is None:
            raise AppError(
                "Associated account could not be found.",
                code="user_not_found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        logger.info("Verified email for user_id=%s", record.user_id)
        return AuthActionResponse(
            status="verified",
            message="Your email ownership is verified. You can now sign in.",
        )

    def resend_verification(
        self, email: str, *, client_ip: str | None = None
    ) -> AuthActionResponse:
        """Re-issue email verification link if unverified, without enumerating emails."""
        rate_key = self._rate_key("resend", client_ip or "unknown", email)
        allowed, retry_after = self.rate_limiter.consume(rate_key)
        if not allowed:
            raise self._rate_limit_error(
                "Too many verification email requests. Please wait briefly and try again.",
                retry_after,
            )

        err = self.email_adapter.configuration_error()
        if err:
            raise AppError(
                err,
                code="email_provider_not_configured",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        user = self.repository.get_user_by_email(email)
        if user is not None and user.is_active and not user.email_verified:
            raw_token = self._issue_action_token(
                user_id=user.user_id,
                purpose=AuthTokenPurpose.VERIFY_EMAIL,
                ttl_minutes=self.settings.auth_email_verification_ttl_minutes,
            )
            verification_url = self._build_frontend_link("verify-email", raw_token)
            self.email_adapter.send_verification_email(
                recipient_email=user.email,
                full_name=user.full_name,
                verification_url=verification_url,
                expires_minutes=self.settings.auth_email_verification_ttl_minutes,
            )

        return AuthActionResponse(
            status="accepted",
            email_sent=True,
            email_delivery_status="sent_if_applicable",
            message=(
                "If an unverified account exists for that email address, a fresh "
                "verification link has been sent."
            ),
        )

    def forgot_password(
        self, email: str, *, client_ip: str | None = None
    ) -> AuthActionResponse:
        """Issue single-use password reset link without revealing account existence."""
        rate_key = self._rate_key("forgot", client_ip or "unknown", email)
        allowed, retry_after = self.rate_limiter.consume(rate_key)
        if not allowed:
            raise self._rate_limit_error(
                "Too many password reset requests. Please wait briefly and try again.",
                retry_after,
            )

        err = self.email_adapter.configuration_error()
        if err:
            raise AppError(
                err,
                code="email_provider_not_configured",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        user = self.repository.get_user_by_email(email)
        if user is not None and user.is_active:
            raw_token = self._issue_action_token(
                user_id=user.user_id,
                purpose=AuthTokenPurpose.PASSWORD_RESET,
                ttl_minutes=self.settings.auth_password_reset_ttl_minutes,
            )
            reset_url = self._build_frontend_link("reset-password", raw_token)
            self.email_adapter.send_password_reset_email(
                recipient_email=user.email,
                full_name=user.full_name,
                reset_url=reset_url,
                expires_minutes=self.settings.auth_password_reset_ttl_minutes,
            )

        return AuthActionResponse(
            status="accepted",
            email_sent=True,
            email_delivery_status="sent_if_applicable",
            message=(
                "If an Andaaz Se account matches that email address, password reset "
                "instructions have been sent."
            ),
        )

    def reset_password(self, payload: ResetPasswordRequest) -> AuthActionResponse:
        """Validate single-use reset token, update Argon2id password, and revoke all sessions."""
        now = datetime.now(timezone.utc)
        digest = hash_token(
            payload.token.strip(), self.settings.effective_auth_token_pepper
        )
        record = self.repository.get_auth_token_by_hash(
            digest, AuthTokenPurpose.PASSWORD_RESET
        )
        if (
            record is None
            or record.consumed_at is not None
            or record.expires_at <= now
        ):
            raise AppError(
                "Password reset link is invalid or has expired.",
                code="invalid_or_expired_token",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        consumed = self.repository.consume_auth_token(record.token_id, consumed_at=now)
        if not consumed:
            raise AppError(
                "Password reset link has already been used.",
                code="invalid_or_expired_token",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        new_hash = hash_password(payload.new_password)
        self.repository.update_user_password(
            record.user_id, password_hash=new_hash, updated_at=now
        )
        self.repository.revoke_all_user_sessions(record.user_id, revoked_at=now)
        logger.info(
            "Password reset completed and sessions revoked for user_id=%s",
            record.user_id,
        )
        return AuthActionResponse(
            status="password_reset",
            message="Your password has been updated. Please sign in again.",
        )

    def refresh_session(
        self, raw_refresh_token: str
    ) -> tuple[AuthSessionResponse, str, str, str, int]:
        """Validate and rotate an active refresh token cleanly."""
        if not raw_refresh_token:
            raise AppError(
                "Authentication session is missing.",
                code="unauthorized",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        now = datetime.now(timezone.utc)
        current_hash = hash_token(
            raw_refresh_token, self.settings.effective_auth_token_pepper
        )
        session = self.repository.get_auth_session_by_refresh_hash(current_hash)
        if session is None:
            raise AppError(
                "Authentication session is invalid.",
                code="invalid_session",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if session.revoked_at is not None:
            # Refresh token replay/reuse after revocation -> revoke all sessions for safety
            self.repository.revoke_all_user_sessions(session.user_id, revoked_at=now)
            raise AppError(
                "Authentication session has been revoked. Please sign in again.",
                code="session_revoked",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if session.expires_at <= now:
            self.repository.revoke_auth_session(session.session_id, revoked_at=now)
            raise AppError(
                "Authentication session has expired. Please sign in again.",
                code="session_expired",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        user = self.repository.get_user_by_id(session.user_id)
        if user is None or not user.is_active:
            self.repository.revoke_auth_session(session.session_id, revoked_at=now)
            raise AppError(
                "Account is unavailable.",
                code="unauthorized",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        if not user.email_verified and self.settings.effective_require_email_verification:
            raise AppError(
                "Please verify your email address before continuing.",
                code="email_not_verified",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        refresh_days = (
            self.settings.auth_remember_me_ttl_days
            if session.remember_me
            else self.settings.auth_refresh_token_ttl_days
        )
        refresh_ttl_seconds = refresh_days * 24 * 60 * 60
        new_raw_refresh = generate_opaque_token(32)
        new_refresh_hash = hash_token(
            new_raw_refresh, self.settings.effective_auth_token_pepper
        )

        rotated = self.repository.rotate_auth_session(
            session.session_id,
            expected_refresh_hash=current_hash,
            new_refresh_hash=new_refresh_hash,
            new_expires_at=now + timedelta(seconds=refresh_ttl_seconds),
            last_used_at=now,
        )
        if not rotated:
            raise AppError(
                "Authentication session could not be refreshed.",
                code="invalid_session",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        provider = self.repository.get_primary_provider_for_user(user.user_id)
        access_token = create_access_token(
            user_id=user.user_id,
            session_id=session.session_id,
            email=user.email,
            email_verified=user.email_verified,
            provider=provider,
            secret=self.settings.effective_auth_jwt_secret,
            ttl_minutes=self.settings.auth_access_token_ttl_minutes,
            now=now,
        )
        csrf_token = generate_opaque_token(24)

        return (
            AuthSessionResponse(
                user=self._to_public(user, provider=provider),
                access_token_expires_in_seconds=self.settings.auth_access_token_ttl_minutes
                * 60,
                csrf_token=csrf_token,
                message="Session refreshed.",
            ),
            access_token,
            new_raw_refresh,
            csrf_token,
            refresh_ttl_seconds,
        )

    def logout(self, *, session_id: str | None = None, raw_refresh_token: str | None = None) -> AuthActionResponse:
        """Revoke the current server-side session."""
        now = datetime.now(timezone.utc)
        if session_id:
            self.repository.revoke_auth_session(session_id, revoked_at=now)
        elif raw_refresh_token:
            digest = hash_token(
                raw_refresh_token, self.settings.effective_auth_token_pepper
            )
            session = self.repository.get_auth_session_by_refresh_hash(digest)
            if session is not None:
                self.repository.revoke_auth_session(session.session_id, revoked_at=now)
        return AuthActionResponse(status="logged_out", message="Signed out successfully.")

    def authenticate_access_token(
        self, raw_access_token: str, *, require_verified: bool = True
    ) -> AuthenticatedUser:
        """Validate JWT signature, active server-side session, and verification status."""
        claims = decode_access_token(
            raw_access_token, secret=self.settings.effective_auth_jwt_secret
        )
        session_id = str(claims["sid"])
        user_id = str(claims["sub"])

        now = datetime.now(timezone.utc)
        session = self.repository.get_auth_session_by_id(session_id)
        if (
            session is None
            or session.user_id != user_id
            or session.revoked_at is not None
            or session.expires_at <= now
        ):
            raise AppError(
                "Authentication session is expired or revoked. Please sign in again.",
                code="session_invalid",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        user = self.repository.get_user_by_id(user_id)
        if user is None or not user.is_active:
            raise AppError(
                "Account is unavailable.",
                code="unauthorized",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        if (
            require_verified
            and not user.email_verified
            and self.settings.effective_require_email_verification
        ):
            raise AppError(
                "Please verify your email address before accessing this resource.",
                code="email_not_verified",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        provider = self.repository.get_primary_provider_for_user(user.user_id)
        return AuthenticatedUser(
            user_id=user.user_id,
            session_id=session.session_id,
            full_name=user.full_name,
            email=user.email,
            email_verified=user.email_verified,
            provider=provider,
            created_at=user.created_at,
        )
