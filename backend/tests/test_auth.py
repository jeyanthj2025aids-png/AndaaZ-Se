"""Comprehensive tests for Phase 5 backend authentication, cookies, CSRF, and recovery."""

from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import pytest

from app.adapters.repository import SQLiteVideoRepository
from app.api.dependencies import (
    ACCESS_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    get_email_adapter,
)
from app.core.config import AppEnvironment, EmailProvider, Settings
from app.core.logging import CredentialRedactingFilter
from app.core.security import create_access_token, hash_token
from app.main import create_app
from app.schemas.auth import AuthTokenPurpose


class CaptureEmailAdapter:
    """In-memory EmailAdapter capturing verification/reset URLs for tests."""

    provider_name = "test_capture"

    def __init__(self, *, configured: bool = True) -> None:
        self._configured = configured
        self.verification_emails: list[dict] = []
        self.reset_emails: list[dict] = []

    def is_configured(self) -> bool:
        return self._configured

    def configuration_error(self) -> str | None:
        if self._configured:
            return None
        return "Transactional email provider is not configured in test."

    def send_verification_email(
        self,
        *,
        recipient_email: str,
        full_name: str,
        verification_url: str,
        expires_minutes: int,
    ) -> None:
        self.verification_emails.append(
            {
                "recipient_email": recipient_email,
                "full_name": full_name,
                "verification_url": verification_url,
                "expires_minutes": expires_minutes,
            }
        )

    def send_password_reset_email(
        self,
        *,
        recipient_email: str,
        full_name: str,
        reset_url: str,
        expires_minutes: int,
    ) -> None:
        self.reset_emails.append(
            {
                "recipient_email": recipient_email,
                "full_name": full_name,
                "reset_url": reset_url,
                "expires_minutes": expires_minutes,
            }
        )


def _extract_token_from_url(url: str) -> str:
    fragment = urlparse(url).fragment
    _, _, query = fragment.partition("?")
    return parse_qs(query)["token"][0]


def _build_auth_app(
    tmp_path: Path,
    *,
    email_adapter: CaptureEmailAdapter | None = None,
    max_login_attempts: int = 5,
    access_ttl_minutes: int = 15,
):
    settings = Settings(
        app_env=AppEnvironment.TEST,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=tmp_path / "auth_test.db",
        auth_jwt_secret="test-jwt-secret-at-least-32-chars-long!!",
        auth_token_pepper="test-pepper-secret-at-least-32-chars-long",
        auth_login_max_attempts=max_login_attempts,
        auth_access_token_ttl_minutes=access_ttl_minutes,
        email_provider=EmailProvider.NONE,
    )
    app = create_app(settings)
    if email_adapter is not None:
        app.dependency_overrides[get_email_adapter] = lambda: email_adapter
    repo = SQLiteVideoRepository(settings.sqlite_db_path)
    repo.initialize()
    return app, settings, repo


def test_registration_argon2id_duplicate_and_unconfigured_email_reporting(
    tmp_path: Path,
) -> None:
    app, settings, repo = _build_auth_app(tmp_path)  # Default SMTP unconfigured

    with TestClient(app) as client:
        # Password mismatch fails validation
        bad_res = client.post(
            "/api/auth/register",
            json={
                "full_name": "Ananya Rao",
                "email": "ananya@example.com",
                "password": "StrongPassword123!",
                "confirm_password": "DifferentPassword123!",
            },
        )
        assert bad_res.status_code == 422

        # Register without configured email provider -> creates user cleanly, honestly reports unsent email
        reg_res = client.post(
            "/api/auth/register",
            json={
                "full_name": "Ananya Rao",
                "email": "Ananya@Example.com",
                "password": "StrongPassword123!",
                "confirm_password": "StrongPassword123!",
            },
        )
        assert reg_res.status_code == 201
        body = reg_res.json()
        assert body["user"]["email"] == "ananya@example.com"
        assert body["user"]["email_verified"] is False
        assert "password_hash" not in body["user"]
        assert body["verification_email_sent"] is False
        assert body["email_delivery_status"] == "provider_not_configured"

        # Duplicate email blocked with 409
        dup_res = client.post(
            "/api/auth/register",
            json={
                "full_name": "Ananya Duplicate",
                "email": "ananya@example.com",
                "password": "AnotherPassword123!",
                "confirm_password": "AnotherPassword123!",
            },
        )
        assert dup_res.status_code == 409
        assert dup_res.json()["error"]["code"] == "email_already_registered"

        # Unconfigured resend / forgot-password honestly report 503 configuration required
        resend_res = client.post(
            "/api/auth/resend-verification",
            json={"email": "ananya@example.com"},
        )
        assert resend_res.status_code == 503
        assert resend_res.json()["error"]["code"] == "email_provider_not_configured"

        forgot_res = client.post(
            "/api/auth/forgot-password",
            json={"email": "ananya@example.com"},
        )
        assert forgot_res.status_code == 503
        assert forgot_res.json()["error"]["code"] == "email_provider_not_configured"

    # Verify Argon2id hash persisted (never plaintext)
    stored = repo.get_user_by_email("ananya@example.com")
    assert stored is not None
    assert stored.password_hash is not None
    assert stored.password_hash.startswith("$argon2id$")
    assert "StrongPassword123!" not in stored.password_hash


def test_email_verification_blocks_unverified_login_and_consumes_single_use_token(
    tmp_path: Path,
) -> None:
    email_adapter = CaptureEmailAdapter(configured=True)
    app, settings, repo = _build_auth_app(tmp_path, email_adapter=email_adapter)

    with TestClient(app) as client:
        # Unauthorized /me rejected
        unauth_me = client.get("/api/auth/me")
        assert unauth_me.status_code == 401

        reg_res = client.post(
            "/api/auth/register",
            json={
                "full_name": "Karthik Iyer",
                "email": "karthik@example.com",
                "password": "AtelierPassword99!",
                "confirm_password": "AtelierPassword99!",
            },
        )
        assert reg_res.status_code == 201
        assert reg_res.json()["verification_email_sent"] is True
        assert len(email_adapter.verification_emails) == 1

        first_token = _extract_token_from_url(
            email_adapter.verification_emails[0]["verification_url"]
        )

        # Raw verification token must NOT exist in SQLite; only keyed hash is stored
        with repo._connect() as conn:
            raw_rows = conn.execute(
                "SELECT token_hash FROM auth_tokens WHERE token_hash = ?",
                (first_token,),
            ).fetchall()
            assert raw_rows == []
            expected_digest = hash_token(
                first_token, settings.effective_auth_token_pepper
            )
            hashed_row = conn.execute(
                "SELECT id FROM auth_tokens WHERE token_hash = ?",
                (expected_digest,),
            ).fetchone()
            assert hashed_row is not None

        # Unverified user cannot log in -> 403
        blocked_login = client.post(
            "/api/auth/login",
            json={
                "email": "karthik@example.com",
                "password": "AtelierPassword99!",
            },
        )
        assert blocked_login.status_code == 403
        assert blocked_login.json()["error"]["code"] == "email_not_verified"

        # Resend verification issues new token and invalidates prior unconsumed token
        resend_res = client.post(
            "/api/auth/resend-verification",
            json={"email": "karthik@example.com"},
        )
        assert resend_res.status_code == 200
        assert len(email_adapter.verification_emails) == 2
        second_token = _extract_token_from_url(
            email_adapter.verification_emails[1]["verification_url"]
        )

        stale_verify = client.post(
            "/api/auth/verify-email",
            json={"token": first_token},
        )
        assert stale_verify.status_code == 400
        assert stale_verify.json()["error"]["code"] == "invalid_or_expired_token"

        ok_verify = client.post(
            "/api/auth/verify-email",
            json={"token": second_token},
        )
        assert ok_verify.status_code == 200
        assert ok_verify.json()["status"] == "verified"

        # Single-use: reusing second_token fails cleanly
        reuse_verify = client.post(
            "/api/auth/verify-email",
            json={"token": second_token},
        )
        assert reuse_verify.status_code == 400


def test_login_rate_limiting_cookies_csrf_refresh_expiration_and_logout(
    tmp_path: Path,
) -> None:
    email_adapter = CaptureEmailAdapter(configured=True)
    app, settings, repo = _build_auth_app(
        tmp_path,
        email_adapter=email_adapter,
        max_login_attempts=3,
    )

    with TestClient(app) as client:
        client.post(
            "/api/auth/register",
            json={
                "full_name": "Divya Menon",
                "email": "divya@example.com",
                "password": "CulinaryVault2026!",
                "confirm_password": "CulinaryVault2026!",
            },
        )
        token = _extract_token_from_url(
            email_adapter.verification_emails[0]["verification_url"]
        )
        assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 200

        # Invalid password attempts trigger generic 401 then 429 rate limit
        for _ in range(3):
            bad_login = client.post(
                "/api/auth/login",
                json={"email": "divya@example.com", "password": "WrongPassword1!"},
            )
            assert bad_login.status_code == 401
            assert bad_login.json()["error"]["message"] == "Invalid email address or password."

        limited = client.post(
            "/api/auth/login",
            json={"email": "divya@example.com", "password": "CulinaryVault2026!"},
        )
        assert limited.status_code == 429
        assert limited.json()["error"]["code"] == "rate_limit_exceeded"

    # Fresh app instance (clear in-memory rate limiter + verify DB lockout cleared once window resets)
    app2, settings2, repo2 = _build_auth_app(tmp_path, email_adapter=email_adapter)
    user = repo2.get_user_by_email("divya@example.com")
    assert user is not None
    repo2.reset_login_failures(user.user_id, updated_at=datetime.now(timezone.utc))

    with TestClient(app2) as client2:
        login_res = client2.post(
            "/api/auth/login",
            json={
                "email": "divya@example.com",
                "password": "CulinaryVault2026!",
                "remember_me": True,
            },
        )
        assert login_res.status_code == 200
        csrf_token = login_res.json()["csrf_token"]
        assert ACCESS_COOKIE_NAME in client2.cookies
        assert REFRESH_COOKIE_NAME in client2.cookies
        assert CSRF_COOKIE_NAME in client2.cookies

        me_res = client2.get("/api/auth/me")
        assert me_res.status_code == 200
        assert me_res.json()["email"] == "divya@example.com"
        assert me_res.json()["email_verified"] is True

        # Refresh without CSRF header blocked -> 403
        csrf_fail = client2.post("/api/auth/refresh")
        assert csrf_fail.status_code == 403
        assert csrf_fail.json()["error"]["code"] == "csrf_validation_failed"

        # Capture old refresh cookie before rotating
        old_refresh = client2.cookies.get(REFRESH_COOKIE_NAME)

        # Valid refresh rotates token & issues fresh CSRF token
        refresh_res = client2.post(
            "/api/auth/refresh",
            headers={"X-CSRF-Token": csrf_token},
        )
        assert refresh_res.status_code == 200
        new_csrf = refresh_res.json()["csrf_token"]
        new_access = client2.cookies.get(ACCESS_COOKIE_NAME)
        assert new_csrf != csrf_token

        # Expired access token rejected -> 401
        expired_jwt = create_access_token(
            user_id=user.user_id,
            session_id="any-sid",
            email=user.email,
            email_verified=True,
            provider="local",
            secret=settings2.effective_auth_jwt_secret,
            ttl_minutes=-5,
        )
        expired_res = client2.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {expired_jwt}"},
        )
        assert expired_res.status_code == 401
        assert expired_res.json()["error"]["code"] == "token_expired"

        # Logout revokes session & invalidates prior access token
        logout_res = client2.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": new_csrf},
        )
        assert logout_res.status_code == 200
        assert logout_res.json()["status"] == "logged_out"

        post_logout_me = client2.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {new_access}"},
        )
        assert post_logout_me.status_code == 401

        # Replaying an old/revoked refresh token fails cleanly
        client2.cookies.set(REFRESH_COOKIE_NAME, old_refresh)
        client2.cookies.set(CSRF_COOKIE_NAME, new_csrf)
        replay_res = client2.post(
            "/api/auth/refresh",
            headers={"X-CSRF-Token": new_csrf},
        )
        assert replay_res.status_code == 401


def test_password_recovery_invalidates_existing_sessions_and_expires_tokens(
    tmp_path: Path,
) -> None:
    email_adapter = CaptureEmailAdapter(configured=True)
    app, settings, repo = _build_auth_app(tmp_path, email_adapter=email_adapter)

    with TestClient(app) as client:
        client.post(
            "/api/auth/register",
            json={
                "full_name": "Rohan Verma",
                "email": "rohan@example.com",
                "password": "OldKitchenPass2026!",
                "confirm_password": "OldKitchenPass2026!",
            },
        )
        v_tok = _extract_token_from_url(
            email_adapter.verification_emails[0]["verification_url"]
        )
        assert client.post("/api/auth/verify-email", json={"token": v_tok}).status_code == 200

        login_res = client.post(
            "/api/auth/login",
            json={"email": "rohan@example.com", "password": "OldKitchenPass2026!"},
        )
        assert login_res.status_code == 200
        old_access_cookie = client.cookies.get(ACCESS_COOKIE_NAME)

        # Unregistered email returns identical 200 generic response without sending email
        unknown_forgot = client.post(
            "/api/auth/forgot-password",
            json={"email": "nobody@example.com"},
        )
        assert unknown_forgot.status_code == 200
        assert len(email_adapter.reset_emails) == 0

        known_forgot = client.post(
            "/api/auth/forgot-password",
            json={"email": "rohan@example.com"},
        )
        assert known_forgot.status_code == 200
        assert known_forgot.json()["message"] == unknown_forgot.json()["message"]
        assert len(email_adapter.reset_emails) == 1

        reset_tok = _extract_token_from_url(email_adapter.reset_emails[0]["reset_url"])

        # Expired reset token check
        digest = hash_token(reset_tok, settings.effective_auth_token_pepper)
        tok_rec = repo.get_auth_token_by_hash(digest, AuthTokenPurpose.PASSWORD_RESET)
        assert tok_rec is not None
        with repo._connect() as conn:
            conn.execute(
                "UPDATE auth_tokens SET expires_at = ? WHERE id = ?",
                ((datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(), tok_rec.token_id),
            )
        expired_reset = client.post(
            "/api/auth/reset-password",
            json={
                "token": reset_tok,
                "new_password": "NewKitchenPass2026!",
                "confirm_password": "NewKitchenPass2026!",
            },
        )
        assert expired_reset.status_code == 400
        assert expired_reset.json()["error"]["code"] == "invalid_or_expired_token"

        # Request fresh token and complete reset
        assert (
            client.post(
                "/api/auth/forgot-password",
                json={"email": "rohan@example.com"},
            ).status_code
            == 200
        )
        fresh_reset_tok = _extract_token_from_url(
            email_adapter.reset_emails[1]["reset_url"]
        )
        reset_ok = client.post(
            "/api/auth/reset-password",
            json={
                "token": fresh_reset_tok,
                "new_password": "NewKitchenPass2026!",
                "confirm_password": "NewKitchenPass2026!",
            },
        )
        assert reset_ok.status_code == 200

        # Token is single-use
        reuse_reset = client.post(
            "/api/auth/reset-password",
            json={
                "token": fresh_reset_tok,
                "new_password": "EvenNewerPass2026!",
                "confirm_password": "EvenNewerPass2026!",
            },
        )
        assert reuse_reset.status_code == 400

        # Existing session revoked immediately upon password reset
        stale_me = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {old_access_cookie}"},
        )
        assert stale_me.status_code == 401

        # Old password rejected, new password succeeds
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "rohan@example.com", "password": "OldKitchenPass2026!"},
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/api/auth/login",
                json={"email": "rohan@example.com", "password": "NewKitchenPass2026!"},
            ).status_code
            == 200
        )


def test_production_auth_secret_required_and_log_filter_redacts_secrets() -> None:
    from app.core.exceptions import AppError

    prod_settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.PRODUCTION,
        cors_origins=["https://app.example.com"],
        storage_backend="s3",
        repository_backend="dynamodb",
        auth_jwt_secret=None,
    )
    with pytest.raises(AppError, match="AUTH_JWT_SECRET"):
        _ = prod_settings.effective_auth_jwt_secret

    record = logging.LogRecord(
        name="auth.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Authorization: Bearer super_secret_jwt_abc password=MyPassword123!",
        args=(),
        exc_info=None,
    )
    CredentialRedactingFilter().filter(record)
    assert "super_secret_jwt_abc" not in record.msg
    assert "MyPassword123!" not in record.msg
    assert "[REDACTED]" in record.msg


def test_local_development_without_smtp_allows_immediate_login_and_access(
    tmp_path: Path,
) -> None:
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.DEVELOPMENT,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=tmp_path / "dev_auth.db",
        email_provider=EmailProvider.NONE,
    )
    assert settings.effective_require_email_verification is False
    app = create_app(settings)

    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Dev Chef",
                "email": "devchef@example.com",
                "password": "DevChefPassword2026!",
                "confirm_password": "DevChefPassword2026!",
            },
        )
        assert reg.status_code == 201
        assert reg.json()["verification_required"] is False
        assert reg.json()["email_delivery_status"] == "not_required_in_dev"

        login = client.post(
            "/api/auth/login",
            json={
                "email": "devchef@example.com",
                "password": "DevChefPassword2026!",
                "remember_me": True,
            },
        )
        assert login.status_code == 200
        assert client.get("/api/auth/me").status_code == 200
        assert client.get("/api/dashboard").status_code == 200


def test_csrf_enforced_on_all_cookie_authenticated_mutating_routes(
    tmp_path: Path,
) -> None:
    """Cookie-authenticated mutating routes require X-CSRF-Token matching CSRF cookie."""
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.DEVELOPMENT,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=tmp_path / "csrf_auth.db",
        email_provider=EmailProvider.NONE,
    )
    app = create_app(settings)

    with TestClient(app) as client:
        client.post(
            "/api/auth/register",
            json={
                "full_name": "CSRF Chef",
                "email": "csrfchef@example.com",
                "password": "CsrfChefPassword2026!",
                "confirm_password": "CsrfChefPassword2026!",
            },
        )
        login_res = client.post(
            "/api/auth/login",
            json={
                "email": "csrfchef@example.com",
                "password": "CsrfChefPassword2026!",
            },
        )
        assert login_res.status_code == 200

        # Simulate cookie-authenticated requests without X-CSRF-Token across all state-changing endpoints
        for method, path, kwargs in (
            (
                "POST",
                "/api/videos/upload",
                {"files": {"file": ("test.mp4", b"\x00\x00\x00\x18ftypisom", "video/mp4")}},
            ),
            ("DELETE", "/api/videos/vid-missing", {}),
            ("POST", "/api/videos/vid-missing/process", {}),
            ("POST", "/api/videos/vid-missing/analyze-visuals", {}),
            ("POST", "/api/videos/vid-missing/transcribe", {"json": {}}),
            ("POST", "/api/videos/vid-missing/synthesize-recipe", {}),
            ("POST", "/api/videos/vid-missing/translate-recipe", {"json": {"target_language": "hi"}}),
            ("PUT", "/api/preferences", {"json": {"dietary_tags": ["Vegan"]}}),
            ("DELETE", "/api/preferences", {}),
        ):
            res = client.request(method, path, **kwargs)
            assert res.status_code == 403, f"Expected 403 CSRF for {method} {path}, got {res.status_code}"
            assert res.json()["error"]["code"] == "csrf_validation_failed"

        # With valid X-CSRF-Token, preferences PUT/DELETE pass CSRF validation cleanly
        csrf_token = login_res.json()["csrf_token"]
        put_ok = client.put(
            "/api/preferences",
            headers={"X-CSRF-Token": csrf_token},
            json={"dietary_tags": ["Vegan"]},
        )
        assert put_ok.status_code == 200
        del_ok = client.delete(
            "/api/preferences",
            headers={"X-CSRF-Token": csrf_token},
        )
        assert del_ok.status_code == 200


def test_auth_cookie_domain_applied_when_configured(tmp_path: Path) -> None:
    """Login and logout set/delete cookies with AUTH_COOKIE_DOMAIN when configured."""
    settings = Settings(
        _env_file=None,
        app_env=AppEnvironment.DEVELOPMENT,
        local_storage_dir=tmp_path / "uploads",
        processing_storage_dir=tmp_path / "processed",
        sqlite_db_path=tmp_path / "domain_auth.db",
        email_provider=EmailProvider.NONE,
        auth_cookie_domain=".andaazse.example",
    )
    app = create_app(settings)

    with TestClient(app) as client:
        client.post(
            "/api/auth/register",
            json={
                "full_name": "Domain Chef",
                "email": "domainchef@example.com",
                "password": "DomainChefPassword2026!",
                "confirm_password": "DomainChefPassword2026!",
            },
        )
        login_res = client.post(
            "/api/auth/login",
            json={
                "email": "domainchef@example.com",
                "password": "DomainChefPassword2026!",
            },
        )
        assert login_res.status_code == 200
        set_cookie_values = login_res.headers.get_list("set-cookie")
        assert len(set_cookie_values) >= 3
        assert all("Domain=.andaazse.example" in c or "domain=.andaazse.example" in c for c in set_cookie_values)


def test_auth_service_maps_duplicate_record_error_without_sqlite_dependency(
    tmp_path: Path,
) -> None:
    """AuthService.register maps repository DuplicateRecordError to 409 cleanly."""
    from unittest.mock import MagicMock
    from app.core.exceptions import AppError, DuplicateRecordError
    from app.schemas.auth import RegisterRequest
    from app.services.auth_service import AuthService

    fake_repo = MagicMock()
    fake_repo.get_user_by_email.return_value = None
    fake_repo.create_user.side_effect = DuplicateRecordError(
        "Duplicate email from PostgreSQL adapter.",
        code="email_already_registered",
    )

    service = AuthService(
        repository=fake_repo,
        email_adapter=CaptureEmailAdapter(configured=False),
        settings=Settings(
            _env_file=None,
            app_env=AppEnvironment.DEVELOPMENT,
            local_storage_dir=tmp_path / "uploads",
            processing_storage_dir=tmp_path / "processed",
            sqlite_db_path=tmp_path / "unused.db",
            email_provider=EmailProvider.NONE,
        ),
    )

    with pytest.raises(AppError) as exc_info:
        service.register(
            RegisterRequest(
                full_name="Race Chef",
                email="race@example.com",
                password="RaceChefPassword2026!",
                confirm_password="RaceChefPassword2026!",
            )
        )
    assert exc_info.value.status_code == 409
    assert exc_info.value.code == "email_already_registered"


def test_cross_origin_csrf_and_cors_expose_headers(tmp_path: Path) -> None:
    """GET /api/auth/me exposes X-CSRF-Token and CORS exposes Retry-After and X-CSRF-Token."""
    email_adapter = CaptureEmailAdapter(configured=True)
    app, _, _ = _build_auth_app(tmp_path, email_adapter=email_adapter)

    with TestClient(app) as client:
        reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Chef Test",
                "email": "chef@example.com",
                "password": "ChefPassword2026!",
                "confirm_password": "ChefPassword2026!",
            },
        )
        assert reg.status_code == 201
        token = _extract_token_from_url(email_adapter.verification_emails[0]["verification_url"])
        verify_res = client.post("/api/auth/verify-email", json={"token": token})
        assert verify_res.status_code == 200

        login_res = client.post(
            "/api/auth/login",
            json={"email": "chef@example.com", "password": "ChefPassword2026!"},
        )
        assert login_res.status_code == 200
        csrf_token = login_res.json()["csrf_token"]

        me_res = client.get(
            "/api/auth/me",
            headers={"Origin": "http://localhost:5173"},
        )
        assert me_res.status_code == 200
        assert me_res.headers.get("X-CSRF-Token") == csrf_token
        expose = (me_res.headers.get("access-control-expose-headers") or "").lower()
        assert "retry-after" in expose
        assert "x-csrf-token" in expose
