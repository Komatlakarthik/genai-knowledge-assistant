from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.summarize import SummarizeRequest, SummarizeResponse
from app.services.document_service import get_document_or_none
from app.services.gemini_service import GeminiClientWrapper, GeminiServiceError, get_gemini_client
from app.services.summarizer import SummarizerService

router = APIRouter(prefix="/api/summarize", tags=["Summarization"])


@router.post("/{document_id}", response_model=SummarizeResponse)
def summarize_document(
    document_id: str,
    payload: SummarizeRequest = Body(default_factory=SummarizeRequest),
    db: Session = Depends(get_db),
    gemini: GeminiClientWrapper = Depends(get_gemini_client),
):
    doc = get_document_or_none(db, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    if doc.status == "ocr_required" or not doc.chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This PDF contains no extractable text. OCR is not yet supported.",
        )

    service = SummarizerService(gemini=gemini)
    try:
        return service.summarize_document(
            db,
            doc,
            mode=payload.mode,
            force_regenerate=payload.force_regenerate,
        )
    except GeminiServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
