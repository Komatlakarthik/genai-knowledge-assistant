from __future__ import annotations

from dataclasses import dataclass
from typing import List

import fitz  # PyMuPDF


@dataclass
class ExtractedPage:
    page_number: int
    text: str


@dataclass
class PDFExtractionResult:
    page_count: int
    pages: List[ExtractedPage]
    total_chars: int

    @property
    def has_extractable_text(self) -> bool:
        return self.total_chars > 0 and len(self.pages) > 0


def extract_pdf_text(pdf_bytes: bytes) -> PDFExtractionResult:
    """Validate PDF bytes and extract text alongside 1-based page numbers using PyMuPDF."""
    if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF-"):
        raise ValueError("Invalid PDF file. The uploaded file does not have a valid PDF header.")

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise ValueError("Unable to open PDF file. It may be corrupted or password-protected.") from exc

    try:
        if doc.needs_pass:
            raise ValueError("Password-protected PDFs are not supported. Please unlock the PDF first.")

        page_count = doc.page_count
        if page_count == 0:
            raise ValueError("The uploaded PDF contains zero pages.")

        extracted_pages: List[ExtractedPage] = []
        total_chars = 0

        for idx in range(page_count):
            page = doc.load_page(idx)
            raw_text = page.get_text("text") or ""
            cleaned = "\n".join(line.strip() for line in raw_text.splitlines() if line.strip())
            if cleaned:
                extracted_pages.append(ExtractedPage(page_number=idx + 1, text=cleaned))
                total_chars += len(cleaned)

        return PDFExtractionResult(
            page_count=page_count,
            pages=extracted_pages,
            total_chars=total_chars,
        )
    finally:
        doc.close()
