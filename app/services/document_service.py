from __future__ import annotations

import json
from typing import List, Optional, Tuple

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.document import Document, DocumentChunk
from app.schemas.document import DocumentDetailOut, DocumentOut
from app.services.chunker import chunk_pages
from app.services.gemini_service import GeminiServiceError
from app.services.pdf_extractor import extract_pdf_text
from app.services.storage_service import get_storage_backend, sanitize_filename
from app.services.summarizer import SummarizerService

ALLOWED_PDF_MIME_TYPES = {"application/pdf", "application/x-pdf", "application/octet-stream"}


def to_document_out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        filename=doc.filename,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        page_count=doc.page_count,
        char_count=doc.char_count,
        chunk_count=len(doc.chunks) if doc.chunks is not None else 0,
        status=doc.status,
        status_message=doc.status_message,
        short_summary=doc.short_summary,
        detailed_summary=doc.detailed_summary,
        key_points=json.loads(doc.key_points_json) if doc.key_points_json else [],
        definitions=json.loads(doc.definitions_json) if doc.definitions_json else [],
        conclusions=doc.conclusions,
        full_report=doc.full_report,
        created_at=doc.created_at,
    )


def to_document_detail_out(doc: Document) -> DocumentDetailOut:
    base = to_document_out(doc)
    return DocumentDetailOut(**base.model_dump(), chunks=doc.chunks)


async def process_pdf_upload(
    db: Session,
    upload_file: UploadFile,
    summarizer: SummarizerService | None = None,
) -> Tuple[Document, Optional[str]]:
    """Validate, persist, extract, chunk, and summarize an uploaded PDF."""
    settings = get_settings()
    raw_filename = upload_file.filename or "document.pdf"
    safe_name = sanitize_filename(raw_filename)

    if not safe_name.lower().endswith(".pdf"):
        raise ValueError("Unsupported file type. Only PDF documents (.pdf) can be uploaded here.")

    content_type = (upload_file.content_type or "").lower()
    if content_type and content_type not in ALLOWED_PDF_MIME_TYPES:
        raise ValueError(f"Invalid MIME type '{content_type}'. Please upload a valid PDF file.")

    file_bytes = await upload_file.read()
    if not file_bytes:
        raise ValueError("The uploaded PDF file is empty.")

    if len(file_bytes) > settings.max_upload_bytes:
        raise ValueError(
            f"File exceeds the maximum allowed size of {settings.max_upload_size_mb} MB."
        )

    extraction = extract_pdf_text(file_bytes)

    storage = get_storage_backend()
    stored_key = storage.save_bytes(safe_name, file_bytes)

    doc = Document(
        filename=safe_name,
        stored_key=stored_key,
        mime_type="application/pdf",
        file_size_bytes=len(file_bytes),
        page_count=extraction.page_count,
        char_count=extraction.total_chars,
        status="ready" if extraction.has_extractable_text else "ocr_required",
        status_message=(
            None
            if extraction.has_extractable_text
            else "No extractable text found in this PDF (it appears to be scanned or image-only). OCR is not yet supported."
        ),
    )
    db.add(doc)
    db.flush()

    warning: Optional[str] = doc.status_message

    if extraction.has_extractable_text:
        chunks = chunk_pages(extraction.pages)
        for chunk in chunks:
            db.add(
                DocumentChunk(
                    document_id=doc.id,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    content=chunk.content,
                    char_length=len(chunk.content),
                )
            )
        db.commit()
        db.refresh(doc)

        # Generate initial short summary via Gemini
        active_summarizer = summarizer or SummarizerService()
        try:
            active_summarizer.summarize_document(db, doc, mode="short")
        except GeminiServiceError as exc:
            warning = exc.message
            doc.status_message = exc.message
            db.add(doc)
            db.commit()
            db.refresh(doc)
    else:
        db.commit()
        db.refresh(doc)

    return doc, warning


def list_documents(db: Session) -> List[Document]:
    return db.query(Document).order_by(Document.created_at.desc()).all()


def get_document_or_none(db: Session, document_id: str) -> Document | None:
    return db.query(Document).filter(Document.id == document_id).first()


def delete_document(db: Session, document: Document) -> None:
    storage = get_storage_backend()
    storage.delete(document.stored_key)
    db.delete(document)
    db.commit()


def clear_all_documents(db: Session) -> int:
    docs = db.query(Document).all()
    storage = get_storage_backend()
    count = len(docs)
    for doc in docs:
        storage.delete(doc.stored_key)
        db.delete(doc)
    db.commit()
    return count
