from __future__ import annotations

import json
import re
from typing import List, Sequence

from sqlalchemy.orm import Session

from app.models.document import Document, DocumentChunk
from app.schemas.summarize import SummarizeResponse, SummaryMode
from app.services.gemini_service import GeminiClientWrapper, get_gemini_client

MAX_DIRECT_CHARS = 12000
MAP_BATCH_CHARS = 9000


def _parse_bullet_lines(raw_text: str) -> List[str]:
    lines: List[str] = []
    for line in raw_text.splitlines():
        cleaned = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()
        if cleaned:
            lines.append(cleaned)
    return lines


class SummarizerService:
    """Chunk-aware document summarization and report generator."""

    def __init__(self, gemini: GeminiClientWrapper | None = None):
        self.gemini = gemini or get_gemini_client()

    def _collect_context(self, chunks: Sequence[DocumentChunk], filename: str) -> str:
        """Condense large documents via map-reduce chunk summarization when needed."""
        formatted = [f"[Page {c.page_number}] {c.content}" for c in chunks]
        combined = "\n\n".join(formatted)
        if len(combined) <= MAX_DIRECT_CHARS:
            return combined

        # Map step: batch chunks and summarize each batch first
        batches: List[str] = []
        current_batch: List[str] = []
        current_len = 0

        for item in formatted:
            if current_len + len(item) > MAP_BATCH_CHARS and current_batch:
                batches.append("\n\n".join(current_batch))
                current_batch = [item]
                current_len = len(item)
            else:
                current_batch.append(item)
                current_len += len(item)

        if current_batch:
            batches.append("\n\n".join(current_batch))

        intermediate_summaries: List[str] = []
        for idx, batch_text in enumerate(batches, start=1):
            part_prompt = (
                f"Document: {filename} (Section {idx} of {len(batches)})\n\n"
                f"Extract the core facts, key definitions, and findings from the following pages. "
                f"Stay strictly faithful to the text and preserve page references.\n\n{batch_text}"
            )
            summary = self.gemini.generate_text(
                part_prompt,
                system_instruction="You summarize document sections accurately without adding outside claims.",
                temperature=0.15,
            )
            intermediate_summaries.append(f"Section {idx} Notes:\n{summary}")

        return "\n\n".join(intermediate_summaries)

    def summarize_document(
        self,
        db: Session,
        document: Document,
        mode: SummaryMode = "full_report",
        force_regenerate: bool = False,
    ) -> SummarizeResponse:
        chunks = document.chunks
        if not chunks:
            raise ValueError("This document has no extractable text chunks to summarize.")

        cached_key_points = json.loads(document.key_points_json) if document.key_points_json else []
        cached_definitions = json.loads(document.definitions_json) if document.definitions_json else []

        # Return cached data when available and not forced
        if not force_regenerate:
            if mode == "short" and document.short_summary:
                return self._build_response(document, mode, cached_key_points, cached_definitions)
            if mode == "detailed" and document.detailed_summary:
                return self._build_response(document, mode, cached_key_points, cached_definitions)
            if mode == "key_points" and cached_key_points:
                return self._build_response(document, mode, cached_key_points, cached_definitions)
            if mode == "definitions" and cached_definitions:
                return self._build_response(document, mode, cached_key_points, cached_definitions)
            if mode == "conclusions" and document.conclusions:
                return self._build_response(document, mode, cached_key_points, cached_definitions)
            if mode == "full_report" and document.full_report and document.detailed_summary:
                return self._build_response(document, mode, cached_key_points, cached_definitions)

        context = self._collect_context(chunks, document.filename)

        if mode == "short":
            prompt = (
                f"Document: {document.filename}\n\n"
                "Write a concise 2-4 sentence executive summary of this document based strictly on the provided text.\n\n"
                f"{context}"
            )
            document.short_summary = self.gemini.generate_text(
                prompt,
                system_instruction="Provide a concise, grounded summary using only the provided document content.",
                temperature=0.2,
            )

        elif mode == "detailed":
            prompt = (
                f"Document: {document.filename}\n\n"
                "Write a thorough, well-structured detailed summary covering all major topics, mechanisms, and findings "
                "using only the provided document text. Include page references where helpful.\n\n"
                f"{context}"
            )
            document.detailed_summary = self.gemini.generate_text(
                prompt,
                system_instruction="Provide a detailed, factual summary grounded strictly in the uploaded document.",
                temperature=0.2,
            )

        elif mode == "key_points":
            prompt = (
                f"Document: {document.filename}\n\n"
                "Extract 5 to 8 concise key bullet points summarizing the most important information in this document. "
                "Return one bullet per line.\n\n"
                f"{context}"
            )
            raw = self.gemini.generate_text(
                prompt,
                system_instruction="Extract strictly document-grounded key points.",
                temperature=0.15,
            )
            cached_key_points = _parse_bullet_lines(raw)
            document.key_points_json = json.dumps(cached_key_points)

        elif mode == "definitions":
            prompt = (
                f"Document: {document.filename}\n\n"
                "Extract important technical terms and their definitions as explained in this document. "
                "Format each line as 'Term: Definition'. If no formal definitions appear, state that clearly.\n\n"
                f"{context}"
            )
            raw = self.gemini.generate_text(
                prompt,
                system_instruction="Extract terminology and definitions strictly from the uploaded document.",
                temperature=0.15,
            )
            cached_definitions = _parse_bullet_lines(raw)
            document.definitions_json = json.dumps(cached_definitions)

        elif mode == "conclusions":
            prompt = (
                f"Document: {document.filename}\n\n"
                "Summarize the main conclusions, outcomes, or recommendations stated in this document.\n\n"
                f"{context}"
            )
            document.conclusions = self.gemini.generate_text(
                prompt,
                system_instruction="Summarize conclusions strictly from the provided document.",
                temperature=0.2,
            )

        else:  # full_report
            prompt = (
                f"Document: {document.filename}\n\n"
                "Generate a structured JSON analysis report based ONLY on the provided text. "
                "Return valid JSON with exact keys:\n"
                "{\n"
                '  "short_summary": "2-3 sentence overview",\n'
                '  "detailed_summary": "multi-paragraph detailed synthesis",\n'
                '  "key_points": ["point 1", "point 2", ...],\n'
                '  "definitions": ["Term: explanation", ...],\n'
                '  "conclusions": "final conclusions paragraph"\n'
                "}\n\n"
                f"{context}"
            )
            raw_json = self.gemini.generate_text(
                prompt,
                system_instruction="Return strictly grounded JSON matching the requested schema. Do not invent facts.",
                temperature=0.15,
            )
            parsed = self._parse_full_report_json(raw_json)
            document.short_summary = parsed["short_summary"] or document.short_summary
            document.detailed_summary = parsed["detailed_summary"]
            cached_key_points = parsed["key_points"]
            cached_definitions = parsed["definitions"]
            document.key_points_json = json.dumps(cached_key_points)
            document.definitions_json = json.dumps(cached_definitions)
            document.conclusions = parsed["conclusions"]
            document.full_report = self._format_markdown_report(document.filename, parsed)

        db.add(document)
        db.commit()
        db.refresh(document)

        return self._build_response(document, mode, cached_key_points, cached_definitions)

    @staticmethod
    def _parse_full_report_json(raw: str) -> dict:
        cleaned = raw.strip()
        fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
        if fenced:
            cleaned = fenced.group(1)
        try:
            data = json.loads(cleaned)
            if isinstance(data, dict):
                return {
                    "short_summary": str(data.get("short_summary") or "").strip(),
                    "detailed_summary": str(data.get("detailed_summary") or "").strip(),
                    "key_points": [str(x).strip() for x in (data.get("key_points") or []) if str(x).strip()],
                    "definitions": [str(x).strip() for x in (data.get("definitions") or []) if str(x).strip()],
                    "conclusions": str(data.get("conclusions") or "").strip(),
                }
        except json.JSONDecodeError:
            pass

        return {
            "short_summary": cleaned[:400],
            "detailed_summary": cleaned,
            "key_points": _parse_bullet_lines(cleaned)[:6],
            "definitions": [],
            "conclusions": "See detailed summary above.",
        }

    @staticmethod
    def _format_markdown_report(filename: str, parsed: dict) -> str:
        sections = [f"# Document Analysis Report: {filename}"]
        if parsed.get("short_summary"):
            sections.append(f"## Executive Summary\n{parsed['short_summary']}")
        if parsed.get("detailed_summary"):
            sections.append(f"## Detailed Summary\n{parsed['detailed_summary']}")
        if parsed.get("key_points"):
            bullets = "\n".join(f"- {item}" for item in parsed["key_points"])
            sections.append(f"## Key Points\n{bullets}")
        if parsed.get("definitions"):
            defs = "\n".join(f"- {item}" for item in parsed["definitions"])
            sections.append(f"## Important Definitions\n{defs}")
        if parsed.get("conclusions"):
            sections.append(f"## Conclusions\n{parsed['conclusions']}")
        return "\n\n".join(sections)

    @staticmethod
    def _build_response(
        document: Document,
        mode: SummaryMode,
        key_points: List[str],
        definitions: List[str],
    ) -> SummarizeResponse:
        return SummarizeResponse(
            document_id=document.id,
            filename=document.filename,
            mode=mode,
            short_summary=document.short_summary,
            detailed_summary=document.detailed_summary,
            key_points=key_points,
            definitions=definitions,
            conclusions=document.conclusions,
            full_report=document.full_report,
        )
