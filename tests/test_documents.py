from __future__ import annotations

from tests.conftest import make_blank_pdf_bytes, make_sample_pdf_bytes


def test_valid_pdf_upload_extraction_and_deletion(test_env):
    client = test_env["client"]
    upload_dir = test_env["upload_dir"]

    pdf_bytes = make_sample_pdf_bytes(
        [
            "Page 1: Retrieval Augmented Generation connects Gemini with uploaded PDF chunks.",
            "Page 2: FastAPI serves REST endpoints and stores metadata in SQLite.",
        ]
    )

    resp = client.post(
        "/api/documents/upload",
        files={"file": ("rag_guide.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 201
    payload = resp.json()
    doc = payload["document"]
    assert doc["filename"] == "rag_guide.pdf"
    assert doc["page_count"] == 2
    assert doc["chunk_count"] >= 2
    assert doc["status"] == "ready"
    assert "Cloud Run" in doc["short_summary"]

    # Stored file must exist inside private upload_dir
    stored_files = list(upload_dir.iterdir())
    assert len(stored_files) == 1

    # Detail endpoint returns extracted chunks with page numbers
    detail = client.get(f"/api/documents/{doc['id']}")
    assert detail.status_code == 200
    chunks = detail.json()["chunks"]
    assert chunks[0]["page_number"] == 1
    assert any(c["page_number"] == 2 for c in chunks)

    # Delete removes DB row and disk file
    del_resp = client.delete(f"/api/documents/{doc['id']}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True
    assert list(upload_dir.iterdir()) == []
    assert client.get(f"/api/documents/{doc['id']}").status_code == 404


def test_invalid_pdf_uploads_rejected(test_env):
    client = test_env["client"]

    # Wrong extension
    resp1 = client.post(
        "/api/documents/upload",
        files={"file": ("notes.txt", b"plain text", "text/plain")},
    )
    assert resp1.status_code == 400

    # Fake PDF header
    resp2 = client.post(
        "/api/documents/upload",
        files={"file": ("fake.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert resp2.status_code == 400

    # Empty file
    resp3 = client.post(
        "/api/documents/upload",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert resp3.status_code == 400


def test_scanned_blank_pdf_reports_ocr_not_supported(test_env):
    client = test_env["client"]
    blank_pdf = make_blank_pdf_bytes()

    resp = client.post(
        "/api/documents/upload",
        files={"file": ("scanned.pdf", blank_pdf, "application/pdf")},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["document"]["status"] == "ocr_required"
    assert "OCR is not yet supported" in data["warning"]
