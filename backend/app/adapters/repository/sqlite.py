"""SQLite implementation of VideoRepository for development and testing."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from typing import Iterator

from app.core.exceptions import DuplicateRecordError

from app.schemas.auth import (
    AuthSessionRecord,
    AuthTokenPurpose,
    AuthTokenRecord,
    UserRecord,
)
from app.schemas.media import (
    AudioExtractionResult,
    ExtractedFrame,
    MediaProcessingRecord,
    MediaProcessingStatus,
    VideoMetadata,
)
from app.schemas.recipe import (
    RecipeSynthesisRecord,
    RecipeSynthesisStatus,
    RecipeTranslationRecord,
    SynthesizedRecipePayload,
)
from app.schemas.recommendations import (
    CulinaryPreferences,
    RecommendationCacheRecord,
    RecommendationCategory,
    RecommendedDish,
    SearchHistoryRecord,
)
from app.schemas.transcription import (
    TranscriptSegment,
    TranscriptionRecord,
    TranscriptionStatus,
)
from app.schemas.video import VideoRecord, VideoUploadStatus
from app.schemas.vision import (
    FrameVisualAnalysis,
    VisualAnalysisRecord,
    VisualAnalysisStatus,
)


class SQLiteVideoRepository:
    """Stores video upload metadata in a local SQLite database."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path.resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        """Create the videos table if it does not already exist."""
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT,
                    email_verified INTEGER NOT NULL DEFAULT 0,
                    email_verified_at TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    failed_login_attempts INTEGER NOT NULL DEFAULT 0,
                    locked_until TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS videos (
                    id TEXT PRIMARY KEY,
                    user_id TEXT,
                    original_filename TEXT NOT NULL,
                    storage_key TEXT NOT NULL UNIQUE,
                    file_size_bytes INTEGER NOT NULL,
                    mime_type TEXT NOT NULL,
                    uploaded_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_videos_uploaded_at
                ON videos (uploaded_at DESC)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS video_processing (
                    video_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    started_at TEXT,
                    completed_at TEXT,
                    error_code TEXT,
                    error_message TEXT,
                    metadata_json TEXT,
                    audio_json TEXT,
                    frames_json TEXT NOT NULL DEFAULT '[]',
                    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS video_transcriptions (
                    video_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    job_name TEXT,
                    status TEXT NOT NULL,
                    requested_language_mode TEXT NOT NULL,
                    detected_language TEXT,
                    detected_languages_json TEXT NOT NULL DEFAULT '[]',
                    average_confidence REAL,
                    transcript_text TEXT,
                    segments_json TEXT NOT NULL DEFAULT '[]',
                    language_limitations_note TEXT,
                    started_at TEXT,
                    completed_at TEXT,
                    error_code TEXT,
                    error_message TEXT,
                    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS video_recipe_translations (
                    video_id TEXT NOT NULL,
                    target_language TEXT NOT NULL,
                    source_recipe_id TEXT NOT NULL,
                    language_label TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    recipe_json TEXT NOT NULL,
                    translated_at TEXT NOT NULL,
                    PRIMARY KEY (video_id, target_language),
                    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_preferences (
                    profile_key TEXT PRIMARY KEY,
                    preferences_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS search_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    normalized_query TEXT NOT NULL,
                    searched_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_search_history_searched_at
                ON search_history (searched_at DESC)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS recommendation_cache (
                    cache_key TEXT PRIMARY KEY,
                    scope TEXT NOT NULL,
                    context_hash TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    generated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS video_visual_analyses (
                    video_id TEXT PRIMARY KEY,
                    analysis_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    total_frames INTEGER NOT NULL DEFAULT 0,
                    analyzed_frame_count INTEGER NOT NULL DEFAULT 0,
                    results_json TEXT NOT NULL DEFAULT '[]',
                    started_at TEXT,
                    completed_at TEXT,
                    error_code TEXT,
                    error_message TEXT,
                    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS video_recipe_translations (
                    video_id TEXT NOT NULL,
                    target_language TEXT NOT NULL,
                    source_recipe_id TEXT NOT NULL,
                    language_label TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    recipe_json TEXT NOT NULL,
                    translated_at TEXT NOT NULL,
                    PRIMARY KEY (video_id, target_language),
                    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_preferences (
                    profile_key TEXT PRIMARY KEY,
                    preferences_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS search_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    normalized_query TEXT NOT NULL,
                    searched_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_search_history_searched_at
                ON search_history (searched_at DESC)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS recommendation_cache (
                    cache_key TEXT PRIMARY KEY,
                    scope TEXT NOT NULL,
                    context_hash TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    generated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS video_recipes (
                    video_id TEXT PRIMARY KEY,
                    recipe_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    audio_included INTEGER NOT NULL DEFAULT 0,
                    visual_frames_used INTEGER NOT NULL DEFAULT 0,
                    recipe_json TEXT,
                    started_at TEXT,
                    completed_at TEXT,
                    error_code TEXT,
                    error_message TEXT,
                    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS video_recipe_translations (
                    video_id TEXT NOT NULL,
                    target_language TEXT NOT NULL,
                    source_recipe_id TEXT NOT NULL,
                    language_label TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    recipe_json TEXT NOT NULL,
                    translated_at TEXT NOT NULL,
                    PRIMARY KEY (video_id, target_language),
                    FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_preferences (
                    profile_key TEXT PRIMARY KEY,
                    preferences_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS search_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    normalized_query TEXT NOT NULL,
                    searched_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_search_history_searched_at
                ON search_history (searched_at DESC)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS recommendation_cache (
                    cache_key TEXT PRIMARY KEY,
                    scope TEXT NOT NULL,
                    context_hash TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    generated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT,
                    email_verified INTEGER NOT NULL DEFAULT 0,
                    email_verified_at TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    failed_login_attempts INTEGER NOT NULL DEFAULT 0,
                    locked_until TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_identities (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    provider_subject TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE (provider, provider_subject),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    refresh_token_hash TEXT NOT NULL UNIQUE,
                    remember_me INTEGER NOT NULL DEFAULT 0,
                    user_agent TEXT,
                    ip_address TEXT,
                    expires_at TEXT NOT NULL,
                    revoked_at TEXT,
                    created_at TEXT NOT NULL,
                    last_used_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_auth_sessions_user
                ON auth_sessions (user_id, revoked_at, expires_at DESC)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_tokens (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    purpose TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    consumed_at TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_auth_tokens_user_purpose
                ON auth_tokens (user_id, purpose, created_at DESC)
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS rate_limits (
                    rate_key TEXT PRIMARY KEY,
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    window_started_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_rate_limits_window
                ON rate_limits (window_started_at)
                """
            )
            self._migrate_legacy_ownership_schema(conn)

    @staticmethod
    def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
        rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        return {str(row["name"]) for row in rows}

    def _migrate_legacy_ownership_schema(self, conn: sqlite3.Connection) -> None:
        """Idempotently add user_id ownership columns & rebuild global cache/prefs without data loss."""
        if "user_id" not in self._table_columns(conn, "videos"):
            conn.execute(
                "ALTER TABLE videos ADD COLUMN user_id TEXT REFERENCES users(id) ON DELETE CASCADE"
            )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_videos_user_uploaded
            ON videos (user_id, uploaded_at DESC)
            """
        )

        for child_table in (
            "video_processing",
            "video_visual_analyses",
            "video_transcriptions",
            "video_recipes",
            "video_recipe_translations",
        ):
            if "user_id" not in self._table_columns(conn, child_table):
                conn.execute(
                    f"ALTER TABLE {child_table} ADD COLUMN user_id TEXT REFERENCES users(id) ON DELETE CASCADE"
                )
            conn.execute(
                f"CREATE INDEX IF NOT EXISTS idx_{child_table}_user ON {child_table} (user_id, video_id)"
            )

        pref_cols = self._table_columns(conn, "user_preferences")
        if "profile_key" in pref_cols and "user_id" not in pref_cols:
            conn.execute("ALTER TABLE user_preferences RENAME TO _legacy_user_preferences")
            conn.execute(
                """
                CREATE TABLE user_preferences (
                    user_id TEXT PRIMARY KEY,
                    preferences_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            legacy_count = conn.execute(
                "SELECT COUNT(*) FROM _legacy_user_preferences"
            ).fetchone()[0]
            if legacy_count == 0:
                conn.execute("DROP TABLE _legacy_user_preferences")

        if "user_id" not in self._table_columns(conn, "search_history"):
            conn.execute(
                "ALTER TABLE search_history ADD COLUMN user_id TEXT REFERENCES users(id) ON DELETE CASCADE"
            )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_search_history_user_time
            ON search_history (user_id, searched_at DESC, id DESC)
            """
        )

        cache_cols = self._table_columns(conn, "recommendation_cache")
        if "user_id" not in cache_cols:
            conn.execute(
                "ALTER TABLE recommendation_cache RENAME TO _legacy_recommendation_cache"
            )
            conn.execute(
                """
                CREATE TABLE recommendation_cache (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT,
                    cache_key TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    context_hash TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    generated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            conn.execute(
                """
                INSERT INTO recommendation_cache (
                    user_id, cache_key, scope, context_hash, provider, model_name,
                    payload_json, generated_at
                )
                SELECT NULL, cache_key, scope, context_hash, provider, model_name,
                       payload_json, generated_at
                FROM _legacy_recommendation_cache
                """
            )
            conn.execute("DROP TABLE _legacy_recommendation_cache")
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_rec_cache_user_key
            ON recommendation_cache (user_id, cache_key)
            WHERE user_id IS NOT NULL
            """
        )

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> VideoRecord:
        return VideoRecord(
            video_id=row["id"],
            user_id=row["user_id"],
            original_filename=row["original_filename"],
            storage_key=row["storage_key"],
            file_size_bytes=row["file_size_bytes"],
            mime_type=row["mime_type"],
            uploaded_at=datetime.fromisoformat(row["uploaded_at"]),
            status=VideoUploadStatus(row["status"]),
        )

    def create_video(self, record: VideoRecord) -> VideoRecord:
        """Insert a video metadata record into SQLite."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO videos (
                    id,
                    user_id,
                    original_filename,
                    storage_key,
                    file_size_bytes,
                    mime_type,
                    uploaded_at,
                    status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.video_id,
                    record.user_id,
                    record.original_filename,
                    record.storage_key,
                    record.file_size_bytes,
                    record.mime_type,
                    record.uploaded_at.isoformat(),
                    record.status.value,
                ),
            )
        return record

    def get_video(
        self, video_id: str, *, user_id: str | None = None
    ) -> VideoRecord | None:
        """Fetch a single video record by its UUID (and optional owner user_id)."""
        with self._connect() as conn:
            if user_id is not None:
                row = conn.execute(
                    """
                    SELECT id, user_id, original_filename, storage_key, file_size_bytes,
                           mime_type, uploaded_at, status
                    FROM videos
                    WHERE id = ? AND user_id = ?
                    """,
                    (video_id, user_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT id, user_id, original_filename, storage_key, file_size_bytes,
                           mime_type, uploaded_at, status
                    FROM videos
                    WHERE id = ?
                    """,
                    (video_id,),
                ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def delete_video(self, video_id: str, *, user_id: str) -> VideoRecord | None:
        """Delete a video strictly owned by user_id and return deleted metadata."""
        existing = self.get_video(video_id, user_id=user_id)
        if existing is None:
            return None
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM videos WHERE id = ? AND user_id = ?",
                (video_id, user_id),
            )
            if cur.rowcount == 0:
                return None
        return existing

    def list_videos(self, *, user_id: str, limit: int = 50) -> list[VideoRecord]:
        """Return recent uploaded video records for user_id ordered newest-first."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, user_id, original_filename, storage_key, file_size_bytes,
                       mime_type, uploaded_at, status
                FROM videos
                WHERE user_id = ?
                ORDER BY uploaded_at DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def update_video_status(self, video_id: str, status: VideoUploadStatus) -> None:
        """Update the high-level status column on the videos table."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE videos SET status = ? WHERE id = ?",
                (status.value, video_id),
            )

    @staticmethod
    def _row_to_processing(row: sqlite3.Row) -> MediaProcessingRecord:
        metadata = (
            VideoMetadata.model_validate_json(row["metadata_json"])
            if row["metadata_json"]
            else None
        )
        audio = (
            AudioExtractionResult.model_validate_json(row["audio_json"])
            if row["audio_json"]
            else None
        )
        raw_frames = json.loads(row["frames_json"] or "[]")
        frames = [ExtractedFrame.model_validate(item) for item in raw_frames]
        return MediaProcessingRecord(
            video_id=row["video_id"],
            status=MediaProcessingStatus(row["status"]),
            started_at=(
                datetime.fromisoformat(row["started_at"]) if row["started_at"] else None
            ),
            completed_at=(
                datetime.fromisoformat(row["completed_at"])
                if row["completed_at"]
                else None
            ),
            error_code=row["error_code"],
            error_message=row["error_message"],
            metadata=metadata,
            audio=audio,
            frames=frames,
        )

    def upsert_processing(self, record: MediaProcessingRecord) -> MediaProcessingRecord:
        """Insert or update media processing metadata for a video."""
        metadata_json = record.metadata.model_dump_json() if record.metadata else None
        audio_json = record.audio.model_dump_json() if record.audio else None
        frames_json = json.dumps([frame.model_dump() for frame in record.frames])

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_processing (
                    video_id,
                    status,
                    started_at,
                    completed_at,
                    error_code,
                    error_message,
                    metadata_json,
                    audio_json,
                    frames_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id) DO UPDATE SET
                    status = excluded.status,
                    started_at = excluded.started_at,
                    completed_at = excluded.completed_at,
                    error_code = excluded.error_code,
                    error_message = excluded.error_message,
                    metadata_json = excluded.metadata_json,
                    audio_json = excluded.audio_json,
                    frames_json = excluded.frames_json
                """,
                (
                    record.video_id,
                    record.status.value,
                    record.started_at.isoformat() if record.started_at else None,
                    record.completed_at.isoformat() if record.completed_at else None,
                    record.error_code,
                    record.error_message,
                    metadata_json,
                    audio_json,
                    frames_json,
                ),
            )
            conn.execute(
                "UPDATE video_processing SET user_id = (SELECT user_id FROM videos WHERE id = ?) WHERE video_id = ?",
                (record.video_id, record.video_id),
            )
        return record
    def get_processing(self, video_id: str) -> MediaProcessingRecord | None:
        """Retrieve media processing metadata for a video, or None if not started."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT video_id, status, started_at, completed_at,
                       error_code, error_message, metadata_json, audio_json, frames_json
                FROM video_processing
                WHERE video_id = ?
                """,
                (video_id,),
            ).fetchone()
        return self._row_to_processing(row) if row is not None else None

    @staticmethod
    def _row_to_transcription(row: sqlite3.Row) -> TranscriptionRecord:
        detected_languages = json.loads(row["detected_languages_json"] or "[]")
        raw_segments = json.loads(row["segments_json"] or "[]")
        segments = [TranscriptSegment.model_validate(item) for item in raw_segments]
        return TranscriptionRecord(
            video_id=row["video_id"],
            provider=row["provider"],
            job_name=row["job_name"],
            status=TranscriptionStatus(row["status"]),
            requested_language_mode=row["requested_language_mode"],
            detected_language=row["detected_language"],
            detected_languages=detected_languages,
            average_confidence=row["average_confidence"],
            transcript_text=row["transcript_text"],
            segments=segments,
            language_limitations_note=row["language_limitations_note"],
            started_at=(
                datetime.fromisoformat(row["started_at"]) if row["started_at"] else None
            ),
            completed_at=(
                datetime.fromisoformat(row["completed_at"])
                if row["completed_at"]
                else None
            ),
            error_code=row["error_code"],
            error_message=row["error_message"],
        )

    def upsert_transcription(
        self, record: TranscriptionRecord
    ) -> TranscriptionRecord:
        """Insert or update speech-to-text transcription metadata and transcript."""
        detected_languages_json = json.dumps(record.detected_languages)
        segments_json = json.dumps([seg.model_dump() for seg in record.segments])

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_transcriptions (
                    video_id,
                    provider,
                    job_name,
                    status,
                    requested_language_mode,
                    detected_language,
                    detected_languages_json,
                    average_confidence,
                    transcript_text,
                    segments_json,
                    language_limitations_note,
                    started_at,
                    completed_at,
                    error_code,
                    error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id) DO UPDATE SET
                    provider = excluded.provider,
                    job_name = excluded.job_name,
                    status = excluded.status,
                    requested_language_mode = excluded.requested_language_mode,
                    detected_language = excluded.detected_language,
                    detected_languages_json = excluded.detected_languages_json,
                    average_confidence = excluded.average_confidence,
                    transcript_text = excluded.transcript_text,
                    segments_json = excluded.segments_json,
                    language_limitations_note = excluded.language_limitations_note,
                    started_at = excluded.started_at,
                    completed_at = excluded.completed_at,
                    error_code = excluded.error_code,
                    error_message = excluded.error_message
                """,
                (
                    record.video_id,
                    record.provider,
                    record.job_name,
                    record.status.value,
                    record.requested_language_mode,
                    record.detected_language,
                    detected_languages_json,
                    record.average_confidence,
                    record.transcript_text,
                    segments_json,
                    record.language_limitations_note,
                    record.started_at.isoformat() if record.started_at else None,
                    record.completed_at.isoformat() if record.completed_at else None,
                    record.error_code,
                    record.error_message,
                ),
            )
            conn.execute(
                "UPDATE video_transcriptions SET user_id = (SELECT user_id FROM videos WHERE id = ?) WHERE video_id = ?",
                (record.video_id, record.video_id),
            )
        return record
    def get_transcription(self, video_id: str) -> TranscriptionRecord | None:
        """Retrieve transcription record for a video, or None if never started."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT video_id, provider, job_name, status, requested_language_mode,
                       detected_language, detected_languages_json, average_confidence,
                       transcript_text, segments_json, language_limitations_note,
                       started_at, completed_at, error_code, error_message
                FROM video_transcriptions
                WHERE video_id = ?
                """,
                (video_id,),
            ).fetchone()
        return self._row_to_transcription(row) if row is not None else None

    @staticmethod
    def _row_to_visual_analysis(row: sqlite3.Row) -> VisualAnalysisRecord:
        raw_results = json.loads(row["results_json"] or "[]")
        results = [FrameVisualAnalysis.model_validate(item) for item in raw_results]
        return VisualAnalysisRecord(
            video_id=row["video_id"],
            analysis_id=row["analysis_id"],
            provider=row["provider"],
            model_name=row["model_name"],
            status=VisualAnalysisStatus(row["status"]),
            total_frames=row["total_frames"],
            analyzed_frame_count=row["analyzed_frame_count"],
            results=results,
            started_at=(
                datetime.fromisoformat(row["started_at"]) if row["started_at"] else None
            ),
            completed_at=(
                datetime.fromisoformat(row["completed_at"])
                if row["completed_at"]
                else None
            ),
            error_code=row["error_code"],
            error_message=row["error_message"],
        )

    def upsert_visual_analysis(
        self, record: VisualAnalysisRecord
    ) -> VisualAnalysisRecord:
        """Insert or update visual analysis results without creating duplicates."""
        results_json = json.dumps([item.model_dump() for item in record.results])

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_visual_analyses (
                    video_id,
                    analysis_id,
                    provider,
                    model_name,
                    status,
                    total_frames,
                    analyzed_frame_count,
                    results_json,
                    started_at,
                    completed_at,
                    error_code,
                    error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id) DO UPDATE SET
                    analysis_id = excluded.analysis_id,
                    provider = excluded.provider,
                    model_name = excluded.model_name,
                    status = excluded.status,
                    total_frames = excluded.total_frames,
                    analyzed_frame_count = excluded.analyzed_frame_count,
                    results_json = excluded.results_json,
                    started_at = excluded.started_at,
                    completed_at = excluded.completed_at,
                    error_code = excluded.error_code,
                    error_message = excluded.error_message
                """,
                (
                    record.video_id,
                    record.analysis_id,
                    record.provider,
                    record.model_name,
                    record.status.value,
                    record.total_frames,
                    record.analyzed_frame_count,
                    results_json,
                    record.started_at.isoformat() if record.started_at else None,
                    record.completed_at.isoformat() if record.completed_at else None,
                    record.error_code,
                    record.error_message,
                ),
            )
            conn.execute(
                "UPDATE video_visual_analyses SET user_id = (SELECT user_id FROM videos WHERE id = ?) WHERE video_id = ?",
                (record.video_id, record.video_id),
            )
        return record
    def get_visual_analysis(self, video_id: str) -> VisualAnalysisRecord | None:
        """Retrieve visual analysis record for a video, or None if not started."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT video_id, analysis_id, provider, model_name, status,
                       total_frames, analyzed_frame_count, results_json,
                       started_at, completed_at, error_code, error_message
                FROM video_visual_analyses
                WHERE video_id = ?
                """,
                (video_id,),
            ).fetchone()
        return self._row_to_visual_analysis(row) if row is not None else None

    @staticmethod
    def _row_to_recipe(row: sqlite3.Row) -> RecipeSynthesisRecord:
        recipe = (
            SynthesizedRecipePayload.model_validate_json(row["recipe_json"])
            if row["recipe_json"]
            else None
        )
        return RecipeSynthesisRecord(
            video_id=row["video_id"],
            recipe_id=row["recipe_id"],
            provider=row["provider"],
            model_name=row["model_name"],
            status=RecipeSynthesisStatus(row["status"]),
            audio_included=bool(row["audio_included"]),
            visual_frames_used=row["visual_frames_used"],
            recipe=recipe,
            started_at=(
                datetime.fromisoformat(row["started_at"]) if row["started_at"] else None
            ),
            completed_at=(
                datetime.fromisoformat(row["completed_at"])
                if row["completed_at"]
                else None
            ),
            error_code=row["error_code"],
            error_message=row["error_message"],
        )

    def upsert_recipe(self, record: RecipeSynthesisRecord) -> RecipeSynthesisRecord:
        """Insert or update synthesized recipe record without creating duplicates."""
        recipe_json = record.recipe.model_dump_json() if record.recipe else None

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_recipes (
                    video_id,
                    recipe_id,
                    provider,
                    model_name,
                    status,
                    audio_included,
                    visual_frames_used,
                    recipe_json,
                    started_at,
                    completed_at,
                    error_code,
                    error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id) DO UPDATE SET
                    recipe_id = excluded.recipe_id,
                    provider = excluded.provider,
                    model_name = excluded.model_name,
                    status = excluded.status,
                    audio_included = excluded.audio_included,
                    visual_frames_used = excluded.visual_frames_used,
                    recipe_json = excluded.recipe_json,
                    started_at = excluded.started_at,
                    completed_at = excluded.completed_at,
                    error_code = excluded.error_code,
                    error_message = excluded.error_message
                """,
                (
                    record.video_id,
                    record.recipe_id,
                    record.provider,
                    record.model_name,
                    record.status.value,
                    1 if record.audio_included else 0,
                    record.visual_frames_used,
                    recipe_json,
                    record.started_at.isoformat() if record.started_at else None,
                    record.completed_at.isoformat() if record.completed_at else None,
                    record.error_code,
                    record.error_message,
                ),
            )
            conn.execute(
                "UPDATE video_recipes SET user_id = (SELECT user_id FROM videos WHERE id = ?) WHERE video_id = ?",
                (record.video_id, record.video_id),
            )
        return record
    def get_recipe(self, video_id: str) -> RecipeSynthesisRecord | None:
        """Retrieve synthesized recipe record for a video, or None if not started."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT video_id, recipe_id, provider, model_name, status,
                       audio_included, visual_frames_used, recipe_json,
                       started_at, completed_at, error_code, error_message
                FROM video_recipes
                WHERE video_id = ?
                """,
                (video_id,),
            ).fetchone()
        return self._row_to_recipe(row) if row is not None else None

    @staticmethod
    def _row_to_recipe_translation(row: sqlite3.Row) -> RecipeTranslationRecord:
        return RecipeTranslationRecord(
            video_id=row["video_id"],
            source_recipe_id=row["source_recipe_id"],
            target_language=row["target_language"],
            language_label=row["language_label"],
            provider=row["provider"],
            model_name=row["model_name"],
            recipe=SynthesizedRecipePayload.model_validate_json(row["recipe_json"]),
            translated_at=datetime.fromisoformat(row["translated_at"]),
        )

    def upsert_recipe_translation(
        self, record: RecipeTranslationRecord
    ) -> RecipeTranslationRecord:
        """Insert or update cached translated recipe keyed by (video_id, target_language)."""
        recipe_json = record.recipe.model_dump_json()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_recipe_translations (
                    video_id,
                    target_language,
                    source_recipe_id,
                    language_label,
                    provider,
                    model_name,
                    recipe_json,
                    translated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id, target_language) DO UPDATE SET
                    source_recipe_id = excluded.source_recipe_id,
                    language_label = excluded.language_label,
                    provider = excluded.provider,
                    model_name = excluded.model_name,
                    recipe_json = excluded.recipe_json,
                    translated_at = excluded.translated_at
                """,
                (
                    record.video_id,
                    record.target_language,
                    record.source_recipe_id,
                    record.language_label,
                    record.provider,
                    record.model_name,
                    recipe_json,
                    record.translated_at.isoformat(),
                ),
            )
            conn.execute(
                "UPDATE video_recipe_translations SET user_id = (SELECT user_id FROM videos WHERE id = ?) WHERE video_id = ? AND target_language = ?",
                (record.video_id, record.video_id, record.target_language),
            )
        return record
    def get_recipe_translation(
        self, video_id: str, target_language: str
    ) -> RecipeTranslationRecord | None:
        """Retrieve cached translated recipe for (video_id, target_language), or None."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT video_id, source_recipe_id, target_language, language_label,
                       provider, model_name, recipe_json, translated_at
                FROM video_recipe_translations
                WHERE video_id = ? AND target_language = ?
                """,
                (video_id, target_language),
            ).fetchone()
        return self._row_to_recipe_translation(row) if row is not None else None

    def get_dashboard_summary_counts(self, *, user_id: str) -> dict[str, int]:
        """Compute aggregate dashboard counters strictly for the authenticated user_id."""
        with self._connect() as conn:
            total_uploaded = conn.execute(
                "SELECT COUNT(*) FROM videos WHERE user_id = ?",
                (user_id,),
            ).fetchone()[0]
            total_analyzed = conn.execute(
                """
                SELECT COUNT(*)
                FROM videos v
                INNER JOIN video_visual_analyses va ON va.video_id = v.id
                WHERE v.user_id = ? AND va.status = 'completed'
                """,
                (user_id,),
            ).fetchone()[0]
            total_recipes = conn.execute(
                """
                SELECT COUNT(*)
                FROM videos v
                INNER JOIN video_recipes r ON r.video_id = v.id
                WHERE v.user_id = ? AND r.status = 'completed'
                """,
                (user_id,),
            ).fetchone()[0]
            incomplete_or_failed = conn.execute(
                """
                SELECT COUNT(*)
                FROM videos v
                LEFT JOIN video_recipes r ON r.video_id = v.id
                WHERE v.user_id = ? AND (r.status IS NULL OR r.status != 'completed')
                """,
                (user_id,),
            ).fetchone()[0]
            total_translations = conn.execute(
                """
                SELECT COUNT(*)
                FROM video_recipe_translations t
                INNER JOIN videos v ON v.id = t.video_id
                INNER JOIN video_recipes r
                    ON r.video_id = t.video_id AND r.recipe_id = t.source_recipe_id
                WHERE v.user_id = ?
                """,
                (user_id,),
            ).fetchone()[0]
        return {
            "total_videos_uploaded": int(total_uploaded),
            "total_videos_analyzed": int(total_analyzed),
            "total_recipes_generated": int(total_recipes),
            "incomplete_or_failed_count": int(incomplete_or_failed),
            "total_translations_cached": int(total_translations),
        }

    def list_dashboard_activity_rows(
        self,
        *,
        user_id: str,
        limit: int = 12,
        offset: int = 0,
        search: str | None = None,
        status_filter: str | None = None,
    ) -> tuple[list[dict], int]:
        """Return paginated joined history rows strictly scoped to user_id."""
        where_clauses: list[str] = ["v.user_id = ?"]
        params: list[object] = [user_id]

        cleaned_search = (search or "").strip()
        if cleaned_search:
            like_term = f"%{cleaned_search.lower()}%"
            where_clauses.append(
                "(LOWER(v.original_filename) LIKE ? OR LOWER(COALESCE(json_extract(r.recipe_json, '$.dish_title'), '')) LIKE ?)"
            )
            params.extend([like_term, like_term])

        cleaned_filter = (status_filter or "").strip().lower()
        if cleaned_filter == "recipe_generated":
            where_clauses.append("r.status = 'completed'")
        elif cleaned_filter == "failed":
            where_clauses.append(
                "(v.status = 'failed' OR p.status = 'failed' OR va.status = 'failed' OR r.status = 'failed')"
            )
        elif cleaned_filter == "in_progress":
            where_clauses.append(
                """
                (
                    p.status IN ('queued', 'probing', 'extracting_audio', 'sampling_frames')
                    OR va.status IN ('queued', 'analyzing_frames')
                    OR tr.status IN ('queued', 'in_progress')
                    OR r.status IN ('queued', 'synthesizing')
                )
                """
            )
        elif cleaned_filter == "uploaded":
            where_clauses.append(
                """
                (
                    (p.status IS NULL OR p.status = 'not_started')
                    AND (va.status IS NULL OR va.status = 'not_started')
                    AND (r.status IS NULL OR r.status = 'not_started')
                    AND v.status != 'failed'
                )
                """
            )

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        base_from = f"""
            FROM videos v
            LEFT JOIN video_processing p ON p.video_id = v.id
            LEFT JOIN video_visual_analyses va ON va.video_id = v.id
            LEFT JOIN video_transcriptions tr ON tr.video_id = v.id
            LEFT JOIN video_recipes r ON r.video_id = v.id
            {where_sql}
        """

        with self._connect() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) {base_from}",
                params,
            ).fetchone()[0]

            rows = conn.execute(
                f"""
                SELECT
                    v.id AS video_id,
                    v.original_filename AS original_filename,
                    v.mime_type AS mime_type,
                    v.file_size_bytes AS file_size_bytes,
                    v.uploaded_at AS uploaded_at,
                    v.status AS upload_status,
                    p.status AS processing_status,
                    p.metadata_json AS metadata_json,
                    p.frames_json AS frames_json,
                    va.status AS visual_analysis_status,
                    va.analyzed_frame_count AS analyzed_frame_count,
                    tr.status AS transcription_status,
                    r.status AS recipe_status,
                    r.recipe_id AS recipe_id,
                    r.recipe_json AS recipe_json
                {base_from}
                ORDER BY v.uploaded_at DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()

            video_ids = [row["video_id"] for row in rows]
            translations_by_video: dict[str, list[tuple[str, str]]] = {}
            if video_ids:
                placeholders = ",".join("?" for _ in video_ids)
                trans_rows = conn.execute(
                    f"""
                    SELECT video_id, target_language, source_recipe_id, translated_at
                    FROM video_recipe_translations
                    WHERE video_id IN ({placeholders})
                    ORDER BY translated_at DESC
                    """,
                    video_ids,
                ).fetchall()
                for tr_row in trans_rows:
                    translations_by_video.setdefault(tr_row["video_id"], []).append(
                        (tr_row["target_language"], tr_row["source_recipe_id"])
                    )

        items: list[dict] = []
        for row in rows:
            recipe_id = row["recipe_id"]
            valid_langs: list[str] = []
            if recipe_id and row["recipe_status"] == "completed":
                valid_langs = [
                    lang
                    for lang, src_id in translations_by_video.get(row["video_id"], [])
                    if src_id == recipe_id
                ]
            items.append(
                {
                    **dict(row),
                    "cached_languages": valid_langs,
                }
            )
        return items, int(total)

    def get_preferences(self, *, user_id: str) -> CulinaryPreferences:
        """Retrieve saved explicit dietary preferences for user_id, or empty defaults."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT preferences_json, updated_at
                FROM user_preferences
                WHERE user_id = ?
                """,
                (user_id,),
            ).fetchone()
        if row is None:
            return CulinaryPreferences()
        prefs = CulinaryPreferences.model_validate_json(row["preferences_json"])
        if row["updated_at"]:
            prefs.updated_at = datetime.fromisoformat(row["updated_at"])
        return prefs

    def upsert_preferences(
        self, preferences: CulinaryPreferences, *, user_id: str
    ) -> CulinaryPreferences:
        """Persist explicit dietary tags, exclusions, and cuisines for user_id."""
        now = preferences.updated_at or datetime.now(timezone.utc)
        payload = CulinaryPreferences(
            dietary_tags=preferences.dietary_tags,
            excluded_ingredients=preferences.excluded_ingredients,
            preferred_cuisines=preferences.preferred_cuisines,
            updated_at=now,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_preferences (user_id, preferences_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    preferences_json = excluded.preferences_json,
                    updated_at = excluded.updated_at
                """,
                (user_id, payload.model_dump_json(), now.isoformat()),
            )
        return payload

    def clear_preferences(self, *, user_id: str) -> CulinaryPreferences:
        """Delete stored preferences for user_id and return empty defaults."""
        with self._connect() as conn:
            conn.execute("DELETE FROM user_preferences WHERE user_id = ?", (user_id,))
        return CulinaryPreferences()

    def record_search(
        self, query: str, searched_at: datetime, *, user_id: str
    ) -> SearchHistoryRecord:
        """Record an authentic search query issued inside the app for user_id."""
        cleaned = query.strip()
        normalized = cleaned.lower()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO search_history (user_id, query, normalized_query, searched_at)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, cleaned, normalized, searched_at.isoformat()),
            )
        return SearchHistoryRecord(
            user_id=user_id,
            query=cleaned,
            normalized_query=normalized,
            searched_at=searched_at,
        )

    def list_recent_searches(
        self, *, user_id: str, limit: int = 20
    ) -> list[SearchHistoryRecord]:
        """Return newest recorded search queries scoped strictly to user_id."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT user_id, query, normalized_query, searched_at
                FROM search_history
                WHERE user_id = ?
                ORDER BY searched_at DESC, id DESC
                LIMIT ?
                """,
                (user_id, limit),
            ).fetchall()
        return [
            SearchHistoryRecord(
                user_id=row["user_id"],
                query=row["query"],
                normalized_query=row["normalized_query"],
                searched_at=datetime.fromisoformat(row["searched_at"]),
            )
            for row in rows
        ]

    def list_usable_recommendation_inputs(self, *, user_id: str) -> list[dict]:
        """Fetch ALL successfully analyzed videos/recipes/ingredients owned by user_id."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    v.id AS video_id,
                    v.original_filename AS original_filename,
                    v.uploaded_at AS uploaded_at,
                    v.status AS upload_status,
                    va.analysis_id AS analysis_id,
                    va.status AS visual_status,
                    va.results_json AS visual_results_json,
                    va.completed_at AS visual_completed_at,
                    r.recipe_id AS recipe_id,
                    r.status AS recipe_status,
                    r.recipe_json AS recipe_json,
                    r.completed_at AS recipe_completed_at
                FROM videos v
                LEFT JOIN video_visual_analyses va ON va.video_id = v.id
                LEFT JOIN video_recipes r ON r.video_id = v.id
                WHERE v.user_id = ?
                  AND v.status != 'failed'
                  AND (va.status = 'completed' OR r.status = 'completed')
                ORDER BY v.uploaded_at DESC
                """,
                (user_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_recommendation_cache(
        self, cache_key: str, *, user_id: str
    ) -> RecommendationCacheRecord | None:
        """Retrieve cached recommendation payload by (user_id, cache_key), or None."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT payload_json
                FROM recommendation_cache
                WHERE user_id = ? AND cache_key = ?
                """,
                (user_id, cache_key),
            ).fetchone()
        if row is None:
            return None
        return RecommendationCacheRecord.model_validate_json(row["payload_json"])

    def upsert_recommendation_cache(
        self, record: RecommendationCacheRecord, *, user_id: str
    ) -> RecommendationCacheRecord:
        """Insert or update cached recommendations scoped strictly by (user_id, cache_key)."""
        payload_record = record.model_copy(update={"user_id": user_id})
        payload_json = payload_record.model_dump_json()
        with self._connect() as conn:
            existing = conn.execute(
                """
                SELECT id FROM recommendation_cache
                WHERE user_id = ? AND cache_key = ?
                """,
                (user_id, record.cache_key),
            ).fetchone()
            if existing is not None:
                conn.execute(
                    """
                    UPDATE recommendation_cache
                    SET scope = ?, context_hash = ?, provider = ?, model_name = ?,
                        payload_json = ?, generated_at = ?
                    WHERE id = ?
                    """,
                    (
                        record.scope,
                        record.context_hash,
                        record.provider,
                        record.model_name,
                        payload_json,
                        record.generated_at.isoformat(),
                        existing["id"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO recommendation_cache (
                        user_id, cache_key, scope, context_hash, provider, model_name,
                        payload_json, generated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        record.cache_key,
                        record.scope,
                        record.context_hash,
                        record.provider,
                        record.model_name,
                        payload_json,
                        record.generated_at.isoformat(),
                    ),
                )
        return payload_record

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> UserRecord:
        return UserRecord(
            user_id=row["id"],
            full_name=row["full_name"],
            email=row["email"],
            password_hash=row["password_hash"],
            email_verified=bool(row["email_verified"]),
            email_verified_at=(
                datetime.fromisoformat(row["email_verified_at"])
                if row["email_verified_at"]
                else None
            ),
            is_active=bool(row["is_active"]),
            failed_login_attempts=int(row["failed_login_attempts"] or 0),
            locked_until=(
                datetime.fromisoformat(row["locked_until"])
                if row["locked_until"]
                else None
            ),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    @staticmethod
    def _row_to_session(row: sqlite3.Row) -> AuthSessionRecord:
        return AuthSessionRecord(
            session_id=row["id"],
            user_id=row["user_id"],
            refresh_token_hash=row["refresh_token_hash"],
            remember_me=bool(row["remember_me"]),
            user_agent=row["user_agent"],
            ip_address=row["ip_address"],
            expires_at=datetime.fromisoformat(row["expires_at"]),
            revoked_at=(
                datetime.fromisoformat(row["revoked_at"])
                if row["revoked_at"]
                else None
            ),
            created_at=datetime.fromisoformat(row["created_at"]),
            last_used_at=datetime.fromisoformat(row["last_used_at"]),
        )

    @staticmethod
    def _row_to_token(row: sqlite3.Row) -> AuthTokenRecord:
        return AuthTokenRecord(
            token_id=row["id"],
            user_id=row["user_id"],
            token_hash=row["token_hash"],
            purpose=AuthTokenPurpose(row["purpose"]),
            expires_at=datetime.fromisoformat(row["expires_at"]),
            consumed_at=(
                datetime.fromisoformat(row["consumed_at"])
                if row["consumed_at"]
                else None
            ),
            created_at=datetime.fromisoformat(row["created_at"]),
        )

    def create_user(
        self,
        record: UserRecord,
        *,
        provider: str = "local",
        provider_subject: str | None = None,
    ) -> UserRecord:
        """Persist a new user and its provider identity link atomically."""
        subject = provider_subject or record.user_id
        identity_id = f"{provider}:{subject}"
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO users (
                        id, full_name, email, password_hash, email_verified,
                        email_verified_at, is_active, failed_login_attempts,
                        locked_until, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record.user_id,
                        record.full_name,
                        record.email,
                        record.password_hash,
                        1 if record.email_verified else 0,
                        record.email_verified_at.isoformat()
                        if record.email_verified_at
                        else None,
                        1 if record.is_active else 0,
                        record.failed_login_attempts,
                        record.locked_until.isoformat() if record.locked_until else None,
                        record.created_at.isoformat(),
                        record.updated_at.isoformat(),
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO auth_identities (id, user_id, provider, provider_subject, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        identity_id,
                        record.user_id,
                        provider,
                        subject,
                        record.created_at.isoformat(),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise DuplicateRecordError(
                "An account with this email address already exists.",
                code="email_already_registered",
            ) from exc
        return record

    def get_user_by_id(self, user_id: str) -> UserRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return self._row_to_user(row) if row is not None else None

    def get_user_by_email(self, email: str) -> UserRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = LOWER(?)",
                (email.strip(),),
            ).fetchone()
        return self._row_to_user(row) if row is not None else None

    def get_primary_provider_for_user(self, user_id: str) -> str:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT provider FROM auth_identities
                WHERE user_id = ?
                ORDER BY created_at ASC
                LIMIT 1
                """,
                (user_id,),
            ).fetchone()
        return str(row["provider"]) if row is not None else "local"

    def record_failed_login(
        self,
        user_id: str,
        *,
        attempts: int,
        locked_until: datetime | None,
        updated_at: datetime,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET failed_login_attempts = ?,
                    locked_until = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    attempts,
                    locked_until.isoformat() if locked_until else None,
                    updated_at.isoformat(),
                    user_id,
                ),
            )

    def reset_login_failures(
        self,
        user_id: str,
        *,
        updated_at: datetime,
        new_password_hash: str | None = None,
    ) -> None:
        with self._connect() as conn:
            if new_password_hash is not None:
                conn.execute(
                    """
                    UPDATE users
                    SET failed_login_attempts = 0,
                        locked_until = NULL,
                        password_hash = ?,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (new_password_hash, updated_at.isoformat(), user_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE users
                    SET failed_login_attempts = 0,
                        locked_until = NULL,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (updated_at.isoformat(), user_id),
                )

    def mark_user_verified(
        self, user_id: str, *, verified_at: datetime
    ) -> UserRecord | None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET email_verified = 1,
                    email_verified_at = COALESCE(email_verified_at, ?),
                    updated_at = ?
                WHERE id = ?
                """,
                (verified_at.isoformat(), verified_at.isoformat(), user_id),
            )
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return self._row_to_user(row) if row is not None else None

    def update_user_password(
        self, user_id: str, *, password_hash: str, updated_at: datetime
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET password_hash = ?,
                    failed_login_attempts = 0,
                    locked_until = NULL,
                    updated_at = ?
                WHERE id = ?
                """,
                (password_hash, updated_at.isoformat(), user_id),
            )

    def create_auth_token(self, record: AuthTokenRecord) -> AuthTokenRecord:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE auth_tokens
                SET consumed_at = ?
                WHERE user_id = ? AND purpose = ? AND consumed_at IS NULL
                """,
                (
                    record.created_at.isoformat(),
                    record.user_id,
                    record.purpose.value,
                ),
            )
            conn.execute(
                """
                INSERT INTO auth_tokens (
                    id, user_id, token_hash, purpose, expires_at, consumed_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.token_id,
                    record.user_id,
                    record.token_hash,
                    record.purpose.value,
                    record.expires_at.isoformat(),
                    record.consumed_at.isoformat() if record.consumed_at else None,
                    record.created_at.isoformat(),
                ),
            )
        return record

    def get_auth_token_by_hash(
        self, token_hash: str, purpose: AuthTokenPurpose
    ) -> AuthTokenRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM auth_tokens
                WHERE token_hash = ? AND purpose = ?
                """,
                (token_hash, purpose.value),
            ).fetchone()
        return self._row_to_token(row) if row is not None else None

    def consume_auth_token(self, token_id: str, *, consumed_at: datetime) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE auth_tokens
                SET consumed_at = ?
                WHERE id = ? AND consumed_at IS NULL
                """,
                (consumed_at.isoformat(), token_id),
            )
        return cur.rowcount == 1

    def create_auth_session(self, record: AuthSessionRecord) -> AuthSessionRecord:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO auth_sessions (
                    id, user_id, refresh_token_hash, remember_me,
                    user_agent, ip_address, expires_at, revoked_at,
                    created_at, last_used_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.session_id,
                    record.user_id,
                    record.refresh_token_hash,
                    1 if record.remember_me else 0,
                    record.user_agent,
                    record.ip_address,
                    record.expires_at.isoformat(),
                    record.revoked_at.isoformat() if record.revoked_at else None,
                    record.created_at.isoformat(),
                    record.last_used_at.isoformat(),
                ),
            )
        return record

    def get_auth_session_by_id(self, session_id: str) -> AuthSessionRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM auth_sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
        return self._row_to_session(row) if row is not None else None

    def get_auth_session_by_refresh_hash(
        self, refresh_token_hash: str
    ) -> AuthSessionRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM auth_sessions WHERE refresh_token_hash = ?",
                (refresh_token_hash,),
            ).fetchone()
        return self._row_to_session(row) if row is not None else None

    def rotate_auth_session(
        self,
        session_id: str,
        *,
        expected_refresh_hash: str,
        new_refresh_hash: str,
        new_expires_at: datetime,
        last_used_at: datetime,
    ) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE auth_sessions
                SET refresh_token_hash = ?,
                    expires_at = ?,
                    last_used_at = ?
                WHERE id = ?
                  AND refresh_token_hash = ?
                  AND revoked_at IS NULL
                """,
                (
                    new_refresh_hash,
                    new_expires_at.isoformat(),
                    last_used_at.isoformat(),
                    session_id,
                    expected_refresh_hash,
                ),
            )
        return cur.rowcount == 1

    def revoke_auth_session(self, session_id: str, *, revoked_at: datetime) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE auth_sessions
                SET revoked_at = COALESCE(revoked_at, ?)
                WHERE id = ?
                """,
                (revoked_at.isoformat(), session_id),
            )

    def revoke_all_user_sessions(self, user_id: str, *, revoked_at: datetime) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE auth_sessions
                SET revoked_at = COALESCE(revoked_at, ?)
                WHERE user_id = ? AND revoked_at IS NULL
                """,
                (revoked_at.isoformat(), user_id),
            )

    def get_user_by_identity(
        self, provider: str, provider_subject: str
    ) -> UserRecord | None:
        """Look up canonical user record by external provider & subject (e.g. Firebase UID)."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.*
                FROM users u
                INNER JOIN auth_identities ai ON ai.user_id = u.id
                WHERE ai.provider = ? AND ai.provider_subject = ?
                """,
                (provider, provider_subject),
            ).fetchone()
        return self._row_to_user(row) if row is not None else None

    def link_auth_identity(
        self,
        *,
        user_id: str,
        provider: str,
        provider_subject: str,
        created_at: datetime,
    ) -> None:
        """Link an external provider subject to an existing canonical user."""
        identity_id = f"{provider}:{provider_subject}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO auth_identities (
                    id, user_id, provider, provider_subject, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    identity_id,
                    user_id,
                    provider,
                    provider_subject,
                    created_at.isoformat(),
                ),
            )

    def assign_legacy_records_to_owner(self, owner_user_id: str) -> dict[str, int]:
        """Atomically assign all legacy unassigned (user_id IS NULL) records to owner_user_id."""
        updated_counts: dict[str, int] = {}
        with self._connect() as conn:
            owner_exists = conn.execute(
                "SELECT 1 FROM users WHERE id = ?",
                (owner_user_id,),
            ).fetchone()
            if owner_exists is None:
                raise ValueError(f"Target owner user '{owner_user_id}' does not exist.")

            cur = conn.execute(
                "UPDATE videos SET user_id = ? WHERE user_id IS NULL",
                (owner_user_id,),
            )
            updated_counts["videos"] = int(cur.rowcount)

            for child_table in (
                "video_processing",
                "video_visual_analyses",
                "video_transcriptions",
                "video_recipes",
                "video_recipe_translations",
            ):
                c = conn.execute(
                    f"""
                    UPDATE {child_table}
                    SET user_id = (SELECT v.user_id FROM videos v WHERE v.id = {child_table}.video_id)
                    WHERE user_id IS NULL
                    """
                )
                updated_counts[child_table] = int(c.rowcount)

            s_cur = conn.execute(
                "UPDATE search_history SET user_id = ? WHERE user_id IS NULL",
                (owner_user_id,),
            )
            updated_counts["search_history"] = int(s_cur.rowcount)

            # Assign legacy recommendation_cache entries only if owner doesn't already have that cache_key
            legacy_cache_rows = conn.execute(
                "SELECT id, cache_key FROM recommendation_cache WHERE user_id IS NULL"
            ).fetchall()
            assigned_cache = 0
            for crow in legacy_cache_rows:
                conflict = conn.execute(
                    "SELECT 1 FROM recommendation_cache WHERE user_id = ? AND cache_key = ?",
                    (owner_user_id, crow["cache_key"]),
                ).fetchone()
                if conflict is None:
                    conn.execute(
                        "UPDATE recommendation_cache SET user_id = ? WHERE id = ?",
                        (owner_user_id, crow["id"]),
                    )
                    assigned_cache += 1
            updated_counts["recommendation_cache"] = assigned_cache

            # Preserve any _legacy_user_preferences if present and owner has none
            has_legacy_prefs = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='_legacy_user_preferences'"
            ).fetchone()
            if has_legacy_prefs is not None:
                legacy_pref = conn.execute(
                    "SELECT preferences_json, updated_at FROM _legacy_user_preferences LIMIT 1"
                ).fetchone()
                if legacy_pref is not None:
                    existing_owner_pref = conn.execute(
                        "SELECT 1 FROM user_preferences WHERE user_id = ?",
                        (owner_user_id,),
                    ).fetchone()
                    if existing_owner_pref is None:
                        conn.execute(
                            """
                            INSERT INTO user_preferences (user_id, preferences_json, updated_at)
                            VALUES (?, ?, ?)
                            """,
                            (
                                owner_user_id,
                                legacy_pref["preferences_json"],
                                legacy_pref["updated_at"],
                            ),
                        )
                        updated_counts["user_preferences"] = 1
                conn.execute("DROP TABLE _legacy_user_preferences")

        return updated_counts

    def check_rate_limit(
        self,
        rate_key: str,
        *,
        max_attempts: int,
        window_seconds: int,
        now: datetime,
    ) -> tuple[bool, int]:
        """Return (is_limited, retry_after_seconds) without incrementing."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT attempt_count, window_started_at FROM rate_limits WHERE rate_key = ?",
                (rate_key,),
            ).fetchone()
        if row is None:
            return False, 0
        started = datetime.fromisoformat(row["window_started_at"])
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        expires_at = started + timedelta(seconds=window_seconds)
        if expires_at <= now:
            return False, 0
        if int(row["attempt_count"]) >= max_attempts:
            retry = max(1, int((expires_at - now).total_seconds()) + 1)
            return True, retry
        return False, 0

    def consume_rate_limit(
        self,
        rate_key: str,
        *,
        max_attempts: int,
        window_seconds: int,
        now: datetime,
    ) -> tuple[bool, int]:
        """Atomically check & increment a shared rate-limit counter in SQLite."""
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT attempt_count, window_started_at FROM rate_limits WHERE rate_key = ?",
                (rate_key,),
            ).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO rate_limits (rate_key, attempt_count, window_started_at, updated_at)
                    VALUES (?, 1, ?, ?)
                    """,
                    (rate_key, now.isoformat(), now.isoformat()),
                )
                return True, 0

            started = datetime.fromisoformat(row["window_started_at"])
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            expires_at = started + timedelta(seconds=window_seconds)

            if expires_at <= now:
                conn.execute(
                    """
                    UPDATE rate_limits
                    SET attempt_count = 1, window_started_at = ?, updated_at = ?
                    WHERE rate_key = ?
                    """,
                    (now.isoformat(), now.isoformat(), rate_key),
                )
                return True, 0

            attempts = int(row["attempt_count"])
            if attempts >= max_attempts:
                retry = max(1, int((expires_at - now).total_seconds()) + 1)
                return False, retry

            conn.execute(
                """
                UPDATE rate_limits
                SET attempt_count = ?, updated_at = ?
                WHERE rate_key = ?
                """,
                (attempts + 1, now.isoformat(), rate_key),
            )
            return True, 0

    def reset_rate_limit(self, rate_key: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM rate_limits WHERE rate_key = ?", (rate_key,))

    def ping(self) -> None:
        """Verify SQLite DB readability with a minimal query."""
        with self._connect() as conn:
            conn.execute("SELECT 1").fetchone()

    def recover_stale_jobs(
        self,
        *,
        stale_before: datetime,
        recovered_at: datetime,
    ) -> dict[str, int]:
        """Mark interrupted active background jobs older than stale_before as failed."""
        stale_iso = stale_before.isoformat()
        recovered_iso = recovered_at.isoformat()
        error_code = "job_interrupted"
        error_message = "Processing was interrupted before completion. Please retry."

        counts: dict[str, int] = {}
        with self._connect() as conn:
            stale_proc_rows = conn.execute(
                """
                SELECT video_id FROM video_processing
                WHERE status IN ('queued', 'probing', 'extracting_audio', 'sampling_frames')
                  AND (started_at IS NULL OR started_at <= ?)
                """,
                (stale_iso,),
            ).fetchall()
            proc_cur = conn.execute(
                """
                UPDATE video_processing
                SET status = 'failed',
                    completed_at = ?,
                    error_code = ?,
                    error_message = ?
                WHERE status IN ('queued', 'probing', 'extracting_audio', 'sampling_frames')
                  AND (started_at IS NULL OR started_at <= ?)
                """,
                (recovered_iso, error_code, error_message, stale_iso),
            )
            counts["video_processing"] = int(proc_cur.rowcount)

            if stale_proc_rows:
                stale_ids = [r["video_id"] for r in stale_proc_rows]
                placeholders = ",".join("?" for _ in stale_ids)
                conn.execute(
                    f"""
                    UPDATE videos
                    SET status = 'failed'
                    WHERE status = 'processing' AND id IN ({placeholders})
                    """,
                    stale_ids,
                )

            tr_cur = conn.execute(
                """
                UPDATE video_transcriptions
                SET status = 'failed',
                    completed_at = ?,
                    error_code = ?,
                    error_message = ?
                WHERE status IN ('queued', 'uploading_audio', 'in_progress')
                  AND (started_at IS NULL OR started_at <= ?)
                """,
                (recovered_iso, error_code, error_message, stale_iso),
            )
            counts["video_transcriptions"] = int(tr_cur.rowcount)

            va_cur = conn.execute(
                """
                UPDATE video_visual_analyses
                SET status = 'failed',
                    completed_at = ?,
                    error_code = ?,
                    error_message = ?
                WHERE status IN ('queued', 'analyzing_frames')
                  AND (started_at IS NULL OR started_at <= ?)
                """,
                (recovered_iso, error_code, error_message, stale_iso),
            )
            counts["video_visual_analyses"] = int(va_cur.rowcount)

            rec_cur = conn.execute(
                """
                UPDATE video_recipes
                SET status = 'failed',
                    completed_at = ?,
                    error_code = ?,
                    error_message = ?
                WHERE status IN ('queued', 'synthesizing')
                  AND (started_at IS NULL OR started_at <= ?)
                """,
                (recovered_iso, error_code, error_message, stale_iso),
            )
            counts["video_recipes"] = int(rec_cur.rowcount)

        return counts
