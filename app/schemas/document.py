from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class DocumentChunkOut(BaseModel):
    id: int
    chunk_index: int
    page_number: int
    content: str
    char_length: int

    model_config = ConfigDict(from_attributes=True)


class DocumentOut(BaseModel):
    id: str
    filename: str
    mime_type: str
    file_size_bytes: int
    page_count: int
    char_count: int
    chunk_count: int = 0
    status: str
    status_message: Optional[str] = None
    short_summary: Optional[str] = None
    detailed_summary: Optional[str] = None
    key_points: List[str] = []
    definitions: List[str] = []
    conclusions: Optional[str] = None
    full_report: Optional[str] = None
    created_at: datetime


class DocumentDetailOut(DocumentOut):
    chunks: List[DocumentChunkOut] = []


class DocumentUploadResponse(BaseModel):
    document: DocumentOut
    warning: Optional[str] = None
