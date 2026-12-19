"""Authentication endpoints: register, login, logout, refresh, me, verify, recovery."""

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.dependencies import (
    ACCESS_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    get_auth_service,
    get_current_user,
    get_current_verified_user,
    verify_csrf_for_cookie_request,
)
from app.core.config import Settings, get_settings
from app.schemas.auth import (
    AuthActionResponse,
    AuthenticatedUser,
    AuthSessionResponse,
    EmailOnlyRequest,
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    UserPublic,
    VerifyEmailRequest,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["authentication"])


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if parts:
            return parts[-1]
    return request.client.host if request.client else None


def _set_auth_cookies(
    response: Response,
    *,
    settings: Settings,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
    refresh_ttl_seconds: int,
) -> None:
    secure = settings.effective_auth_cookie_secure
    samesite = settings.auth_cookie_samesite.lower()
    domain = settings.auth_cookie_domain

    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        max_age=settings.auth_access_token_ttl_minutes * 60,
        httponly=True,
        secure=secure,
        samesite=samesite,
        domain=domain,
        path="/api",
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=refresh_ttl_seconds,
        httponly=True,
        secure=secure,
        samesite=samesite,
        domain=domain,
        path="/api/auth",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=refresh_ttl_seconds,
        httponly=False,
        secure=secure,
        samesite=samesite,
        domain=domain,
        path="/",
    )


def _clear_auth_cookies(response: Response, *, settings: Settings) -> None:
    secure = settings.effective_auth_cookie_secure
    samesite = settings.auth_cookie_samesite.lower()
    domain = settings.auth_cookie_domain
    response.delete_cookie(
        key=ACCESS_COOKIE_NAME,
        path="/api",
        domain=domain,
        secure=secure,
        samesite=samesite,
        httponly=True,
    )
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path="/api/auth",
        domain=domain,
        secure=secure,
        samesite=samesite,
        httponly=True,
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        domain=domain,
        secure=secure,
        samesite=samesite,
        httponly=False,
    )


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new Andaaz Se account with Argon2id password hashing",
)
def register(
    payload: RegisterRequest,
    request: Request,
    auth_service: AuthService = Depends(get_auth_service),
) -> RegisterResponse:
    """Create a user account, verify duplicate prevention, and send verification if configured."""
    return auth_service.register(payload, client_ip=_client_ip(request))


@router.post(
    "/login",
    response_model=AuthSessionResponse,
    summary="Authenticate email + password and issue HttpOnly session cookies",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    auth_service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> AuthSessionResponse:
    """Verify credentials, enforce verification & rate limits, and set HttpOnly cookies."""
    session_body, access_jwt, refresh_raw, csrf_token, refresh_ttl = auth_service.login(
        payload,
        client_ip=_client_ip(request),
        user_agent=request.headers.get("User-Agent"),
    )
    _set_auth_cookies(
        response,
        settings=settings,
        access_token=access_jwt,
        refresh_token=refresh_raw,
        csrf_token=csrf_token,
        refresh_ttl_seconds=refresh_ttl,
    )
    return session_body


@router.post(
    "/refresh",
    response_model=AuthSessionResponse,
    dependencies=[Depends(verify_csrf_for_cookie_request)],
    summary="Rotate refresh token and issue a fresh short-lived access session",
)
def refresh_session(
    request: Request,
    response: Response,
    auth_service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> AuthSessionResponse:
    """Validate HttpOnly refresh cookie + CSRF token and rotate session credentials."""
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME, "")
    session_body, access_jwt, new_refresh, csrf_token, refresh_ttl = (
        auth_service.refresh_session(raw_refresh)
    )
    _set_auth_cookies(
        response,
        settings=settings,
        access_token=access_jwt,
        refresh_token=new_refresh,
        csrf_token=csrf_token,
        refresh_ttl_seconds=refresh_ttl,
    )
    return session_body


@router.post(
    "/logout",
    response_model=AuthActionResponse,
    dependencies=[Depends(verify_csrf_for_cookie_request)],
    summary="Revoke active session and clear authentication cookies",
)
def logout(
    request: Request,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> AuthActionResponse:
    """Revoke server-side session and clear client cookies."""
    result = auth_service.logout(
        session_id=current_user.session_id,
        raw_refresh_token=request.cookies.get(REFRESH_COOKIE_NAME),
    )
    _clear_auth_cookies(response, settings=settings)
    return result


@router.get(
    "/me",
    response_model=UserPublic,
    summary="Return the currently authenticated, email-verified user profile",
)
def get_me(
    request: Request,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_verified_user),
) -> UserPublic:
    """Require an active, verified session and return safe user profile fields."""
    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
    if csrf_cookie:
        response.headers["X-CSRF-Token"] = csrf_cookie
    return UserPublic(
        user_id=current_user.user_id,
        full_name=current_user.full_name,
        email=current_user.email,
        email_verified=current_user.email_verified,
        provider=current_user.provider,
        created_at=current_user.created_at,
    )


@router.post(
    "/verify-email",
    response_model=AuthActionResponse,
    summary="Confirm email ownership with single-use verification token",
)
def verify_email(
    payload: VerifyEmailRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthActionResponse:
    """Validate and consume verification token, marking user email verified."""
    return auth_service.verify_email(payload.token)


@router.post(
    "/resend-verification",
    response_model=AuthActionResponse,
    summary="Resend email verification instructions for an unverified account",
)
def resend_verification(
    payload: EmailOnlyRequest,
    request: Request,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthActionResponse:
    """Send a fresh verification link when email provider is configured."""
    return auth_service.resend_verification(
        payload.email,
        client_ip=_client_ip(request),
    )


@router.post(
    "/forgot-password",
    response_model=AuthActionResponse,
    summary="Request single-use password reset instructions",
)
def forgot_password(
    payload: EmailOnlyRequest,
    request: Request,
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthActionResponse:
    """Send password reset link without disclosing email registration status."""
    return auth_service.forgot_password(
        payload.email,
        client_ip=_client_ip(request),
    )


@router.post(
    "/reset-password",
    response_model=AuthActionResponse,
    summary="Reset password using single-use token and revoke active sessions",
)
def reset_password(
    payload: ResetPasswordRequest,
    response: Response,
    auth_service: AuthService = Depends(get_auth_service),
    settings: Settings = Depends(get_settings),
) -> AuthActionResponse:
    """Update password with Argon2id, invalidate all existing sessions, and clear cookies."""
    result = auth_service.reset_password(payload)
    _clear_auth_cookies(response, settings=settings)
    return result
