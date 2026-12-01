from __future__ import annotations

from tests.conftest import make_sample_png_bytes


def test_image_upload_and_multimodal_analysis(test_env):
    client = test_env["client"]
    mock_gemini = test_env["mock_gemini"]

    png_bytes = make_sample_png_bytes()
    resp = client.post(
        "/api/images/analyze",
        files={"file": ("skyline.png", png_bytes, "image/png")},
        data={"prompt": "Identify key objects in this image."},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["filename"] == "skyline.png"
    assert data["mime_type"] == "image/png"
    assert data["width"] == 120
    assert data["height"] == 80
    assert "Mock multimodal analysis" in data["analysis"]
    assert mock_gemini.calls[-1]["kind"] == "image"


def test_invalid_image_rejected(test_env):
    client = test_env["client"]

    # Unsupported extension
    r1 = client.post(
        "/api/images/analyze",
        files={"file": ("doc.pdf", b"%PDF-1.4", "application/pdf")},
        data={"prompt": "Describe"},
    )
    assert r1.status_code == 400

    # Corrupt PNG bytes
    r2 = client.post(
        "/api/images/analyze",
        files={"file": ("broken.png", b"not_a_png", "image/png")},
        data={"prompt": "Describe"},
    )
    assert r2.status_code == 400
