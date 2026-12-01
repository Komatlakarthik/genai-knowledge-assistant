from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = "ok"
    database: str = "ok"
    gemini_configured: bool
    model: str
    app_name: str


class SettingsResponse(BaseModel):
    app_name: str
    app_env: str
    gemini_model: str
    api_configured: bool
    masked_api_key: str
    storage_backend: str
    max_upload_size_mb: int
    document_count: int
    conversation_count: int


class DeleteResponse(BaseModel):
    deleted: bool = True
    detail: str
    count: Optional[int] = Field(default=None)
