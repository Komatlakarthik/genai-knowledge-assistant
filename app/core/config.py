from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


def _load_secret_from_gcp(project_id: str, secret_id: str) -> str | None:
    """Optionally load a secret from Google Cloud Secret Manager when enabled."""
    if not project_id or not secret_id:
        return None
    try:
        from google.cloud import secretmanager  # type: ignore

        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_id}/versions/latest"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("utf-8").strip()
    except Exception:
        return None


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_env: str = Field(default="development", alias="APP_ENV")
    app_name: str = Field(default="Generative AI Knowledge Assistant", alias="APP_NAME")
    app_host: str = Field(default="127.0.0.1", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")

    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash-lite", alias="GEMINI_MODEL")
    gemini_fallback_models: str = Field(
        default="gemini-3.1-flash-lite-preview,gemini-3.5-flash-lite,gemini-flash-lite-latest",
        alias="GEMINI_FALLBACK_MODELS",
    )

    database_url: str = Field(
        default=f"sqlite:///{(BASE_DIR / 'data' / 'assistant.db').as_posix()}",
        alias="DATABASE_URL",
    )
    storage_backend: str = Field(default="local", alias="STORAGE_BACKEND")
    upload_dir: str = Field(
        default=(BASE_DIR / "data" / "uploads").as_posix(),
        alias="UPLOAD_DIR",
    )
    max_upload_size_mb: int = Field(default=15, alias="MAX_UPLOAD_SIZE_MB")

    # Optional Google Cloud Run / GCS / Cloud SQL / Secret Manager configuration
    gcs_bucket_name: str = Field(default="", alias="GCS_BUCKET_NAME")
    use_secret_manager: bool = Field(default=False, alias="USE_SECRET_MANAGER")
    gcp_project_id: str = Field(default="", alias="GCP_PROJECT_ID")
    cors_origins: str = Field(
        default="http://127.0.0.1:8000,http://localhost:8000",
        alias="CORS_ORIGINS",
    )

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    def resolved_gemini_api_key(self) -> str:
        """Return the configured Gemini API key, optionally fetched from Secret Manager."""
        key = (self.gemini_api_key or os.getenv("GEMINI_API_KEY", "")).strip()
        if not key and self.use_secret_manager and self.gcp_project_id:
            secret_val = _load_secret_from_gcp(self.gcp_project_id, "GEMINI_API_KEY")
            if secret_val:
                return secret_val
        if key.upper() in {"YOUR_API_KEY", "REPLACE_ME", "NONE"}:
            return ""
        return key

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.resolved_gemini_api_key())

    @property
    def masked_api_key(self) -> str:
        key = self.resolved_gemini_api_key()
        if not key:
            return "Not configured"
        if len(key) <= 8:
            return "••••••••"
        return f"{key[:4]}••••••{key[-4:]}"

    @property
    def max_upload_bytes(self) -> int:
        return max(1, self.max_upload_size_mb) * 1024 * 1024

    @property
    def resolved_upload_dir(self) -> Path:
        raw = Path(self.upload_dir)
        if not raw.is_absolute():
            raw = (BASE_DIR / raw).resolve()
        raw.mkdir(parents=True, exist_ok=True)
        return raw

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [item.strip() for item in self.cors_origins.split(",") if item.strip()]
        return origins or ["http://127.0.0.1:8000", "http://localhost:8000"]

    @property
    def gemini_fallback_model_list(self) -> List[str]:
        return [item.strip() for item in self.gemini_fallback_models.split(",") if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
