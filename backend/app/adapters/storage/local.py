"""Local filesystem storage adapter for development and testing."""

from contextlib import contextmanager
import os
from pathlib import Path
import shutil
from typing import Iterator

from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)


class LocalStorageAdapter:
    """Stores uploaded and processed objects safely inside configured local directories."""

    def __init__(self, base_dir: Path, processing_dir: Path | None = None) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.processing_dir = (
            processing_dir.resolve() if processing_dir is not None else None
        )
        if self.processing_dir is not None:
            self.processing_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_root_and_relative(
        self, storage_key: str, *, allow_root: bool = False
    ) -> tuple[Path, str]:
        normalized_key = storage_key.replace("\\", "/").lstrip("/")
        if not normalized_key or ".." in Path(normalized_key).parts:
            raise AppError(
                "Invalid storage key.",
                code="invalid_storage_key",
                status_code=400,
            )

        if self.processing_dir is not None and (
            normalized_key == "processed" or normalized_key.startswith("processed/")
        ):
            relative = normalized_key.removeprefix("processed").lstrip("/")
            if not relative and not allow_root:
                raise AppError(
                    "Invalid storage key.",
                    code="invalid_storage_key",
                    status_code=400,
                )
            return self.processing_dir, relative

        return self.base_dir, normalized_key

    def _resolve_safe_path(self, storage_key: str) -> Path:
        """Resolve a storage key strictly within its root dir to prevent path traversal."""
        root_dir, relative = self._resolve_root_and_relative(storage_key)
        target = (root_dir / relative).resolve()
        try:
            target.relative_to(root_dir)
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
        if source_path.resolve() == target:
            return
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

    def delete_prefix(self, prefix: str) -> None:
        """Delete all local objects under a safe subdirectory or file prefix."""
        root_dir, relative = self._resolve_root_and_relative(prefix, allow_root=False)
        cleaned = relative.rstrip("/")
        if not cleaned:
            raise AppError(
                "Invalid storage prefix.",
                code="invalid_storage_key",
                status_code=400,
            )
        target = (root_dir / cleaned).resolve()
        try:
            target.relative_to(root_dir)
        except ValueError as exc:
            raise AppError(
                "Storage prefix escapes configured storage directory.",
                code="invalid_storage_key",
                status_code=400,
            ) from exc

        if target == root_dir:
            raise AppError(
                "Refusing to delete entire storage root directory.",
                code="invalid_storage_key",
                status_code=400,
            )

        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
            logger.info("Deleted local storage prefix directory=%s", prefix)
            return

        if target.is_file():
            target.unlink(missing_ok=True)
            logger.info("Deleted local storage object=%s", prefix)
            return

        if target.parent.is_dir():
            for match in target.parent.glob(f"{target.name}*"):
                if match.is_dir():
                    shutil.rmtree(match, ignore_errors=True)
                elif match.is_file():
                    match.unlink(missing_ok=True)

    def exists(self, storage_key: str) -> bool:
        """Return True if the object exists in local storage."""
        target = self._resolve_safe_path(storage_key)
        return target.is_file()

    def check_readiness(self) -> None:
        """Verify local storage directories exist and are writable."""
        for directory in [self.base_dir, self.processing_dir]:
            if directory is None:
                continue
            if not directory.is_dir() or not os.access(directory, os.W_OK):
                raise AppError(
                    "Local storage directory is not writable.",
                    code="storage_unavailable",
                    status_code=503,
                )
