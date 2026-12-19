"""Local filesystem storage adapter for development and testing."""

from contextlib import contextmanager
from pathlib import Path
import shutil
from typing import Iterator

from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)


class LocalStorageAdapter:
    """Stores uploaded objects safely inside a configured local directory."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, storage_key: str) -> Path:
        """Resolve a storage key strictly within base_dir to prevent path traversal."""
        normalized_key = storage_key.replace("\\", "/").lstrip("/")
        if not normalized_key or ".." in Path(normalized_key).parts:
            raise AppError(
                "Invalid storage key.",
                code="invalid_storage_key",
                status_code=400,
            )
        target = (self.base_dir / normalized_key).resolve()
        try:
            target.relative_to(self.base_dir)
        except ValueError as exc:
            raise AppError(
                "Storage key escapes configured storage directory.",
                code="invalid_storage_key",
                status_code=400,
            ) from exc
        return target

    def put_file(self, storage_key: str, source_path: Path, content_type: str) -> None:
        """Move or copy a validated temporary file to its final local storage path."""
        del content_type  # Local disk does not store HTTP Content-Type metadata.
        target = self._resolve_safe_path(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        temp_target = target.with_name(f".{target.name}.partial")
        try:
            shutil.copyfile(source_path, temp_target)
            temp_target.replace(target)
        except Exception:
            temp_target.unlink(missing_ok=True)
            raise
        logger.info("Stored video object at key=%s", storage_key)

    @contextmanager
    def open_local_file(self, storage_key: str) -> Iterator[Path]:
        """Yield the resolved read-only local file path for an existing object."""
        target = self._resolve_safe_path(storage_key)
        if not target.is_file():
            raise AppError(
                "Stored video file was not found.",
                code="stored_video_not_found",
                status_code=404,
            )
        yield target

    def delete(self, storage_key: str) -> None:
        """Delete an object from local storage if present."""
        target = self._resolve_safe_path(storage_key)
        if target.exists():
            target.unlink()
            logger.info("Deleted stored object at key=%s", storage_key)

    def exists(self, storage_key: str) -> bool:
        """Return True if the object exists in local storage."""
        target = self._resolve_safe_path(storage_key)
        return target.is_file()
