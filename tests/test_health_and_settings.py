from __future__ import annotations


def test_health_endpoint(test_env):
    client = test_env["client"]
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database"] == "ok"
    assert data["gemini_configured"] is True
    assert data["model"] == "gemini-2.5-flash"


def test_settings_never_exposes_full_api_key(test_env):
    client = test_env["client"]
    resp = client.get("/api/settings")
    assert resp.status_code == 200
    data = resp.json()
    assert data["api_configured"] is True
    assert "AIzaSyTestSecretKey987654" not in str(data)
    assert data["masked_api_key"].startswith("AIza")
    assert data["masked_api_key"].endswith("7654")
    assert "••••••" in data["masked_api_key"]


def test_frontend_root_serves_html(test_env):
    client = test_env["client"]
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Generative AI Knowledge Assistant" in resp.text
