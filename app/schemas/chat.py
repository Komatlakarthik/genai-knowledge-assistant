from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class SourceReference(BaseModel):
    document_id: str
    filename: str
    page_number: int
    snippet: str
    score: float


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    conversation_id: Optional[str] = None
    document_id: Optional[str] = None
    document_ids: Optional[List[str]] = None
    top_k: int = Field(default=5, ge=1, le=12)


class MessageOut(BaseModel):
    id: int
    conversation_id: str
    role: str
    content: str
    sources: List[SourceReference] = []
    feedback: Optional[str] = None
    created_at: datetime


class ChatResponse(BaseModel):
    conversation_id: str
    user_message: MessageOut
    assistant_message: MessageOut
    sources: List[SourceReference] = []


class FeedbackRequest(BaseModel):
    feedback: Optional[Literal["like", "dislike"]] = None


class ConversationSummaryOut(BaseModel):
    id: str
    title: str
    document_id: Optional[str] = None
    message_count: int = 0
    last_message_preview: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ConversationDetailOut(BaseModel):
    id: str
    title: str
    document_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    messages: List[MessageOut] = []
