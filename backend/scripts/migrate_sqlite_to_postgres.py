"""Idempotent, read-only-source SQLite-to-PostgreSQL migration utility."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.adapters.repository.postgres import PostgresVideoRepository
from app.core.config import get_settings

ALL_13_TABLES = (
    "users",
    "auth_identities",
    "auth_sessions",
    "auth_tokens",
    "videos",
    "video_processing",
    "video_transcriptions",
    "video_visual_analyses",
    "video_recipes",
    "video_recipe_translations",
    "user_preferences",
    "search_history",
    "recommendation_cache",
)


def _open_sqlite_readonly(db_path: Path) -> sqlite3.Connection:
    resolved = db_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Source SQLite database does not exist: {resolved}")
    conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _parse_iso_dt(value: object) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    dt = datetime.fromisoformat(str(value))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def snapshot_sqlite_counts(db_path: Path) -> dict[str, int]:
    """Read row counts across all 13 tables without modifying SQLite."""
    counts: dict[str, int] = {}
    with _open_sqlite_readonly(db_path) as conn:
        existing = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        for table in ALL_13_TABLES:
            if table in existing:
                counts[table] = int(
                    conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                )
            else:
                counts[table] = 0
    return counts


def migrate_sqlite_to_postgres(
    *,
    sqlite_path: Path,
    postgres_repo: PostgresVideoRepository,
    dry_run: bool = False,
) -> dict[str, dict[str, int]]:
    """Copy all 13 SQLite tables into PostgreSQL idempotently without altering SQLite."""
    source_counts = snapshot_sqlite_counts(sqlite_path)
    migrated_counts = {table: 0 for table in ALL_13_TABLES}
    if dry_run:
        return {"source": source_counts, "migrated": migrated_counts}

    postgres_repo.initialize()

    with _open_sqlite_readonly(sqlite_path) as src:
        existing_tables = {
            row["name"]
            for row in src.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }

        def fetch_rows(table_name: str) -> list[sqlite3.Row]:
            if table_name not in existing_tables:
                return []
            return src.execute(f"SELECT * FROM {table_name}").fetchall()

        with postgres_repo._connect() as pg:
            for row in fetch_rows("users"):
                pg.execute(
                    """
                    INSERT INTO users (
                        id, full_name, email, password_hash, email_verified,
                        email_verified_at, is_active, failed_login_attempts,
                        locked_until, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        row["id"],
                        row["full_name"],
                        row["email"],
                        row["password_hash"],
                        bool(row["email_verified"]),
                        _parse_iso_dt(row["email_verified_at"]),
                        bool(row["is_active"]),
                        int(row["failed_login_attempts"]),
                        _parse_iso_dt(row["locked_until"]),
                        _parse_iso_dt(row["created_at"]),
                        _parse_iso_dt(row["updated_at"]),
                    ),
                )
                migrated_counts["users"] += 1

            for row in fetch_rows("auth_identities"):
                pg.execute(
                    """
                    INSERT INTO auth_identities (id, user_id, provider, provider_subject, created_at)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        row["id"],
                        row["user_id"],
                        row["provider"],
                        row["provider_subject"],
                        _parse_iso_dt(row["created_at"]),
                    ),
                )
                migrated_counts["auth_identities"] += 1

            for row in fetch_rows("auth_sessions"):
                pg.execute(
                    """
                    INSERT INTO auth_sessions (
                        id, user_id, refresh_token_hash, remember_me,
                        user_agent, ip_address, expires_at, revoked_at,
                        created_at, last_used_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        row["id"],
                        row["user_id"],
                        row["refresh_token_hash"],
                        bool(row["remember_me"]),
                        row["user_agent"],
                        row["ip_address"],
                        _parse_iso_dt(row["expires_at"]),
                        _parse_iso_dt(row["revoked_at"]),
                        _parse_iso_dt(row["created_at"]),
                        _parse_iso_dt(row["last_used_at"]),
                    ),
                )
                migrated_counts["auth_sessions"] += 1

            for row in fetch_rows("auth_tokens"):
                pg.execute(
                    """
                    INSERT INTO auth_tokens (
                        id, user_id, token_hash, purpose, expires_at, consumed_at, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        row["id"],
                        row["user_id"],
                        row["token_hash"],
                        row["purpose"],
                        _parse_iso_dt(row["expires_at"]),
                        _parse_iso_dt(row["consumed_at"]),
                        _parse_iso_dt(row["created_at"]),
                    ),
                )
                migrated_counts["auth_tokens"] += 1

            for row in fetch_rows("videos"):
                pg.execute(
                    """
                    INSERT INTO videos (
                        id, user_id, original_filename, storage_key,
                        file_size_bytes, mime_type, uploaded_at, status
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        row["id"],
                        row["user_id"],
                        row["original_filename"],
                        row["storage_key"],
                        int(row["file_size_bytes"]),
                        row["mime_type"],
                        _parse_iso_dt(row["uploaded_at"]),
                        row["status"],
                    ),
                )
                migrated_counts["videos"] += 1

            for row in fetch_rows("video_processing"):
                pg.execute(
                    """
                    INSERT INTO video_processing (
                        video_id, user_id, status, started_at, completed_at,
                        error_code, error_message, metadata_json, audio_json, frames_json
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb)
                    ON CONFLICT (video_id) DO NOTHING
                    """,
                    (
                        row["video_id"],
                        row["user_id"],
                        row["status"],
                        _parse_iso_dt(row["started_at"]),
                        _parse_iso_dt(row["completed_at"]),
                        row["error_code"],
                        row["error_message"],
                        row["metadata_json"],
                        row["audio_json"],
                        row["frames_json"] or "[]",
                    ),
                )
                migrated_counts["video_processing"] += 1

            for row in fetch_rows("video_transcriptions"):
                pg.execute(
                    """
                    INSERT INTO video_transcriptions (
                        video_id, user_id, provider, job_name, status, requested_language_mode,
                        detected_language, detected_languages_json, average_confidence,
                        transcript_text, segments_json, language_limitations_note,
                        started_at, completed_at, error_code, error_message
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s::jsonb, %s, %s, %s, %s, %s)
                    ON CONFLICT (video_id) DO NOTHING
                    """,
                    (
                        row["video_id"],
                        row["user_id"],
                        row["provider"],
                        row["job_name"],
                        row["status"],
                        row["requested_language_mode"],
                        row["detected_language"],
                        row["detected_languages_json"] or "[]",
                        row["average_confidence"],
                        row["transcript_text"],
                        row["segments_json"] or "[]",
                        row["language_limitations_note"],
                        _parse_iso_dt(row["started_at"]),
                        _parse_iso_dt(row["completed_at"]),
                        row["error_code"],
                        row["error_message"],
                    ),
                )
                migrated_counts["video_transcriptions"] += 1

            for row in fetch_rows("video_visual_analyses"):
                pg.execute(
                    """
                    INSERT INTO video_visual_analyses (
                        video_id, user_id, analysis_id, provider, model_name, status,
                        total_frames, analyzed_frame_count, results_json,
                        started_at, completed_at, error_code, error_message
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s)
                    ON CONFLICT (video_id) DO NOTHING
                    """,
                    (
                        row["video_id"],
                        row["user_id"],
                        row["analysis_id"],
                        row["provider"],
                        row["model_name"],
                        row["status"],
                        int(row["total_frames"]),
                        int(row["analyzed_frame_count"]),
                        row["results_json"] or "[]",
                        _parse_iso_dt(row["started_at"]),
                        _parse_iso_dt(row["completed_at"]),
                        row["error_code"],
                        row["error_message"],
                    ),
                )
                migrated_counts["video_visual_analyses"] += 1

            for row in fetch_rows("video_recipes"):
                pg.execute(
                    """
                    INSERT INTO video_recipes (
                        video_id, user_id, recipe_id, provider, model_name, status,
                        audio_included, visual_frames_used, recipe_json,
                        started_at, completed_at, error_code, error_message
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s)
                    ON CONFLICT (video_id) DO NOTHING
                    """,
                    (
                        row["video_id"],
                        row["user_id"],
                        row["recipe_id"],
                        row["provider"],
                        row["model_name"],
                        row["status"],
                        bool(row["audio_included"]),
                        int(row["visual_frames_used"]),
                        row["recipe_json"],
                        _parse_iso_dt(row["started_at"]),
                        _parse_iso_dt(row["completed_at"]),
                        row["error_code"],
                        row["error_message"],
                    ),
                )
                migrated_counts["video_recipes"] += 1

            for row in fetch_rows("video_recipe_translations"):
                pg.execute(
                    """
                    INSERT INTO video_recipe_translations (
                        video_id, user_id, target_language, source_recipe_id,
                        language_label, provider, model_name, recipe_json, translated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                    ON CONFLICT (video_id, target_language) DO NOTHING
                    """,
                    (
                        row["video_id"],
                        row["user_id"],
                        row["target_language"],
                        row["source_recipe_id"],
                        row["language_label"],
                        row["provider"],
                        row["model_name"],
                        row["recipe_json"],
                        _parse_iso_dt(row["translated_at"]),
                    ),
                )
                migrated_counts["video_recipe_translations"] += 1

            for row in fetch_rows("user_preferences"):
                if row["user_id"] is None:
                    continue
                pg.execute(
                    """
                    INSERT INTO user_preferences (user_id, preferences_json, updated_at)
                    VALUES (%s, %s::jsonb, %s)
                    ON CONFLICT (user_id) DO NOTHING
                    """,
                    (
                        row["user_id"],
                        row["preferences_json"],
                        _parse_iso_dt(row["updated_at"]),
                    ),
                )
                migrated_counts["user_preferences"] += 1

            for row in fetch_rows("search_history"):
                pg.execute(
                    """
                    INSERT INTO search_history (id, user_id, query, normalized_query, searched_at)
                    OVERRIDING SYSTEM VALUE
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (
                        int(row["id"]),
                        row["user_id"],
                        row["query"],
                        row["normalized_query"],
                        _parse_iso_dt(row["searched_at"]),
                    ),
                )
                migrated_counts["search_history"] += 1

            for row in fetch_rows("recommendation_cache"):
                if row["user_id"] is None:
                    continue
                pg.execute(
                    """
                    INSERT INTO recommendation_cache (
                        user_id, cache_key, scope, context_hash, provider, model_name,
                        payload_json, generated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                    ON CONFLICT (user_id, cache_key) WHERE user_id IS NOT NULL DO NOTHING
                    """,
                    (
                        row["user_id"],
                        row["cache_key"],
                        row["scope"],
                        row["context_hash"],
                        row["provider"],
                        row["model_name"],
                        row["payload_json"],
                        _parse_iso_dt(row["generated_at"]),
                    ),
                )
                migrated_counts["recommendation_cache"] += 1

    return {"source": source_counts, "migrated": migrated_counts}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Safely copy Andaaz Se SQLite records into Managed PostgreSQL."
    )
    parser.add_argument(
        "--sqlite-path",
        type=Path,
        default=None,
        help="Path to source SQLite database (defaults to SQLITE_DB_PATH).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect source SQLite counts without writing to PostgreSQL.",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    sqlite_path = (args.sqlite_path or settings.sqlite_db_path).resolve()

    if args.dry_run:
        summary = {"source": snapshot_sqlite_counts(sqlite_path), "migrated": {}}
        print("Dry run complete. Source SQLite counts:")
        for tbl, cnt in summary["source"].items():
            print(f"  {tbl}: {cnt}")
        return 0

    repo = PostgresVideoRepository(dsn=settings.effective_database_url)
    try:
        summary = migrate_sqlite_to_postgres(
            sqlite_path=sqlite_path,
            postgres_repo=repo,
            dry_run=False,
        )
    finally:
        repo.close()

    print("SQLite -> PostgreSQL migration completed (source counts -> processed rows):")
    for tbl in ALL_13_TABLES:
        print(f"  {tbl}: {summary['source'][tbl]} -> {summary['migrated'][tbl]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
