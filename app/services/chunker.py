from __future__ import annotations

from dataclasses import dataclass
from typing import List

from app.services.pdf_extractor import ExtractedPage


@dataclass
class TextChunk:
    chunk_index: int
    page_number: int
    content: str


def chunk_pages(
    pages: List[ExtractedPage],
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> List[TextChunk]:
    """Split extracted PDF pages into overlapping text chunks preserving page numbers."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size")

    chunks: List[TextChunk] = []
    chunk_index = 0

    for page in pages:
        text = " ".join(page.text.split())
        if not text:
            continue

        start = 0
        text_len = len(text)

        while start < text_len:
            end = min(start + chunk_size, text_len)
            if end < text_len:
                # Prefer snapping cleanly to a word or sentence boundary.
                sentence_break = max(text.rfind(". ", start, end), text.rfind("? ", start, end), text.rfind("! ", start, end))
                if sentence_break > start + int(chunk_size * 0.55):
                    end = sentence_break + 1
                else:
                    word_break = text.rfind(" ", start + int(chunk_size * 0.5), end)
                    if word_break > start:
                        end = word_break

            piece = text[start:end].strip()
            if piece:
                chunks.append(
                    TextChunk(
                        chunk_index=chunk_index,
                        page_number=page.page_number,
                        content=piece,
                    )
                )
                chunk_index += 1

            if end >= text_len:
                break

            next_start = max(start + 1, end - chunk_overlap)
            start = next_start

    return chunks
