from __future__ import annotations

from pydantic import BaseModel


class ImageAnalyzeResponse(BaseModel):
    filename: str
    mime_type: str
    width: int
    height: int
    prompt: str
    analysis: str
