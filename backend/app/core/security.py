"""Cryptographic helpers for Argon2id password hashing, tokens, JWTs, and rate limiting."""

from collections import deque
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from threading import Lock
import time

from argon2 import PasswordHasher, Type as Argon2Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
import jwt

from app.core.exceptions import AppError

_ARGON2_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Argon2Type.ID,
)


def hash_password(plain_password: str) -> str:
    """Hash a user-created password using Argon2id."""
    return _ARGON2_HASHER.hash(plain_password)


def verify_password(password_hash: str | None, plain_password: str) -> tuple[bool, bool]:
    """Verify plaintext password against Argon2id hash -> (is_valid, needs_rehash)."""
    if not password_hash or not plain_password:
        return False, False
    try:
        _ARGON2_HASHER.verify(password_hash, plain_password)
        return True, _ARGON2_HASHER.check_needs_rehash(password_hash)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False, False


def generate_opaque_token(nbytes: int = 32) -> str:
    """Generate a high-entropy URL-safe random token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str, pepper: str) -> str:
    """Compute keyed HMAC-SHA256 digest of an opaque token for safe persistence."""
    return hmac.new(
        pepper.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_access_token(
    *,
    user_id: str,
    session_id: str,
    email: str,
    email_verified: bool,
    provider: str,
    secret: str,
    ttl_minutes: int,
    now: datetime | None = None,
) -> str:
    """Mint a short-lived HS256 JWT access token."""
    issued_at = now or datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=ttl_minutes)
    payload = {
        "sub": user_id,
        "sid": session_id,
        "email": email,
        "email_verified": email_verified,
        "provider": provider,
        "jti": secrets.token_hex(12),
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_access_token(token: str, *, secret: str) -> dict:
    """Validate signature, expiration, and required claims of an access JWT."""
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={"require": ["sub", "sid", "exp", "iat"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError(
            "Authentication session has expired. Please sign in again.",
            code="token_expired",
            status_code=401,
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(
            "Invalid authentication credentials.",
            code="invalid_token",
            status_code=401,
        ) from exc

    if not payload.get("sub") or not payload.get("sid"):
        raise AppError(
            "Invalid authentication credentials.",
            code="invalid_token",
            status_code=401,
        )
    return payload


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter for auth endpoints."""

    def __init__(self, *, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = {}
        self._lock = Lock()

    def _prune(self, bucket: deque[float], now_ts: float) -> None:
        cutoff = now_ts - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def is_limited(self, key: str) -> bool:
        now_ts = time.monotonic()
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                return False
            self._prune(bucket, now_ts)
            if not bucket:
                self._buckets.pop(key, None)
                return False
            return len(bucket) >= self.max_attempts

    def record_failure(self, key: str) -> None:
        now_ts = time.monotonic()
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            self._prune(bucket, now_ts)
            bucket.append(now_ts)

    def reset(self, key: str) -> None:
        with self._lock:
            self._buckets.pop(key, None)
