"""Storage adapter exports."""

from app.adapters.storage.base import StorageAdapter
from app.adapters.storage.local import LocalStorageAdapter

__all__ = ["StorageAdapter", "LocalStorageAdapter"]
