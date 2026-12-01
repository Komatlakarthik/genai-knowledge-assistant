from __future__ import annotations

from tests.conftest import make_sample_pdf_bytes


def test_short_detailed_and_full_report_summarization(test_env):
    client = test_env["client"]
    mock_gemini = test_env["mock_gemini"]

    # Create a large enough multi-page PDF to verify summarization modes
    pages = [
        f"Page {i}: Generative AI architectures combine retrieval pipelines with large language models."
        for i in range(1, 5)
    ]
    upload = client.post(
        "/api/documents/upload",
        files={"file": ("genai_overview.pdf", make_sample_pdf_bytes(pages), "application/pdf")},
    )
    doc_id = upload.json()["document"]["id"]

    # Short summary (cached from upload, or regenerated)
    short_resp = client.post(f"/api/summarize/{doc_id}", json={"mode": "short"})
    assert short_resp.status_code == 200
    assert short_resp.json()["short_summary"]

    # Detailed summary
    det_resp = client.post(f"/api/summarize/{doc_id}", json={"mode": "detailed"})
    assert det_resp.status_code == 200
    assert "Detailed summary" in det_resp.json()["detailed_summary"]

    # Full report
    rep_resp = client.post(f"/api/summarize/{doc_id}", json={"mode": "full_report"})
    assert rep_resp.status_code == 200
    rep = rep_resp.json()
    assert len(rep["key_points"]) >= 2
    assert len(rep["definitions"]) >= 1
    assert "Document Analysis Report" in rep["full_report"]
    assert len(mock_gemini.calls) >= 3


def test_large_document_triggers_map_reduce_chunk_summarization(test_env):
    client = test_env["client"]
    mock_gemini = test_env["mock_gemini"]

    # Generate >13,000 characters across pages to trigger map-reduce batching
    long_page = " ".join(
        f"Paragraph {i}: Google Cloud Run scales stateless containers automatically from zero."
        for i in range(25)
    )
    pages = [long_page for _ in range(10)]
    upload = client.post(
        "/api/documents/upload",
        files={"file": ("large_report.pdf", make_sample_pdf_bytes(pages), "application/pdf")},
    )
    assert upload.status_code == 201
    doc_id = upload.json()["document"]["id"]
    calls_before = len(mock_gemini.calls)

    det_resp = client.post(f"/api/summarize/{doc_id}", json={"mode": "detailed"})
    assert det_resp.status_code == 200
    calls_after = len(mock_gemini.calls)
    # Expect >= 2 map calls + 1 reduce call
    assert (calls_after - calls_before) >= 3
