from __future__ import annotations

import httpx

from app.services.gemini_service import GeminiClientWrapper, GeminiServiceError, get_gemini_client
from tests.conftest import make_sample_pdf_bytes, make_sample_png_bytes


class ErrorGeminiClient(GeminiClientWrapper):
    def __init__(self, exc: Exception):
        super().__init__(api_key="test-key", model="gemini-2.5-flash")
        self._exc = exc

    def generate_text(self, *args, **kwargs) -> str:
        raise self._exc

    def analyze_image(self, *args, **kwargs) -> str:
        raise self._exc


def test_gemini_error_translation_and_api_propagation(test_env):
    client = test_env["client"]
    app = test_env["app"]

    # Upload a doc first using the working mock
    pdf_bytes = make_sample_pdf_bytes(["Gemini API error resilience test content on page 1."])
    doc_id = client.post(
        "/api/documents/upload",
        files={"file": ("resilience.pdf", pdf_bytes, "application/pdf")},
    ).json()["document"]["id"]

    # 1. Missing API key translates cleanly to 503
    unconfigured = GeminiClientWrapper(api_key="", model="gemini-2.5-flash")
    app.dependency_overrides[get_gemini_client] = lambda: unconfigured
    r_missing = client.post("/api/chat", json={"message": "Tell me about resilience", "document_id": doc_id})
    assert r_missing.status_code == 503
    assert "not configured" in r_missing.json()["detail"].lower()

    # 2. Quota error (429) propagates safely without stack trace
    app.dependency_overrides[get_gemini_client] = lambda: ErrorGeminiClient(
        GeminiServiceError("Gemini API quota or rate limit exceeded.", status_code=429)
    )
    r_quota = client.post("/api/summarize/{}".format(doc_id), json={"mode": "detailed"})
    assert r_quota.status_code == 429
    assert "quota" in r_quota.json()["detail"].lower()

    # 3. Network error during image analysis translates via wrapper
    wrapper = GeminiClientWrapper(api_key="fake", model="gemini-2.5-flash")
    translated = wrapper._translate_api_error(httpx.ConnectError("connection reset"), "gemini-2.5-flash")
    assert translated.status_code == 503
    assert "network error" in translated.message.lower()

    # 4. Image endpoint returns structured error cleanly
    r_img = client.post(
        "/api/images/analyze",
        files={"file": ("sample.png", make_sample_png_bytes(), "image/png")},
        data={"prompt": "Describe"},
    )
    assert r_img.status_code == 429

    # 5. Model unavailable and API key errors map to safe HTTP codes
    from google.genai import errors

    api_401 = errors.APIError(401, {"error": {"message": "API key not valid"}})
    assert wrapper._translate_api_error(api_401, "gemini-2.5-flash").status_code == 401

    api_404 = errors.APIError(404, {"error": {"message": "Model not found"}})
    assert wrapper._translate_api_error(api_404, "gemini-bad-model").status_code == 502

    # 6. Automatic fallback rotates cleanly when primary model hits 429 quota
    class _FakeResponse:
        text = "Fallback model succeeded"

    class _FakeModels:
        def __init__(self):
            self.tried = []

        def generate_content(self, *, model, contents, config):
            self.tried.append(model)
            if model == "gemini-2.5-flash":
                raise errors.APIError(429, {"error": {"message": "Quota exceeded"}})
            return _FakeResponse()

    class _FakeClient:
        def __init__(self):
            self.models = _FakeModels()

    fb_wrapper = GeminiClientWrapper(api_key="test-key")
    fake_client = _FakeClient()
    fb_wrapper._build_client = lambda _key: fake_client
    out = fb_wrapper.generate_text("Hello")
    assert out == "Fallback model succeeded"
    assert len(fake_client.models.tried) == 2
    assert fake_client.models.tried[0] == "gemini-2.5-flash"
