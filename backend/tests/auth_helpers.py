"""Shared test helper seeding a real verified SQLite user for authenticated API tests."""

from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI

from app.adapters.repository.sqlite import SQLiteVideoRepository
from app.api.dependencies import get_current_verified_user
from app.schemas.auth import AuthenticatedUser, UserRecord

TEST_USER_ID = "user-test-001"
TEST_USER_EMAIL = "testchef@andaaz.test"


def attach_authenticated_test_user(
    app: FastAPI,
    db_path: Path,
    *,
    user_id: str = TEST_USER_ID,
    email: str = TEST_USER_EMAIL,
    full_name: str = "Test Chef",
) -> SQLiteVideoRepository:
    """Ensure a verified user exists in SQLite and override auth dependency for unit tests."""
    repo = SQLiteVideoRepository(db_path=db_path)
    repo.initialize()
    existing = repo.get_user_by_id(user_id)
    now = datetime.now(timezone.utc)
    if existing is None:
        existing = repo.create_user(
            UserRecord(
                user_id=user_id,
                full_name=full_name,
                email=email,
                password_hash=None,
                email_verified=True,
                email_verified_at=now,
                is_active=True,
                created_at=now,
                updated_at=now,
            ),
            provider="local",
        )
    auth_user = AuthenticatedUser(
        user_id=existing.user_id,
        session_id="test-session-001",
        full_name=existing.full_name,
        email=existing.email,
        email_verified=True,
        provider="local",
        created_at=existing.created_at,
    )
    app.dependency_overrides[get_current_verified_user] = lambda: auth_user
    return repo
