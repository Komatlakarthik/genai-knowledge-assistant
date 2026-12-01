from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


@dataclass
class ChunkCandidate:
    document_id: str
    filename: str
    chunk_index: int
    page_number: int
    content: str


@dataclass
class RetrievedChunk:
    document_id: str
    filename: str
    chunk_index: int
    page_number: int
    content: str
    score: float


class TfidfRetriever:
    """TF-IDF + cosine similarity retriever over stored document chunks."""

    def retrieve(
        self,
        query: str,
        candidates: Sequence[ChunkCandidate],
        top_k: int = 5,
        min_score: float = 0.01,
    ) -> list[RetrievedChunk]:
        clean_query = (query or "").strip()
        if not clean_query or not candidates:
            return []

        corpus = [item.content for item in candidates]

        try:
            vectorizer = TfidfVectorizer(
                stop_words="english",
                ngram_range=(1, 2),
                sublinear_tf=True,
            )
            doc_matrix = vectorizer.fit_transform(corpus)
        except ValueError:
            # Fallback if all terms are stop words or single characters
            try:
                vectorizer = TfidfVectorizer(
                    token_pattern=r"(?u)\b\w+\b",
                    ngram_range=(1, 2),
                )
                doc_matrix = vectorizer.fit_transform(corpus)
            except ValueError:
                return []

        query_vec = vectorizer.transform([clean_query])
        scores = cosine_similarity(query_vec, doc_matrix).flatten()

        ranked_indices = scores.argsort()[::-1]
        results: list[RetrievedChunk] = []

        for idx in ranked_indices:
            score = float(scores[idx])
            if score < min_score:
                continue
            cand = candidates[int(idx)]
            results.append(
                RetrievedChunk(
                    document_id=cand.document_id,
                    filename=cand.filename,
                    chunk_index=cand.chunk_index,
                    page_number=cand.page_number,
                    content=cand.content,
                    score=round(score, 4),
                )
            )
            if len(results) >= top_k:
                break

        return results
