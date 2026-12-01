from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.chat import ChatRequest, ChatResponse, FeedbackRequest, MessageOut
from app.services.gemini_service import GeminiClientWrapper, GeminiServiceError, get_gemini_client
from app.services.rag_service import RagService, serialize_message

router = APIRouter(prefix="/api/chat", tags=["RAG Chat"])


@router.post("", response_model=ChatResponse)
def chat_with_documents(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    gemini: GeminiClientWrapper = Depends(get_gemini_client),
):
    if not payload.message.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Message cannot be empty.")

    rag = RagService(gemini=gemini)
    try:
        return rag.answer_question(db, payload)
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/history", response_model=List[MessageOut])
def get_chat_history(
    conversation_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    if conversation_id:
        convo = db.query(Conversation).filter(Conversation.id == conversation_id).first()
        if not convo:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        messages = (
            db.query(Message)
            .filter(Message.conversation_id == conversation_id)
            .order_by(Message.id.asc())
            .limit(limit)
            .all()
        )
    else:
        latest = db.query(Conversation).order_by(Conversation.updated_at.desc()).first()
        if not latest:
            return []
        messages = (
            db.query(Message)
            .filter(Message.conversation_id == latest.id)
            .order_by(Message.id.asc())
            .limit(limit)
            .all()
        )
    return [serialize_message(m) for m in messages]


@router.post("/messages/{message_id}/feedback", response_model=MessageOut)
def update_message_feedback(
    message_id: int,
    payload: FeedbackRequest,
    db: Session = Depends(get_db),
):
    msg = db.query(Message).filter(Message.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")
    msg.feedback = payload.feedback
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return serialize_message(msg)
