"""Storage adapter interface so local disk and Amazon S3 are interchangeable."""

from contextlib import AbstractContextManager
from pathlib import Path
from typing import Protocol


class StorageAdapter(Protocol):
    """Contract for binary object storage backends."""

    def put_file(self, storage_key: str, source_path: Path, content_type: str) -> None:
        """Persist the file at source_path under the given storage_key."""
        ...

    def open_local_file(self, storage_key: str) -> AbstractContextManager[Path]:
        """Yield a readable local file Path for the stored object without modifying it."""
        ...

    def delete(self, storage_key: str) -> None:
        """Remove an object if it exists."""
        ...

    def delete_prefix(self, prefix: str) -> None:
        """Remove all objects whose keys begin with the given prefix."""
        ...

    def exists(self, storage_key: str) -> bool:
        """Return True if an object exists at storage_key."""
        ...

    def check_readiness(self) -> None:
        """Verify storage backend connectivity/writability without exposing secrets."""
        ...
