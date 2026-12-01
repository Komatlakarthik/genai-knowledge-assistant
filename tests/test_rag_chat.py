from __future__ import annotations

from tests.conftest import make_sample_pdf_bytes


def test_rag_answer_generation_missing_info_and_history_persistence(test_env):
    client = test_env["client"]
    mock_gemini = test_env["mock_gemini"]

    pdf_bytes = make_sample_pdf_bytes(
        [
            "The Generative AI Knowledge Assistant uses PyMuPDF for PDF text extraction and TF-IDF for retrieval.",
            "Cloud Run deploys containerized FastAPI backends with least-privilege IAM roles.",
        ]
    )
    upload = client.post(
        "/api/documents/upload",
        files={"file": ("architecture.pdf", pdf_bytes, "application/pdf")},
    )
    doc_id = upload.json()["document"]["id"]

    # Grounded question
    chat1 = client.post(
        "/api/chat",
        json={"message": "What does the assistant use for PDF extraction and retrieval?", "document_id": doc_id},
    )
    assert chat1.status_code == 200
    data1 = chat1.json()
    convo_id = data1["conversation_id"]
    assert len(data1["sources"]) >= 1
    assert data1["sources"][0]["filename"] == "architecture.pdf"
    assert data1["sources"][0]["page_number"] == 1
    assert "Page 1" in data1["assistant_message"]["content"]

    # Missing-information question (zero TF-IDF overlap)
    chat2 = client.post(
        "/api/chat",
        json={
            "message": "What is the recipe for chocolate lava cake?",
            "conversation_id": convo_id,
            "document_id": doc_id,
        },
    )
    assert chat2.status_code == 200
    data2 = chat2.json()
    assert data2["sources"] == []
    assert "do not contain enough information" in data2["assistant_message"]["content"].lower()
    # Verify follow-up history was passed to Gemini
    assert len(mock_gemini.calls[-1]["history"]) == 2

    # Feedback endpoint updates persisted message
    msg_id = data1["assistant_message"]["id"]
    fb = client.post(f"/api/chat/messages/{msg_id}/feedback", json={"feedback": "like"})
    assert fb.status_code == 200
    assert fb.json()["feedback"] == "like"

    # History endpoints list and reload full conversation
    hist_list = client.get("/api/history")
    assert hist_list.status_code == 200
    assert len(hist_list.json()) == 1
    assert hist_list.json()[0]["message_count"] == 4

    hist_detail = client.get(f"/api/history/{convo_id}")
    assert hist_detail.status_code == 200
    assert len(hist_detail.json()["messages"]) == 4

    # Delete conversation
    del_hist = client.delete(f"/api/history/{convo_id}")
    assert del_hist.status_code == 200
    assert client.get(f"/api/history/{convo_id}").status_code == 404
