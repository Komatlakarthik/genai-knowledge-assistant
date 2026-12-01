from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.document import Document, DocumentChunk
from app.models.message import Message
from app.schemas.chat import ChatRequest, ChatResponse, MessageOut, SourceReference
from app.services.gemini_service import GeminiClientWrapper, get_gemini_client
from app.services.retriever import ChunkCandidate, TfidfRetriever

RAG_SYSTEM_PROMPT = (
    "You are a document-grounded knowledge assistant. Answer using the retrieved document context. "
    "Never invent facts or claim that information exists when it is absent. "
    "If the context is insufficient, clearly state that the uploaded documents do not contain enough information. "
    "Include source document names and page numbers."
)


def serialize_message(msg: Message) -> MessageOut:
    sources_raw = json.loads(msg.sources_json) if msg.sources_json else []
    sources = [SourceReference(**item) for item in sources_raw]
    return MessageOut(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        sources=sources,
        feedback=msg.feedback,
        created_at=msg.created_at,
    )


class RagService:
    """Retrieval-Augmented Generation pipeline backed by TF-IDF + Gemini."""

    def __init__(
        self,
        retriever: TfidfRetriever | None = None,
        gemini: GeminiClientWrapper | None = None,
    ):
        self.retriever = retriever or TfidfRetriever()
        self.gemini = gemini or get_gemini_client()

    def _get_or_create_conversation(
        self,
        db: Session,
        conversation_id: Optional[str],
        document_id: Optional[str],
        first_message: str,
    ) -> Conversation:
        if conversation_id:
            existing = db.query(Conversation).filter(Conversation.id == conversation_id).first()
            if existing:
                return existing

        title = first_message.strip().splitlines()[0][:64] or "New Conversation"
        if len(first_message.strip()) > 64:
            title = f"{title.rstrip()}..."

        convo = Conversation(title=title, document_id=document_id)
        db.add(convo)
        db.flush()
        return convo

    def _load_candidates(
        self,
        db: Session,
        document_id: Optional[str],
        document_ids: Optional[List[str]],
    ) -> List[ChunkCandidate]:
        query = (
            db.query(DocumentChunk, Document.filename)
            .join(Document, DocumentChunk.document_id == Document.id)
        )

        target_ids: List[str] = []
        if document_ids:
            target_ids = [d for d in document_ids if d]
        elif document_id:
            target_ids = [document_id]

        if target_ids:
            query = query.filter(DocumentChunk.document_id.in_(target_ids))

        rows = query.order_by(DocumentChunk.document_id, DocumentChunk.chunk_index).all()
        return [
            ChunkCandidate(
                document_id=chunk.document_id,
                filename=filename,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                content=chunk.content,
            )
            for chunk, filename in rows
        ]

    def answer_question(self, db: Session, request: ChatRequest) -> ChatResponse:
        question = request.message.strip()
        target_doc_id = request.document_id or (request.document_ids[0] if request.document_ids else None)

        convo = self._get_or_create_conversation(
            db,
            request.conversation_id,
            target_doc_id,
            question,
        )

        # Fetch prior turns before appending the current user message
        prior_rows = (
            db.query(Message)
            .filter(Message.conversation_id == convo.id)
            .order_by(Message.id.asc())
            .all()
        )
        history_turns = [{"role": m.role, "content": m.content} for m in prior_rows[-8:]]

        candidates = self._load_candidates(db, request.document_id, request.document_ids)

        if not candidates:
            answer_text = (
                "No uploaded documents with extractable text are currently available for the selected scope. "
                "Please upload a PDF document first so I can retrieve relevant passages and answer with citations."
            )
            sources: List[SourceReference] = []
        else:
            retrieved = self.retriever.retrieve(question, candidates, top_k=request.top_k)
            sources = [
                SourceReference(
                    document_id=item.document_id,
                    filename=item.filename,
                    page_number=item.page_number,
                    snippet=item.content[:260] + ("..." if len(item.content) > 260 else ""),
                    score=item.score,
                )
                for item in retrieved
            ]

            if retrieved:
                context_blocks = [
                    f"[Source: {item.filename}, Page {item.page_number}, Relevance: {item.score}]\n{item.content}"
                    for item in retrieved
                ]
                context_text = "\n\n---\n\n".join(context_blocks)
            else:
                context_text = (
                    "No matching passages in the uploaded document(s) reached a positive relevance score for this query."
                )

            prompt = (
                f"Retrieved Document Context:\n{context_text}\n\n"
                f"User Question: {question}\n\n"
                "Provide a clear, accurate answer grounded ONLY in the retrieved context above. "
                "When using bullet points, keep them concise and cite source document names and page numbers."
            )
            answer_text = self.gemini.generate_text(
                prompt,
                system_instruction=RAG_SYSTEM_PROMPT,
                temperature=0.2,
                history=history_turns,
            )

        user_msg = Message(
            conversation_id=convo.id,
            role="user",
            content=question,
            sources_json="[]",
        )
        assistant_msg = Message(
            conversation_id=convo.id,
            role="assistant",
            content=answer_text,
            sources_json=json.dumps([s.model_dump() for s in sources]),
        )
        convo.updated_at = datetime.now(timezone.utc)

        db.add(user_msg)
        db.add(assistant_msg)
        db.add(convo)
        db.commit()
        db.refresh(user_msg)
        db.refresh(assistant_msg)

        return ChatResponse(
            conversation_id=convo.id,
            user_message=serialize_message(user_msg),
            assistant_message=serialize_message(assistant_msg),
            sources=sources,
        )
