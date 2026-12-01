from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel


SummaryMode = Literal[
    "short",
    "detailed",
    "key_points",
    "definitions",
    "conclusions",
    "full_report",
]


class SummarizeRequest(BaseModel):
    mode: SummaryMode = "full_report"
    force_regenerate: bool = False


class SummarizeResponse(BaseModel):
    document_id: str
    filename: str
    mode: SummaryMode
    short_summary: Optional[str] = None
    detailed_summary: Optional[str] = None
    key_points: List[str] = []
    definitions: List[str] = []
    conclusions: Optional[str] = None
    full_report: Optional[str] = None
