"""Repeatable, backup-first migration assigning legacy SQLite records to an initial owner."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import getpass
from pathlib import Path
import sqlite3
import sys
import uuid

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.adapters.repository.sqlite import SQLiteVideoRepository
from app.core.config import get_settings
from app.core.security import hash_password
from app.schemas.auth import UserRecord, normalize_email, validate_app_password_strength


def backup_sqlite_database(db_path: Path, backup_dir: Path | None = None) -> Path:
    """Create a consistent binary backup of db_path before applying migrations."""
    resolved = db_path.resolve()
    target_dir = (backup_dir or (resolved.parent / "backups")).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = target_dir / f"{resolved.stem}_backup_{ts}{resolved.suffix}"

    with sqlite3.connect(resolved) as src_conn, sqlite3.connect(backup_path) as dst_conn:
        src_conn.backup(dst_conn)
    return backup_path


def snapshot_counts(db_path: Path) -> dict[str, int]:
    """Read exact non-destructive table and status counts for verification."""
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        tables = {
            "videos": conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0],
            "videos_unassigned": conn.execute(
                "SELECT COUNT(*) FROM videos WHERE user_id IS NULL"
            ).fetchone()[0],
            "video_processing": conn.execute(
                "SELECT COUNT(*) FROM video_processing"
            ).fetchone()[0],
            "visual_analyses_total": conn.execute(
                "SELECT COUNT(*) FROM video_visual_analyses"
            ).fetchone()[0],
            "visual_analyses_completed": conn.execute(
                "SELECT COUNT(*) FROM video_visual_analyses WHERE status = 'completed'"
            ).fetchone()[0],
            "recipes_total": conn.execute(
                "SELECT COUNT(*) FROM video_recipes"
            ).fetchone()[0],
            "recipes_completed": conn.execute(
                "SELECT COUNT(*) FROM video_recipes WHERE status = 'completed'"
            ).fetchone()[0],
            "translations": conn.execute(
                "SELECT COUNT(*) FROM video_recipe_translations"
            ).fetchone()[0],
            "recommendation_cache": conn.execute(
                "SELECT COUNT(*) FROM recommendation_cache"
            ).fetchone()[0],
            "recommendation_cache_unassigned": conn.execute(
                "SELECT COUNT(*) FROM recommendation_cache WHERE user_id IS NULL"
            ).fetchone()[0],
        }
    return {k: int(v) for k, v in tables.items()}


def migrate_legacy_owner(
    *,
    db_path: Path,
    owner_email: str,
    owner_full_name: str = "Andaaz Se Initial Owner",
    owner_password: str | None = None,
    backup_dir: Path | None = None,
) -> dict:
    """Back up DB, upgrade schema idempotently, resolve/create owner, and claim legacy rows."""
    cleaned_email = normalize_email(owner_email)
    backup_path = backup_sqlite_database(db_path, backup_dir=backup_dir)

    repo = SQLiteVideoRepository(db_path)
    repo.initialize()

    before_counts = snapshot_counts(db_path)

    owner = repo.get_user_by_email(cleaned_email)
    created_owner = False
    if owner is None:
        if not owner_password:
            raise ValueError(
                f"Account '{cleaned_email}' does not exist yet. Provide --password to create "
                "this initial verified owner account without hardcoding credentials."
            )
        validate_app_password_strength(owner_password)
        now = datetime.now(timezone.utc)
        owner = repo.create_user(
            UserRecord(
                user_id=str(uuid.uuid4()),
                full_name=owner_full_name.strip() or "Andaaz Se Initial Owner",
                email=cleaned_email,
                password_hash=hash_password(owner_password),
                email_verified=True,
                email_verified_at=now,
                is_active=True,
                created_at=now,
                updated_at=now,
            ),
            provider="local",
        )
        created_owner = True
    elif not owner.email_verified:
        owner = repo.mark_user_verified(
            owner.user_id, verified_at=datetime.now(timezone.utc)
        ) or owner

    assigned_counts = repo.assign_legacy_records_to_owner(owner.user_id)
    after_counts = snapshot_counts(db_path)

    assert after_counts["videos"] == before_counts["videos"]
    assert after_counts["visual_analyses_completed"] == before_counts["visual_analyses_completed"]
    assert after_counts["recipes_completed"] == before_counts["recipes_completed"]
    assert after_counts["translations"] == before_counts["translations"]
    assert after_counts["videos_unassigned"] == 0

    return {
        "backup_path": str(backup_path),
        "owner_user_id": owner.user_id,
        "owner_email": owner.email,
        "created_owner": created_owner,
        "assigned_counts": assigned_counts,
        "before_counts": before_counts,
        "after_counts": after_counts,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Assign unassigned legacy Andaaz Se SQLite records to an owner account."
    )
    parser.add_argument("--email", required=True, help="Verified initial owner email address.")
    parser.add_argument(
        "--full-name",
        default="Andaaz Se Owner",
        help="Display name if creating the initial owner account.",
    )
    parser.add_argument(
        "--db-path",
        default=None,
        help="Optional override path to SQLite DB (defaults to configured sqlite_db_path).",
    )
    parser.add_argument(
        "--prompt-password",
        action="store_true",
        help="Prompt interactively for initial account password if account does not yet exist.",
    )
    args = parser.parse_args()

    settings = get_settings()
    db_path = Path(args.db_path) if args.db_path else settings.sqlite_db_path

    password = None
    if args.prompt_password:
        password = getpass.getpass("Initial owner password (never stored in plaintext): ")

    summary = migrate_legacy_owner(
        db_path=db_path,
        owner_email=args.email,
        owner_full_name=args.full_name,
        owner_password=password,
    )
    print("Migration completed safely:")
    print("  Backup:", summary["backup_path"])
    print("  Owner:", summary["owner_email"], f"(user_id={summary['owner_user_id']})")
    print("  Assigned rows:", summary["assigned_counts"])
    print("  Verified post-migration counts:", summary["after_counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
