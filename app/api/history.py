from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.chat import ConversationDetailOut, ConversationSummaryOut
from app.schemas.common import DeleteResponse
from app.services.rag_service import serialize_message

router = APIRouter(prefix="/api/history", tags=["Conversation History"])


@router.get("", response_model=List[ConversationSummaryOut])
def list_conversations(db: Session = Depends(get_db)):
    convos = db.query(Conversation).order_by(Conversation.updated_at.desc()).all()
    results: List[ConversationSummaryOut] = []
    for convo in convos:
        msgs = convo.messages or []
        last_preview = msgs[-1].content[:140] if msgs else None
        results.append(
            ConversationSummaryOut(
                id=convo.id,
                title=convo.title,
                document_id=convo.document_id,
                message_count=len(msgs),
                last_message_preview=last_preview,
                created_at=convo.created_at,
                updated_at=convo.updated_at,
            )
        )
    return results


@router.get("/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(conversation_id: str, db: Session = Depends(get_db)):
    convo = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not convo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.id.asc())
        .all()
    )
    return ConversationDetailOut(
        id=convo.id,
        title=convo.title,
        document_id=convo.document_id,
        created_at=convo.created_at,
        updated_at=convo.updated_at,
        messages=[serialize_message(m) for m in messages],
    )


@router.delete("/{conversation_id}", response_model=DeleteResponse)
def delete_conversation(conversation_id: str, db: Session = Depends(get_db)):
    convo = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not convo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    title = convo.title
    db.delete(convo)
    db.commit()
    return DeleteResponse(deleted=True, detail=f"Deleted conversation '{title}'.", count=1)


@router.delete("", response_model=DeleteResponse)
def clear_all_history(db: Session = Depends(get_db)):
    convos = db.query(Conversation).all()
    count = len(convos)
    for convo in convos:
        db.delete(convo)
    db.commit()
    return DeleteResponse(deleted=True, detail=f"Cleared {count} conversation(s).", count=count)
