from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.common import DeleteResponse
from app.schemas.document import DocumentDetailOut, DocumentOut, DocumentUploadResponse
from app.services.document_service import (
    clear_all_documents,
    delete_document,
    get_document_or_none,
    list_documents,
    process_pdf_upload,
    to_document_detail_out,
    to_document_out,
)
from app.services.gemini_service import GeminiClientWrapper, get_gemini_client
from app.services.summarizer import SummarizerService

router = APIRouter(prefix="/api/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    gemini: GeminiClientWrapper = Depends(get_gemini_client),
):
    try:
        doc, warning = await process_pdf_upload(db, file, summarizer=SummarizerService(gemini=gemini))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return DocumentUploadResponse(document=to_document_out(doc), warning=warning)


@router.get("", response_model=List[DocumentOut])
def get_documents(db: Session = Depends(get_db)):
    docs = list_documents(db)
    return [to_document_out(doc) for doc in docs]


@router.get("/{document_id}", response_model=DocumentDetailOut)
def get_document_detail(document_id: str, db: Session = Depends(get_db)):
    doc = get_document_or_none(db, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return to_document_detail_out(doc)


@router.delete("/{document_id}", response_model=DeleteResponse)
def remove_document(document_id: str, db: Session = Depends(get_db)):
    doc = get_document_or_none(db, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    filename = doc.filename
    delete_document(db, doc)
    return DeleteResponse(deleted=True, detail=f"Deleted '{filename}' and its indexed chunks.", count=1)


@router.delete("", response_model=DeleteResponse)
def clear_documents(db: Session = Depends(get_db)):
    count = clear_all_documents(db)
    return DeleteResponse(deleted=True, detail=f"Cleared {count} uploaded document(s).", count=count)
