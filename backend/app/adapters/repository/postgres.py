"""PostgreSQL implementation of VideoRepository using psycopg3 and ConnectionPool."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from typing import Any, Iterator

from fastapi import status

from app.core.exceptions import AppError, DuplicateRecordError
from app.core.logging import get_logger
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

logger = get_logger(__name__)


def _load_psycopg() -> tuple[Any, Any, Any]:
    """Import psycopg and psycopg_pool lazily so SQLite/dev startup stays decoupled."""
    try:
        import psycopg
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool
    except ImportError as exc:
        raise AppError(
            "PostgreSQL driver (psycopg/psycopg_pool) could not be loaded in this environment.",
            code="database_driver_unavailable",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc
    return psycopg, dict_row, ConnectionPool


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    parsed = datetime.fromisoformat(str(value))
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)


def _parse_opt_dt(value: Any) -> datetime | None:
    if value is None:
        return None
    return _parse_dt(value)


def _parse_json_value(value: Any, default: Any = None) -> Any:
    if value is None:
        return default
    if isinstance(value, str):
        stripped = value.strip()
        return json.loads(stripped) if stripped else default
    return value


def _ensure_json_str(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value)


def _ensure_iso_str(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    return str(value)


def _is_unique_violation(exc: Exception) -> bool:
    sqlstate = getattr(exc, "sqlstate", None)
    if sqlstate == "23505":
        return True
    cls_name = exc.__class__.__name__.lower()
    return "unique" in cls_name or "integrity" in cls_name


class PostgresVideoRepository:
    """Thread-safe PostgreSQL repository backed by psycopg ConnectionPool."""

    def __init__(
        self,
        *,
        dsn: str | None = None,
        pool: Any | None = None,
        min_size: int = 1,
        max_size: int = 10,
        timeout: float = 10.0,
    ) -> None:
        cleaned_dsn = (dsn or "").strip() or None
        if pool is None and not cleaned_dsn:
            raise AppError(
                "DATABASE_URL must be configured when REPOSITORY_BACKEND=postgresql.",
                code="database_configuration_error",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        self._dsn = cleaned_dsn
        self._pool = pool
        self._owns_pool = pool is None
        self._min_size = min_size
        self._max_size = max_size
        self._timeout = timeout

    def _ensure_pool(self) -> Any:
        if self._pool is not None:
            return self._pool
        _, dict_row, ConnectionPool = _load_psycopg()
        assert self._dsn is not None
        self._pool = ConnectionPool(
            conninfo=self._dsn,
            min_size=self._min_size,
            max_size=self._max_size,
            timeout=self._timeout,
            kwargs={"row_factory": dict_row},
            open=True,
        )
        return self._pool

    @contextmanager
    def _connect(self) -> Iterator[Any]:
        pool = self._ensure_pool()
        with pool.connection() as conn:
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def close(self) -> None:
        """Close the underlying connection pool cleanly during shutdown."""
        if self._pool is not None and self._owns_pool:
            close_fn = getattr(self._pool, "close", None)
            if callable(close_fn):
                close_fn()
            self._pool = None

    def initialize(self) -> None:
        """Create all 13 PostgreSQL tables and indexes idempotently."""
        ddl_statements = [
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT,
                email_verified BOOLEAN NOT NULL DEFAULT FALSE,
                email_verified_at TIMESTAMPTZ,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                failed_login_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS auth_identities (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                provider TEXT NOT NULL,
                provider_subject TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL,
                UNIQUE (provider, provider_subject)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS auth_sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                refresh_token_hash TEXT NOT NULL UNIQUE,
                remember_me BOOLEAN NOT NULL DEFAULT FALSE,
                user_agent TEXT,
                ip_address TEXT,
                expires_at TIMESTAMPTZ NOT NULL,
                revoked_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL,
                last_used_at TIMESTAMPTZ NOT NULL
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_auth_sessions_user
            ON auth_sessions (user_id, revoked_at, expires_at DESC)
            """,
            """
            CREATE TABLE IF NOT EXISTS auth_tokens (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                token_hash TEXT NOT NULL UNIQUE,
                purpose TEXT NOT NULL,
                expires_at TIMESTAMPTZ NOT NULL,
                consumed_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_auth_tokens_user_purpose
            ON auth_tokens (user_id, purpose, created_at DESC)
            """,
            """
            CREATE TABLE IF NOT EXISTS videos (
                id TEXT PRIMARY KEY,
                user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
                original_filename TEXT NOT NULL,
                storage_key TEXT NOT NULL UNIQUE,
                file_size_bytes BIGINT NOT NULL,
                mime_type TEXT NOT NULL,
                uploaded_at TIMESTAMPTZ NOT NULL,
                status TEXT NOT NULL
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_videos_uploaded_at
            ON videos (uploaded_at DESC)
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_videos_user_uploaded
            ON videos (user_id, uploaded_at DESC)
            """,
            """
            CREATE TABLE IF NOT EXISTS video_processing (
                video_id TEXT PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
                user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
                status TEXT NOT NULL,
                started_at TIMESTAMPTZ,
                completed_at TIMESTAMPTZ,
                error_code TEXT,
                error_message TEXT,
                metadata_json JSONB,
                audio_json JSONB,
                frames_json JSONB NOT NULL DEFAULT '[]'::jsonb
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_video_processing_user
            ON video_processing (user_id, video_id)
            """,
            """
            CREATE TABLE IF NOT EXISTS video_transcriptions (
                video_id TEXT PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
                user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
                provider TEXT NOT NULL,
                job_name TEXT,
                status TEXT NOT NULL,
                requested_language_mode TEXT NOT NULL,
                detected_language TEXT,
                detected_languages_json JSONB NOT NULL DEFAULT '[]'::jsonb,
                average_confidence DOUBLE PRECISION,
                transcript_text TEXT,
                segments_json JSONB NOT NULL DEFAULT '[]'::jsonb,
                language_limitations_note TEXT,
                started_at TIMESTAMPTZ,
                completed_at TIMESTAMPTZ,
                error_code TEXT,
                error_message TEXT
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_video_transcriptions_user
            ON video_transcriptions (user_id, video_id)
            """,
            """
            CREATE TABLE IF NOT EXISTS video_visual_analyses (
                video_id TEXT PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
                user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
                analysis_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                model_name TEXT NOT NULL,
                status TEXT NOT NULL,
                total_frames INTEGER NOT NULL DEFAULT 0,
                analyzed_frame_count INTEGER NOT NULL DEFAULT 0,
                results_json JSONB NOT NULL DEFAULT '[]'::jsonb,
                started_at TIMESTAMPTZ,
                completed_at TIMESTAMPTZ,
                error_code TEXT,
                error_message TEXT
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_video_visual_analyses_user
            ON video_visual_analyses (user_id, video_id)
            """,
            """
            CREATE TABLE IF NOT EXISTS video_recipes (
                video_id TEXT PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
                user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
                recipe_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                model_name TEXT NOT NULL,
                status TEXT NOT NULL,
                audio_included BOOLEAN NOT NULL DEFAULT FALSE,
                visual_frames_used INTEGER NOT NULL DEFAULT 0,
                recipe_json JSONB,
                started_at TIMESTAMPTZ,
                completed_at TIMESTAMPTZ,
                error_code TEXT,
                error_message TEXT
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_video_recipes_user
            ON video_recipes (user_id, video_id)
            """,
            """
            CREATE TABLE IF NOT EXISTS video_recipe_translations (
                video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
                target_language TEXT NOT NULL,
                source_recipe_id TEXT NOT NULL,
                language_label TEXT NOT NULL,
                provider TEXT NOT NULL,
                model_name TEXT NOT NULL,
                recipe_json JSONB NOT NULL,
                translated_at TIMESTAMPTZ NOT NULL,
                PRIMARY KEY (video_id, target_language)
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_video_recipe_translations_user
            ON video_recipe_translations (user_id, video_id)
            """,
            """
            CREATE TABLE IF NOT EXISTS user_preferences (
                user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                preferences_json JSONB NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS search_history (
                id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
                query TEXT NOT NULL,
                normalized_query TEXT NOT NULL,
                searched_at TIMESTAMPTZ NOT NULL
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_search_history_user_time
            ON search_history (user_id, searched_at DESC, id DESC)
            """,
            """
            CREATE TABLE IF NOT EXISTS recommendation_cache (
                id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
                cache_key TEXT NOT NULL,
                scope TEXT NOT NULL,
                context_hash TEXT NOT NULL,
                provider TEXT NOT NULL,
                model_name TEXT NOT NULL,
                payload_json JSONB NOT NULL,
                generated_at TIMESTAMPTZ NOT NULL
            )
            """,
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_rec_cache_user_key
            ON recommendation_cache (user_id, cache_key)
            WHERE user_id IS NOT NULL
            """,
            """
            CREATE TABLE IF NOT EXISTS rate_limits (
                rate_key TEXT PRIMARY KEY,
                attempt_count INTEGER NOT NULL DEFAULT 0,
                window_started_at TIMESTAMPTZ NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL
            )
            """,
            """
            CREATE INDEX IF NOT EXISTS idx_rate_limits_window
            ON rate_limits (window_started_at)
            """,
        ]
        with self._connect() as conn:
            for stmt in ddl_statements:
                conn.execute(stmt)

    # ── Videos ────────────────────────────────────────────────────────────────

    @staticmethod
    def _row_to_record(row: dict[str, Any]) -> VideoRecord:
        return VideoRecord(
            video_id=row["id"],
            user_id=row["user_id"],
            original_filename=row["original_filename"],
            storage_key=row["storage_key"],
            file_size_bytes=int(row["file_size_bytes"]),
            mime_type=row["mime_type"],
            uploaded_at=_parse_dt(row["uploaded_at"]),
            status=VideoUploadStatus(row["status"]),
        )

    def create_video(self, record: VideoRecord) -> VideoRecord:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO videos (
                    id, user_id, original_filename, storage_key,
                    file_size_bytes, mime_type, uploaded_at, status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    record.video_id,
                    record.user_id,
                    record.original_filename,
                    record.storage_key,
                    record.file_size_bytes,
                    record.mime_type,
                    record.uploaded_at,
                    record.status.value,
                ),
            )
        return record

    def get_video(
        self, video_id: str, *, user_id: str | None = None
    ) -> VideoRecord | None:
        with self._connect() as conn:
            if user_id is not None:
                row = conn.execute(
                    """
                    SELECT id, user_id, original_filename, storage_key,
                           file_size_bytes, mime_type, uploaded_at, status
                    FROM videos
                    WHERE id = %s AND user_id = %s
                    """,
                    (video_id, user_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT id, user_id, original_filename, storage_key,
                           file_size_bytes, mime_type, uploaded_at, status
                    FROM videos
                    WHERE id = %s
                    """,
                    (video_id,),
                ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def delete_video(self, video_id: str, *, user_id: str) -> VideoRecord | None:
        existing = self.get_video(video_id, user_id=user_id)
        if existing is None:
            return None
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM videos WHERE id = %s AND user_id = %s",
                (video_id, user_id),
            )
            if cur.rowcount == 0:
                return None
        return existing

    def list_videos(self, *, user_id: str, limit: int = 50) -> list[VideoRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, user_id, original_filename, storage_key,
                       file_size_bytes, mime_type, uploaded_at, status
                FROM videos
                WHERE user_id = %s
                ORDER BY uploaded_at DESC
                LIMIT %s
                """,
                (user_id, limit),
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def update_video_status(self, video_id: str, status: VideoUploadStatus) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE videos SET status = %s WHERE id = %s",
                (status.value, video_id),
            )

    # ── Media Processing ──────────────────────────────────────────────────────

    @staticmethod
    def _row_to_processing(row: dict[str, Any]) -> MediaProcessingRecord:
        metadata_raw = _parse_json_value(row["metadata_json"])
        audio_raw = _parse_json_value(row["audio_json"])
        frames_raw = _parse_json_value(row["frames_json"], default=[]) or []
        return MediaProcessingRecord(
            video_id=row["video_id"],
            status=MediaProcessingStatus(row["status"]),
            started_at=_parse_opt_dt(row["started_at"]),
            completed_at=_parse_opt_dt(row["completed_at"]),
            error_code=row["error_code"],
            error_message=row["error_message"],
            metadata=VideoMetadata.model_validate(metadata_raw) if metadata_raw else None,
            audio=AudioExtractionResult.model_validate(audio_raw) if audio_raw else None,
            frames=[ExtractedFrame.model_validate(item) for item in frames_raw],
        )

    def upsert_processing(self, record: MediaProcessingRecord) -> MediaProcessingRecord:
        metadata_json = record.metadata.model_dump_json() if record.metadata else None
        audio_json = record.audio.model_dump_json() if record.audio else None
        frames_json = json.dumps([frame.model_dump() for frame in record.frames])

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_processing (
                    video_id, user_id, status, started_at, completed_at,
                    error_code, error_message, metadata_json, audio_json, frames_json
                )
                VALUES (
                    %s,
                    (SELECT user_id FROM videos WHERE id = %s),
                    %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb
                )
                ON CONFLICT (video_id) DO UPDATE SET
                    user_id = COALESCE(video_processing.user_id, EXCLUDED.user_id),
                    status = EXCLUDED.status,
                    started_at = EXCLUDED.started_at,
                    completed_at = EXCLUDED.completed_at,
                    error_code = EXCLUDED.error_code,
                    error_message = EXCLUDED.error_message,
                    metadata_json = EXCLUDED.metadata_json,
                    audio_json = EXCLUDED.audio_json,
                    frames_json = EXCLUDED.frames_json
                """,
                (
                    record.video_id,
                    record.video_id,
                    record.status.value,
                    record.started_at,
                    record.completed_at,
                    record.error_code,
                    record.error_message,
                    metadata_json,
                    audio_json,
                    frames_json,
                ),
            )
        return record

    def get_processing(self, video_id: str) -> MediaProcessingRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT video_id, status, started_at, completed_at,
                       error_code, error_message, metadata_json, audio_json, frames_json
                FROM video_processing
                WHERE video_id = %s
                """,
                (video_id,),
            ).fetchone()
        return self._row_to_processing(row) if row is not None else None

    # ── Transcriptions ────────────────────────────────────────────────────────

    @staticmethod
    def _row_to_transcription(row: dict[str, Any]) -> TranscriptionRecord:
        detected_languages = (
            _parse_json_value(row["detected_languages_json"], default=[]) or []
        )
        raw_segments = _parse_json_value(row["segments_json"], default=[]) or []
        return TranscriptionRecord(
            video_id=row["video_id"],
            provider=row["provider"],
            job_name=row["job_name"],
            status=TranscriptionStatus(row["status"]),
            requested_language_mode=row["requested_language_mode"],
            detected_language=row["detected_language"],
            detected_languages=list(detected_languages),
            average_confidence=row["average_confidence"],
            transcript_text=row["transcript_text"],
            segments=[TranscriptSegment.model_validate(item) for item in raw_segments],
            language_limitations_note=row["language_limitations_note"],
            started_at=_parse_opt_dt(row["started_at"]),
            completed_at=_parse_opt_dt(row["completed_at"]),
            error_code=row["error_code"],
            error_message=row["error_message"],
        )

    def upsert_transcription(
        self, record: TranscriptionRecord
    ) -> TranscriptionRecord:
        detected_languages_json = json.dumps(record.detected_languages)
        segments_json = json.dumps([seg.model_dump() for seg in record.segments])

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_transcriptions (
                    video_id, user_id, provider, job_name, status, requested_language_mode,
                    detected_language, detected_languages_json, average_confidence,
                    transcript_text, segments_json, language_limitations_note,
                    started_at, completed_at, error_code, error_message
                )
                VALUES (
                    %s,
                    (SELECT user_id FROM videos WHERE id = %s),
                    %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s::jsonb, %s, %s, %s, %s, %s
                )
                ON CONFLICT (video_id) DO UPDATE SET
                    user_id = COALESCE(video_transcriptions.user_id, EXCLUDED.user_id),
                    provider = EXCLUDED.provider,
                    job_name = EXCLUDED.job_name,
                    status = EXCLUDED.status,
                    requested_language_mode = EXCLUDED.requested_language_mode,
                    detected_language = EXCLUDED.detected_language,
                    detected_languages_json = EXCLUDED.detected_languages_json,
                    average_confidence = EXCLUDED.average_confidence,
                    transcript_text = EXCLUDED.transcript_text,
                    segments_json = EXCLUDED.segments_json,
                    language_limitations_note = EXCLUDED.language_limitations_note,
                    started_at = EXCLUDED.started_at,
                    completed_at = EXCLUDED.completed_at,
                    error_code = EXCLUDED.error_code,
                    error_message = EXCLUDED.error_message
                """,
                (
                    record.video_id,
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
                    record.started_at,
                    record.completed_at,
                    record.error_code,
                    record.error_message,
                ),
            )
        return record

    def get_transcription(self, video_id: str) -> TranscriptionRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT video_id, provider, job_name, status, requested_language_mode,
                       detected_language, detected_languages_json, average_confidence,
                       transcript_text, segments_json, language_limitations_note,
                       started_at, completed_at, error_code, error_message
                FROM video_transcriptions
                WHERE video_id = %s
                """,
                (video_id,),
            ).fetchone()
        return self._row_to_transcription(row) if row is not None else None

    # ── Visual Analyses ───────────────────────────────────────────────────────

    @staticmethod
    def _row_to_visual_analysis(row: dict[str, Any]) -> VisualAnalysisRecord:
        raw_results = _parse_json_value(row["results_json"], default=[]) or []
        return VisualAnalysisRecord(
            video_id=row["video_id"],
            analysis_id=row["analysis_id"],
            provider=row["provider"],
            model_name=row["model_name"],
            status=VisualAnalysisStatus(row["status"]),
            total_frames=int(row["total_frames"]),
            analyzed_frame_count=int(row["analyzed_frame_count"]),
            results=[FrameVisualAnalysis.model_validate(item) for item in raw_results],
            started_at=_parse_opt_dt(row["started_at"]),
            completed_at=_parse_opt_dt(row["completed_at"]),
            error_code=row["error_code"],
            error_message=row["error_message"],
        )

    def upsert_visual_analysis(
        self, record: VisualAnalysisRecord
    ) -> VisualAnalysisRecord:
        results_json = json.dumps([item.model_dump() for item in record.results])

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_visual_analyses (
                    video_id, user_id, analysis_id, provider, model_name, status,
                    total_frames, analyzed_frame_count, results_json,
                    started_at, completed_at, error_code, error_message
                )
                VALUES (
                    %s,
                    (SELECT user_id FROM videos WHERE id = %s),
                    %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s
                )
                ON CONFLICT (video_id) DO UPDATE SET
                    user_id = COALESCE(video_visual_analyses.user_id, EXCLUDED.user_id),
                    analysis_id = EXCLUDED.analysis_id,
                    provider = EXCLUDED.provider,
                    model_name = EXCLUDED.model_name,
                    status = EXCLUDED.status,
                    total_frames = EXCLUDED.total_frames,
                    analyzed_frame_count = EXCLUDED.analyzed_frame_count,
                    results_json = EXCLUDED.results_json,
                    started_at = EXCLUDED.started_at,
                    completed_at = EXCLUDED.completed_at,
                    error_code = EXCLUDED.error_code,
                    error_message = EXCLUDED.error_message
                """,
                (
                    record.video_id,
                    record.video_id,
                    record.analysis_id,
                    record.provider,
                    record.model_name,
                    record.status.value,
                    record.total_frames,
                    record.analyzed_frame_count,
                    results_json,
                    record.started_at,
                    record.completed_at,
                    record.error_code,
                    record.error_message,
                ),
            )
        return record

    def get_visual_analysis(self, video_id: str) -> VisualAnalysisRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT video_id, analysis_id, provider, model_name, status,
                       total_frames, analyzed_frame_count, results_json,
                       started_at, completed_at, error_code, error_message
                FROM video_visual_analyses
                WHERE video_id = %s
                """,
                (video_id,),
            ).fetchone()
        return self._row_to_visual_analysis(row) if row is not None else None

    # ── Recipes & Translations ────────────────────────────────────────────────

    @staticmethod
    def _row_to_recipe(row: dict[str, Any]) -> RecipeSynthesisRecord:
        recipe_raw = _parse_json_value(row["recipe_json"])
        return RecipeSynthesisRecord(
            video_id=row["video_id"],
            recipe_id=row["recipe_id"],
            provider=row["provider"],
            model_name=row["model_name"],
            status=RecipeSynthesisStatus(row["status"]),
            audio_included=bool(row["audio_included"]),
            visual_frames_used=int(row["visual_frames_used"]),
            recipe=SynthesizedRecipePayload.model_validate(recipe_raw) if recipe_raw else None,
            started_at=_parse_opt_dt(row["started_at"]),
            completed_at=_parse_opt_dt(row["completed_at"]),
            error_code=row["error_code"],
            error_message=row["error_message"],
        )

    def upsert_recipe(self, record: RecipeSynthesisRecord) -> RecipeSynthesisRecord:
        recipe_json = record.recipe.model_dump_json() if record.recipe else None

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_recipes (
                    video_id, user_id, recipe_id, provider, model_name, status,
                    audio_included, visual_frames_used, recipe_json,
                    started_at, completed_at, error_code, error_message
                )
                VALUES (
                    %s,
                    (SELECT user_id FROM videos WHERE id = %s),
                    %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s
                )
                ON CONFLICT (video_id) DO UPDATE SET
                    user_id = COALESCE(video_recipes.user_id, EXCLUDED.user_id),
                    recipe_id = EXCLUDED.recipe_id,
                    provider = EXCLUDED.provider,
                    model_name = EXCLUDED.model_name,
                    status = EXCLUDED.status,
                    audio_included = EXCLUDED.audio_included,
                    visual_frames_used = EXCLUDED.visual_frames_used,
                    recipe_json = EXCLUDED.recipe_json,
                    started_at = EXCLUDED.started_at,
                    completed_at = EXCLUDED.completed_at,
                    error_code = EXCLUDED.error_code,
                    error_message = EXCLUDED.error_message
                """,
                (
                    record.video_id,
                    record.video_id,
                    record.recipe_id,
                    record.provider,
                    record.model_name,
                    record.status.value,
                    bool(record.audio_included),
                    record.visual_frames_used,
                    recipe_json,
                    record.started_at,
                    record.completed_at,
                    record.error_code,
                    record.error_message,
                ),
            )
        return record

    def get_recipe(self, video_id: str) -> RecipeSynthesisRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT video_id, recipe_id, provider, model_name, status,
                       audio_included, visual_frames_used, recipe_json,
                       started_at, completed_at, error_code, error_message
                FROM video_recipes
                WHERE video_id = %s
                """,
                (video_id,),
            ).fetchone()
        return self._row_to_recipe(row) if row is not None else None

    @staticmethod
    def _row_to_recipe_translation(row: dict[str, Any]) -> RecipeTranslationRecord:
        recipe_raw = _parse_json_value(row["recipe_json"])
        return RecipeTranslationRecord(
            video_id=row["video_id"],
            source_recipe_id=row["source_recipe_id"],
            target_language=row["target_language"],
            language_label=row["language_label"],
            provider=row["provider"],
            model_name=row["model_name"],
            recipe=SynthesizedRecipePayload.model_validate(recipe_raw),
            translated_at=_parse_dt(row["translated_at"]),
        )

    def upsert_recipe_translation(
        self, record: RecipeTranslationRecord
    ) -> RecipeTranslationRecord:
        recipe_json = record.recipe.model_dump_json()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO video_recipe_translations (
                    video_id, user_id, target_language, source_recipe_id,
                    language_label, provider, model_name, recipe_json, translated_at
                )
                VALUES (
                    %s,
                    (SELECT user_id FROM videos WHERE id = %s),
                    %s, %s, %s, %s, %s, %s::jsonb, %s
                )
                ON CONFLICT (video_id, target_language) DO UPDATE SET
                    user_id = COALESCE(video_recipe_translations.user_id, EXCLUDED.user_id),
                    source_recipe_id = EXCLUDED.source_recipe_id,
                    language_label = EXCLUDED.language_label,
                    provider = EXCLUDED.provider,
                    model_name = EXCLUDED.model_name,
                    recipe_json = EXCLUDED.recipe_json,
                    translated_at = EXCLUDED.translated_at
                """,
                (
                    record.video_id,
                    record.video_id,
                    record.target_language,
                    record.source_recipe_id,
                    record.language_label,
                    record.provider,
                    record.model_name,
                    recipe_json,
                    record.translated_at,
                ),
            )
        return record

    def get_recipe_translation(
        self, video_id: str, target_language: str
    ) -> RecipeTranslationRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT video_id, source_recipe_id, target_language, language_label,
                       provider, model_name, recipe_json, translated_at
                FROM video_recipe_translations
                WHERE video_id = %s AND target_language = %s
                """,
                (video_id, target_language),
            ).fetchone()
        return self._row_to_recipe_translation(row) if row is not None else None

    # ── Dashboard & History ───────────────────────────────────────────────────

    def get_dashboard_summary_counts(self, *, user_id: str) -> dict[str, int]:
        with self._connect() as conn:
            total_uploaded = conn.execute(
                "SELECT COUNT(*) AS cnt FROM videos WHERE user_id = %s",
                (user_id,),
            ).fetchone()["cnt"]
            total_analyzed = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM videos v
                INNER JOIN video_visual_analyses va ON va.video_id = v.id
                WHERE v.user_id = %s AND va.status = 'completed'
                """,
                (user_id,),
            ).fetchone()["cnt"]
            total_recipes = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM videos v
                INNER JOIN video_recipes r ON r.video_id = v.id
                WHERE v.user_id = %s AND r.status = 'completed'
                """,
                (user_id,),
            ).fetchone()["cnt"]
            incomplete_or_failed = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM videos v
                LEFT JOIN video_recipes r ON r.video_id = v.id
                WHERE v.user_id = %s AND (r.status IS NULL OR r.status != 'completed')
                """,
                (user_id,),
            ).fetchone()["cnt"]
            total_translations = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM video_recipe_translations t
                INNER JOIN videos v ON v.id = t.video_id
                INNER JOIN video_recipes r
                    ON r.video_id = t.video_id AND r.recipe_id = t.source_recipe_id
                WHERE v.user_id = %s
                """,
                (user_id,),
            ).fetchone()["cnt"]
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
        where_clauses: list[str] = ["v.user_id = %s"]
        params: list[object] = [user_id]

        cleaned_search = (search or "").strip()
        if cleaned_search:
            like_term = f"%{cleaned_search}%"
            where_clauses.append(
                "(v.original_filename ILIKE %s OR COALESCE(r.recipe_json->>'dish_title', '') ILIKE %s)"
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

        where_sql = f"WHERE {' AND '.join(where_clauses)}"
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
                f"SELECT COUNT(*) AS cnt {base_from}",
                params,
            ).fetchone()["cnt"]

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
                LIMIT %s OFFSET %s
                """,
                [*params, limit, offset],
            ).fetchall()

            video_ids = [row["video_id"] for row in rows]
            translations_by_video: dict[str, list[tuple[str, str]]] = {}
            if video_ids:
                placeholders = ",".join("%s" for _ in video_ids)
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
            normalized = dict(row)
            normalized["uploaded_at"] = _ensure_iso_str(normalized.get("uploaded_at"))
            normalized["metadata_json"] = _ensure_json_str(normalized.get("metadata_json"))
            normalized["frames_json"] = _ensure_json_str(normalized.get("frames_json"))
            normalized["recipe_json"] = _ensure_json_str(normalized.get("recipe_json"))
            normalized["cached_languages"] = valid_langs
            items.append(normalized)
        return items, int(total)

    # ── Preferences, Search History & Recommendations ─────────────────────────

    def get_preferences(self, *, user_id: str) -> CulinaryPreferences:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT preferences_json, updated_at
                FROM user_preferences
                WHERE user_id = %s
                """,
                (user_id,),
            ).fetchone()
        if row is None:
            return CulinaryPreferences()
        prefs = CulinaryPreferences.model_validate(_parse_json_value(row["preferences_json"]))
        if row["updated_at"]:
            prefs.updated_at = _parse_dt(row["updated_at"])
        return prefs

    def upsert_preferences(
        self, preferences: CulinaryPreferences, *, user_id: str
    ) -> CulinaryPreferences:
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
                VALUES (%s, %s::jsonb, %s)
                ON CONFLICT (user_id) DO UPDATE SET
                    preferences_json = EXCLUDED.preferences_json,
                    updated_at = EXCLUDED.updated_at
                """,
                (user_id, payload.model_dump_json(), now),
            )
        return payload

    def clear_preferences(self, *, user_id: str) -> CulinaryPreferences:
        with self._connect() as conn:
            conn.execute("DELETE FROM user_preferences WHERE user_id = %s", (user_id,))
        return CulinaryPreferences()

    def record_search(
        self, query: str, searched_at: datetime, *, user_id: str
    ) -> SearchHistoryRecord:
        cleaned = query.strip()
        normalized = cleaned.lower()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO search_history (user_id, query, normalized_query, searched_at)
                VALUES (%s, %s, %s, %s)
                """,
                (user_id, cleaned, normalized, searched_at),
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
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT user_id, query, normalized_query, searched_at
                FROM search_history
                WHERE user_id = %s
                ORDER BY searched_at DESC, id DESC
                LIMIT %s
                """,
                (user_id, limit),
            ).fetchall()
        return [
            SearchHistoryRecord(
                user_id=row["user_id"],
                query=row["query"],
                normalized_query=row["normalized_query"],
                searched_at=_parse_dt(row["searched_at"]),
            )
            for row in rows
        ]

    def list_usable_recommendation_inputs(self, *, user_id: str) -> list[dict]:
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
                WHERE v.user_id = %s
                  AND v.status != 'failed'
                  AND (va.status = 'completed' OR r.status = 'completed')
                ORDER BY v.uploaded_at DESC
                """,
                (user_id,),
            ).fetchall()
        result: list[dict] = []
        for row in rows:
            normalized = dict(row)
            normalized["uploaded_at"] = _ensure_iso_str(normalized.get("uploaded_at"))
            normalized["visual_completed_at"] = _ensure_iso_str(
                normalized.get("visual_completed_at")
            )
            normalized["recipe_completed_at"] = _ensure_iso_str(
                normalized.get("recipe_completed_at")
            )
            normalized["visual_results_json"] = _ensure_json_str(
                normalized.get("visual_results_json")
            )
            normalized["recipe_json"] = _ensure_json_str(normalized.get("recipe_json"))
            result.append(normalized)
        return result

    def get_recommendation_cache(
        self, cache_key: str, *, user_id: str
    ) -> RecommendationCacheRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT payload_json
                FROM recommendation_cache
                WHERE user_id = %s AND cache_key = %s
                """,
                (user_id, cache_key),
            ).fetchone()
        if row is None:
            return None
        return RecommendationCacheRecord.model_validate(_parse_json_value(row["payload_json"]))

    def upsert_recommendation_cache(
        self, record: RecommendationCacheRecord, *, user_id: str
    ) -> RecommendationCacheRecord:
        payload_record = record.model_copy(update={"user_id": user_id})
        payload_json = payload_record.model_dump_json()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO recommendation_cache (
                    user_id, cache_key, scope, context_hash, provider, model_name,
                    payload_json, generated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                ON CONFLICT (user_id, cache_key) WHERE user_id IS NOT NULL DO UPDATE SET
                    scope = EXCLUDED.scope,
                    context_hash = EXCLUDED.context_hash,
                    provider = EXCLUDED.provider,
                    model_name = EXCLUDED.model_name,
                    payload_json = EXCLUDED.payload_json,
                    generated_at = EXCLUDED.generated_at
                """,
                (
                    user_id,
                    record.cache_key,
                    record.scope,
                    record.context_hash,
                    record.provider,
                    record.model_name,
                    payload_json,
                    record.generated_at,
                ),
            )
        return payload_record

    # ── Authentication, Sessions & Identity ───────────────────────────────────

    @staticmethod
    def _row_to_user(row: dict[str, Any]) -> UserRecord:
        return UserRecord(
            user_id=row["id"],
            full_name=row["full_name"],
            email=row["email"],
            password_hash=row["password_hash"],
            email_verified=bool(row["email_verified"]),
            email_verified_at=_parse_opt_dt(row["email_verified_at"]),
            is_active=bool(row["is_active"]),
            failed_login_attempts=int(row["failed_login_attempts"]),
            locked_until=_parse_opt_dt(row["locked_until"]),
            created_at=_parse_dt(row["created_at"]),
            updated_at=_parse_dt(row["updated_at"]),
        )

    @staticmethod
    def _row_to_session(row: dict[str, Any]) -> AuthSessionRecord:
        return AuthSessionRecord(
            session_id=row["id"],
            user_id=row["user_id"],
            refresh_token_hash=row["refresh_token_hash"],
            remember_me=bool(row["remember_me"]),
            user_agent=row["user_agent"],
            ip_address=row["ip_address"],
            expires_at=_parse_dt(row["expires_at"]),
            revoked_at=_parse_opt_dt(row["revoked_at"]),
            created_at=_parse_dt(row["created_at"]),
            last_used_at=_parse_dt(row["last_used_at"]),
        )

    @staticmethod
    def _row_to_token(row: dict[str, Any]) -> AuthTokenRecord:
        return AuthTokenRecord(
            token_id=row["id"],
            user_id=row["user_id"],
            token_hash=row["token_hash"],
            purpose=AuthTokenPurpose(row["purpose"]),
            expires_at=_parse_dt(row["expires_at"]),
            consumed_at=_parse_opt_dt(row["consumed_at"]),
            created_at=_parse_dt(row["created_at"]),
        )

    def create_user(
        self,
        record: UserRecord,
        *,
        provider: str = "local",
        provider_subject: str | None = None,
    ) -> UserRecord:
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
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        record.user_id,
                        record.full_name,
                        record.email,
                        record.password_hash,
                        bool(record.email_verified),
                        record.email_verified_at,
                        bool(record.is_active),
                        record.failed_login_attempts,
                        record.locked_until,
                        record.created_at,
                        record.updated_at,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO auth_identities (id, user_id, provider, provider_subject, created_at)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        identity_id,
                        record.user_id,
                        provider,
                        subject,
                        record.created_at,
                    ),
                )
        except Exception as exc:
            if _is_unique_violation(exc):
                raise DuplicateRecordError(
                    "An account with this email address already exists.",
                    code="email_already_registered",
                ) from exc
            raise
        return record

    def get_user_by_id(self, user_id: str) -> UserRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE id = %s",
                (user_id,),
            ).fetchone()
        return self._row_to_user(row) if row is not None else None

    def get_user_by_email(self, email: str) -> UserRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = LOWER(%s)",
                (email.strip(),),
            ).fetchone()
        return self._row_to_user(row) if row is not None else None

    def get_primary_provider_for_user(self, user_id: str) -> str:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT provider FROM auth_identities
                WHERE user_id = %s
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
                SET failed_login_attempts = %s,
                    locked_until = %s,
                    updated_at = %s
                WHERE id = %s
                """,
                (attempts, locked_until, updated_at, user_id),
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
                        password_hash = %s,
                        updated_at = %s
                    WHERE id = %s
                    """,
                    (new_password_hash, updated_at, user_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE users
                    SET failed_login_attempts = 0,
                        locked_until = NULL,
                        updated_at = %s
                    WHERE id = %s
                    """,
                    (updated_at, user_id),
                )

    def mark_user_verified(
        self, user_id: str, *, verified_at: datetime
    ) -> UserRecord | None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET email_verified = TRUE,
                    email_verified_at = COALESCE(email_verified_at, %s),
                    updated_at = %s
                WHERE id = %s
                """,
                (verified_at, verified_at, user_id),
            )
            row = conn.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()
        return self._row_to_user(row) if row is not None else None

    def update_user_password(
        self, user_id: str, *, password_hash: str, updated_at: datetime
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET password_hash = %s,
                    failed_login_attempts = 0,
                    locked_until = NULL,
                    updated_at = %s
                WHERE id = %s
                """,
                (password_hash, updated_at, user_id),
            )

    def create_auth_token(self, record: AuthTokenRecord) -> AuthTokenRecord:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE auth_tokens
                SET consumed_at = %s
                WHERE user_id = %s AND purpose = %s AND consumed_at IS NULL
                """,
                (record.created_at, record.user_id, record.purpose.value),
            )
            conn.execute(
                """
                INSERT INTO auth_tokens (
                    id, user_id, token_hash, purpose, expires_at, consumed_at, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    record.token_id,
                    record.user_id,
                    record.token_hash,
                    record.purpose.value,
                    record.expires_at,
                    record.consumed_at,
                    record.created_at,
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
                WHERE token_hash = %s AND purpose = %s
                """,
                (token_hash, purpose.value),
            ).fetchone()
        return self._row_to_token(row) if row is not None else None

    def consume_auth_token(self, token_id: str, *, consumed_at: datetime) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE auth_tokens
                SET consumed_at = %s
                WHERE id = %s AND consumed_at IS NULL
                """,
                (consumed_at, token_id),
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
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    record.session_id,
                    record.user_id,
                    record.refresh_token_hash,
                    bool(record.remember_me),
                    record.user_agent,
                    record.ip_address,
                    record.expires_at,
                    record.revoked_at,
                    record.created_at,
                    record.last_used_at,
                ),
            )
        return record

    def get_auth_session_by_id(self, session_id: str) -> AuthSessionRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM auth_sessions WHERE id = %s",
                (session_id,),
            ).fetchone()
        return self._row_to_session(row) if row is not None else None

    def get_auth_session_by_refresh_hash(
        self, refresh_token_hash: str
    ) -> AuthSessionRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM auth_sessions WHERE refresh_token_hash = %s",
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
                SET refresh_token_hash = %s,
                    expires_at = %s,
                    last_used_at = %s
                WHERE id = %s
                  AND refresh_token_hash = %s
                  AND revoked_at IS NULL
                """,
                (
                    new_refresh_hash,
                    new_expires_at,
                    last_used_at,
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
                SET revoked_at = COALESCE(revoked_at, %s)
                WHERE id = %s
                """,
                (revoked_at, session_id),
            )

    def revoke_all_user_sessions(self, user_id: str, *, revoked_at: datetime) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE auth_sessions
                SET revoked_at = COALESCE(revoked_at, %s)
                WHERE user_id = %s AND revoked_at IS NULL
                """,
                (revoked_at, user_id),
            )

    def get_user_by_identity(
        self, provider: str, provider_subject: str
    ) -> UserRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.*
                FROM users u
                INNER JOIN auth_identities ai ON ai.user_id = u.id
                WHERE ai.provider = %s AND ai.provider_subject = %s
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
        identity_id = f"{provider}:{provider_subject}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO auth_identities (
                    id, user_id, provider, provider_subject, created_at
                ) VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (id) DO NOTHING
                """,
                (identity_id, user_id, provider, provider_subject, created_at),
            )

    def assign_legacy_records_to_owner(self, owner_user_id: str) -> dict[str, int]:
        """Atomically assign any unassigned legacy records (user_id IS NULL) to owner_user_id."""
        updated_counts: dict[str, int] = {}
        with self._connect() as conn:
            owner_exists = conn.execute(
                "SELECT 1 FROM users WHERE id = %s",
                (owner_user_id,),
            ).fetchone()
            if owner_exists is None:
                raise ValueError(f"Target owner user '{owner_user_id}' does not exist.")

            cur = conn.execute(
                "UPDATE videos SET user_id = %s WHERE user_id IS NULL",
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
                "UPDATE search_history SET user_id = %s WHERE user_id IS NULL",
                (owner_user_id,),
            )
            updated_counts["search_history"] = int(s_cur.rowcount)

            legacy_cache_rows = conn.execute(
                "SELECT id, cache_key FROM recommendation_cache WHERE user_id IS NULL"
            ).fetchall()
            assigned_cache = 0
            for crow in legacy_cache_rows:
                conflict = conn.execute(
                    "SELECT 1 FROM recommendation_cache WHERE user_id = %s AND cache_key = %s",
                    (owner_user_id, crow["cache_key"]),
                ).fetchone()
                if conflict is None:
                    conn.execute(
                        "UPDATE recommendation_cache SET user_id = %s WHERE id = %s",
                        (owner_user_id, crow["id"]),
                    )
                    assigned_cache += 1
            updated_counts["recommendation_cache"] = assigned_cache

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
                "SELECT attempt_count, window_started_at FROM rate_limits WHERE rate_key = %s",
                (rate_key,),
            ).fetchone()
        if row is None:
            return False, 0
        started = _parse_dt(row["window_started_at"])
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
        """Atomically check & increment a shared PostgreSQL rate-limit counter."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT attempt_count, window_started_at FROM rate_limits WHERE rate_key = %s FOR UPDATE",
                (rate_key,),
            ).fetchone()
            if row is None:
                try:
                    conn.execute(
                        """
                        INSERT INTO rate_limits (rate_key, attempt_count, window_started_at, updated_at)
                        VALUES (%s, 1, %s, %s)
                        ON CONFLICT (rate_key) DO UPDATE SET
                            attempt_count = CASE
                                WHEN rate_limits.window_started_at <= %s THEN 1
                                ELSE rate_limits.attempt_count + 1
                            END,
                            window_started_at = CASE
                                WHEN rate_limits.window_started_at <= %s THEN EXCLUDED.window_started_at
                                ELSE rate_limits.window_started_at
                            END,
                            updated_at = EXCLUDED.updated_at
                        """,
                        (
                            rate_key,
                            now,
                            now,
                            now - timedelta(seconds=window_seconds),
                            now - timedelta(seconds=window_seconds),
                        ),
                    )
                    return True, 0
                except Exception:
                    raise

            started = _parse_dt(row["window_started_at"])
            expires_at = started + timedelta(seconds=window_seconds)
            if expires_at <= now:
                conn.execute(
                    """
                    UPDATE rate_limits
                    SET attempt_count = 1, window_started_at = %s, updated_at = %s
                    WHERE rate_key = %s
                    """,
                    (now, now, rate_key),
                )
                return True, 0

            attempts = int(row["attempt_count"])
            if attempts >= max_attempts:
                retry = max(1, int((expires_at - now).total_seconds()) + 1)
                return False, retry

            conn.execute(
                """
                UPDATE rate_limits
                SET attempt_count = %s, updated_at = %s
                WHERE rate_key = %s
                """,
                (attempts + 1, now, rate_key),
            )
            return True, 0

    def reset_rate_limit(self, rate_key: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM rate_limits WHERE rate_key = %s", (rate_key,))

    def ping(self) -> None:
        """Execute lightweight SELECT 1 readiness check against PostgreSQL."""
        with self._connect() as conn:
            conn.execute("SELECT 1").fetchone()

    def recover_stale_jobs(
        self,
        *,
        stale_before: datetime,
        recovered_at: datetime,
    ) -> dict[str, int]:
        """Mark interrupted active background jobs older than stale_before as failed."""
        error_code = "job_interrupted"
        error_message = "Processing was interrupted before completion. Please retry."

        counts: dict[str, int] = {}
        with self._connect() as conn:
            stale_proc_rows = conn.execute(
                """
                SELECT video_id FROM video_processing
                WHERE status IN ('queued', 'probing', 'extracting_audio', 'sampling_frames')
                  AND (started_at IS NULL OR started_at <= %s)
                """,
                (stale_before,),
            ).fetchall()
            proc_cur = conn.execute(
                """
                UPDATE video_processing
                SET status = 'failed',
                    completed_at = %s,
                    error_code = %s,
                    error_message = %s
                WHERE status IN ('queued', 'probing', 'extracting_audio', 'sampling_frames')
                  AND (started_at IS NULL OR started_at <= %s)
                """,
                (recovered_at, error_code, error_message, stale_before),
            )
            counts["video_processing"] = int(proc_cur.rowcount)

            if stale_proc_rows:
                stale_ids = [r["video_id"] for r in stale_proc_rows]
                placeholders = ",".join("%s" for _ in stale_ids)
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
                    completed_at = %s,
                    error_code = %s,
                    error_message = %s
                WHERE status IN ('queued', 'uploading_audio', 'in_progress')
                  AND (started_at IS NULL OR started_at <= %s)
                """,
                (recovered_at, error_code, error_message, stale_before),
            )
            counts["video_transcriptions"] = int(tr_cur.rowcount)

            va_cur = conn.execute(
                """
                UPDATE video_visual_analyses
                SET status = 'failed',
                    completed_at = %s,
                    error_code = %s,
                    error_message = %s
                WHERE status IN ('queued', 'analyzing_frames')
                  AND (started_at IS NULL OR started_at <= %s)
                """,
                (recovered_at, error_code, error_message, stale_before),
            )
            counts["video_visual_analyses"] = int(va_cur.rowcount)

            rec_cur = conn.execute(
                """
                UPDATE video_recipes
                SET status = 'failed',
                    completed_at = %s,
                    error_code = %s,
                    error_message = %s
                WHERE status IN ('queued', 'synthesizing')
                  AND (started_at IS NULL OR started_at <= %s)
                """,
                (recovered_at, error_code, error_message, stale_before),
            )
            counts["video_recipes"] = int(rec_cur.rowcount)

        return counts
