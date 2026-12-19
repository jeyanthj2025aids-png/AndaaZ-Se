"""Startup stale-job recovery, temp media cleanup, and per-video job claim locks."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import tempfile
from threading import Lock
import time
from typing import Iterator

from app.adapters.repository.base import VideoRepository
from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_LOCKS_GUARD = Lock()
_JOB_LOCKS: dict[tuple[str, str], Lock] = {}


@contextmanager
def acquire_job_lock(stage: str, video_id: str) -> Iterator[None]:
    """Serialize start/claim checks per (stage, video_id) to block duplicate races."""
    key = (stage, video_id)
    with _LOCKS_GUARD:
        lock = _JOB_LOCKS.get(key)
        if lock is None:
            lock = Lock()
            _JOB_LOCKS[key] = lock
    lock.acquire()
    try:
        yield
    finally:
        lock.release()


def _is_older_than(path: Path, cutoff_epoch: float) -> bool:
    try:
        return path.stat().st_mtime <= cutoff_epoch
    except OSError:
        return False


def cleanup_stale_temp_files(
    settings: Settings,
    *,
    older_than_seconds: int,
) -> int:
    """Remove abandoned Andaaz Se temporary staging files without touching valid media."""
    removed = 0
    cutoff_epoch = time.time() - max(0, older_than_seconds)

    temp_root = Path(tempfile.gettempdir())
    if temp_root.is_dir():
        for pattern in ("andaaz_obj_*", "andaaz_proc_*", "andaaz_*.part"):
            for entry in temp_root.glob(pattern):
                if not _is_older_than(entry, cutoff_epoch):
                    continue
                try:
                    if entry.is_dir():
                        shutil.rmtree(entry, ignore_errors=True)
                    else:
                        entry.unlink(missing_ok=True)
                    removed += 1
                except OSError:
                    continue

    local_dir = settings.local_storage_dir
    if local_dir.is_dir():
        for entry in local_dir.rglob(".*.partial"):
            if entry.is_file() and _is_older_than(entry, cutoff_epoch):
                try:
                    entry.unlink(missing_ok=True)
                    removed += 1
                except OSError:
                    continue

    proc_dir = settings.processing_storage_dir
    if proc_dir.is_dir():
        for entry in proc_dir.rglob(".audio.part.wav"):
            if entry.is_file() and _is_older_than(entry, cutoff_epoch):
                try:
                    entry.unlink(missing_ok=True)
                    removed += 1
                except OSError:
                    continue

    if removed > 0:
        logger.info("Cleaned up %d stale temporary staging artifacts.", removed)
    return removed


def recover_startup_jobs(
    repository: VideoRepository,
    settings: Settings,
) -> dict[str, int]:
    """Safely mark interrupted jobs as failed on startup and clean stale temp artifacts."""
    now = datetime.now(timezone.utc)
    stale_before = now - timedelta(seconds=settings.stale_job_timeout_seconds)
    counts = repository.recover_stale_jobs(stale_before=stale_before, recovered_at=now)
    total_recovered = sum(counts.values())
    if total_recovered > 0:
        logger.warning(
            "Recovered %d interrupted background job(s) on startup: %s",
            total_recovered,
            counts,
        )
    cleanup_stale_temp_files(
        settings,
        older_than_seconds=settings.stale_job_timeout_seconds,
    )
    return counts
