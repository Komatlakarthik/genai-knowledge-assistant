from __future__ import annotations

import re
from abc import ABC, abstractmethod
from pathlib import Path
from uuid import uuid4

from app.core.config import get_settings

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    """Return a safe basename without directory traversal characters."""
    base = Path(filename or "document").name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    return cleaned or "document"


class StorageBackend(ABC):
    """Abstract file storage adapter."""

    @abstractmethod
    def save_bytes(self, original_filename: str, content: bytes) -> str:
        """Persist raw bytes and return a storage key."""

    @abstractmethod
    def delete(self, stored_key: str) -> None:
        """Remove a stored file if it exists."""

    @abstractmethod
    def exists(self, stored_key: str) -> bool:
        """Return True when the stored key exists."""


class LocalStorageBackend(StorageBackend):
    """Local filesystem storage adapter inside data/uploads (not publicly served)."""

    def __init__(self, base_dir: Path):
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, stored_key: str) -> Path:
        safe_key = Path(stored_key).name
        target = (self.base_dir / safe_key).resolve()
        target.relative_to(self.base_dir)
        return target

    def save_bytes(self, original_filename: str, content: bytes) -> str:
        safe_name = sanitize_filename(original_filename)
        stored_key = f"{uuid4().hex}_{safe_name}"
        target = self._resolve_key(stored_key)
        target.write_bytes(content)
        return stored_key

    def delete(self, stored_key: str) -> None:
        if not stored_key:
            return
        try:
            target = self._resolve_key(stored_key)
            if target.is_file():
                target.unlink()
        except ValueError:
            return

    def exists(self, stored_key: str) -> bool:
        try:
            return self._resolve_key(stored_key).is_file()
        except ValueError:
            return False


class GCSStorageBackend(StorageBackend):
    """Optional Google Cloud Storage adapter for Cloud Run deployments."""

    def __init__(self, bucket_name: str):
        if not bucket_name:
            raise ValueError("GCS_BUCKET_NAME must be set when STORAGE_BACKEND=gcs")
        from google.cloud import storage  # type: ignore

        self.client = storage.Client()
        self.bucket = self.client.bucket(bucket_name)

    def save_bytes(self, original_filename: str, content: bytes) -> str:
        safe_name = sanitize_filename(original_filename)
        stored_key = f"uploads/{uuid4().hex}_{safe_name}"
        blob = self.bucket.blob(stored_key)
        blob.upload_from_string(content)
        return stored_key

    def delete(self, stored_key: str) -> None:
        if not stored_key:
            return
        blob = self.bucket.blob(stored_key)
        if blob.exists():
            blob.delete()

    def exists(self, stored_key: str) -> bool:
        return self.bucket.blob(stored_key).exists()


def get_storage_backend() -> StorageBackend:
    """Instantiate configured storage adapter (local by default)."""
    settings = get_settings()
    if settings.storage_backend.lower() == "gcs":
        return GCSStorageBackend(settings.gcs_bucket_name)
    return LocalStorageBackend(settings.resolved_upload_dir)
