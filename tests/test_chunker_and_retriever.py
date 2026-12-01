from __future__ import annotations

from app.services.chunker import chunk_pages
from app.services.pdf_extractor import ExtractedPage, extract_pdf_text
from app.services.retriever import ChunkCandidate, TfidfRetriever
from tests.conftest import make_sample_pdf_bytes


def test_pdf_text_extraction_preserves_page_numbers():
    pdf_bytes = make_sample_pdf_bytes(
        [
            "First page describes neural networks.",
            "Second page describes vector indexing.",
        ]
    )
    result = extract_pdf_text(pdf_bytes)
    assert result.page_count == 2
    assert result.has_extractable_text
    assert result.pages[0].page_number == 1
    assert "neural networks" in result.pages[0].text
    assert result.pages[1].page_number == 2
    assert "vector indexing" in result.pages[1].text


def test_text_chunking_with_overlap_preserves_pages():
    long_p1 = " ".join(f"Sentence {i} discusses generative artificial intelligence models." for i in range(45))
    long_p2 = " ".join(f"Section {i} covers Google Cloud Run deployment patterns." for i in range(25))
    chunks = chunk_pages(
        [ExtractedPage(page_number=1, text=long_p1), ExtractedPage(page_number=2, text=long_p2)],
        chunk_size=300,
        chunk_overlap=60,
    )
    assert len(chunks) >= 4
    p1_chunks = [c for c in chunks if c.page_number == 1]
    p2_chunks = [c for c in chunks if c.page_number == 2]
    assert len(p1_chunks) >= 2
    assert len(p2_chunks) >= 1
    # Check sequential chunk_index
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_tfidf_retriever_ranks_relevant_chunk_first():
    retriever = TfidfRetriever()
    candidates = [
        ChunkCandidate("doc1", "guide.pdf", 0, 1, "Cooking pasta requires boiling salted water for ten minutes."),
        ChunkCandidate("doc1", "guide.pdf", 1, 2, "Cloud Run executes stateless containers and scales automatically to zero."),
        ChunkCandidate("doc1", "guide.pdf", 2, 3, "SQLite stores chat conversations and document chunk records locally."),
    ]
    hits = retriever.retrieve("How does Cloud Run scale containers?", candidates, top_k=2)
    assert len(hits) >= 1
    assert hits[0].page_number == 2
    assert "Cloud Run" in hits[0].content
    assert hits[0].score > 0.1
