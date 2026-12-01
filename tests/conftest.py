from __future__ import annotations

import asyncio
from io import BytesIO
from pathlib import Path
from typing import Any, List, Optional, Sequence

import fitz
import httpx
import pytest
from PIL import Image
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import create_app
from app.services.gemini_service import GeminiClientWrapper, get_gemini_client


class SyncASGIClient:
    """Compatibility wrapper over httpx.AsyncClient + ASGITransport across httpx 0.27/0.28+."""

    def __init__(self, app):
        self.app = app
        self._transport = httpx.ASGITransport(app=app)

    def request(self, method: str, url: str, **kwargs):
        async def _call():
            async with httpx.AsyncClient(
                transport=self._transport,
                base_url="http://testserver",
            ) as ac:
                return await ac.request(method, url, **kwargs)

        return asyncio.run(_call())

    def get(self, url: str, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs):
        return self.request("POST", url, **kwargs)

    def delete(self, url: str, **kwargs):
        return self.request("DELETE", url, **kwargs)


class MockGeminiClient(GeminiClientWrapper):
    """Deterministic mocked Gemini wrapper for automated tests."""

    def __init__(self):
        super().__init__(api_key="test-mock-key-123456", model="gemini-2.5-flash")
        self.calls: List[dict[str, Any]] = []

    def generate_text(
        self,
        prompt: str,
        *,
        system_instruction: Optional[str] = None,
        temperature: float = 0.2,
        history: Optional[Sequence[dict[str, str]]] = None,
    ) -> str:
        self.calls.append(
            {
                "kind": "text",
                "prompt": prompt,
                "system_instruction": system_instruction,
                "temperature": temperature,
                "history": list(history or []),
            }
        )
        if "Return valid JSON with exact keys" in prompt:
            return (
                '{"short_summary": "Short executive overview of the uploaded document.", '
                '"detailed_summary": "Detailed multi-paragraph summary grounded in pages 1-2.", '
                '"key_points": ["Uses Cloud Run for hosting", "Uses TF-IDF retrieval"], '
                '"definitions": ["RAG: Retrieval-Augmented Generation"], '
                '"conclusions": "The system answers grounded questions accurately."}'
            )
        if "No matching passages in the uploaded document(s)" in prompt:
            return "The uploaded documents do not contain enough information to answer this question."
        if "concise 2-4 sentence executive summary" in prompt:
            return "This document explains Cloud Run hosting and TF-IDF retrieval-augmented generation."
        if "thorough, well-structured detailed summary" in prompt:
            return "Detailed summary: Page 1 introduces RAG architecture and Page 2 covers Cloud Run deployment."
        if "Extract 5 to 8 concise key bullet points" in prompt:
            return "- Grounded retrieval using TF-IDF\n- Cloud Run serverless hosting"
        return (
            "Based on the uploaded document (Page 1), the Generative AI Knowledge Assistant uses "
            "TF-IDF retrieval and Cloud Run deployment."
        )

    def analyze_image(self, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        self.calls.append(
            {
                "kind": "image",
                "size": len(image_bytes),
                "mime_type": mime_type,
                "prompt": prompt,
            }
        )
        return (
            f"Mock multimodal analysis ({mime_type}):\n"
            "- Blue geometric square shape\n"
            "- Clean solid background"
        )


def make_sample_pdf_bytes(pages: Sequence[str]) -> bytes:
    """Create a valid in-memory PDF with PyMuPDF containing the given page texts."""
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(fitz.Rect(50, 50, 545, 790), text, fontsize=10)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def make_blank_pdf_bytes() -> bytes:
    """Create a PDF containing a page with zero extractable text."""
    doc = fitz.open()
    doc.new_page()
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def make_sample_png_bytes(color: tuple[int, int, int] = (22, 119, 255)) -> bytes:
    img = Image.new("RGB", (120, 80), color=color)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_assistant.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("APP_ENV", "testing")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("UPLOAD_DIR", upload_dir.as_posix())
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTestSecretKey987654")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    get_settings.cache_clear()

    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _set_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    from app.models import conversation, document, message  # noqa: F401

    Base.metadata.create_all(bind=engine)

    mock_gemini = MockGeminiClient()
    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_gemini_client] = lambda: mock_gemini

    yield {
        "client": SyncASGIClient(app),
        "app": app,
        "mock_gemini": mock_gemini,
        "upload_dir": upload_dir,
        "session_factory": TestingSessionLocal,
    }

    app.dependency_overrides.clear()
    engine.dispose()
    get_settings.cache_clear()
