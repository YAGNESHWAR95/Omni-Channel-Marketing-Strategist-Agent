"""Deterministic tests for the FastAPI web UI and Vercel serverless entrypoint."""

from __future__ import annotations

from fastapi.testclient import TestClient

from api.index import app as vercel_app
from src.web import app


def test_vercel_entrypoint_exports_fastapi_app():
    assert vercel_app is app


def test_index_serves_html_dashboard():
    client = TestClient(app)
    res = client.get("/")
    assert res.status_code == 200
    assert "Omni-Channel Marketing Strategist Agent" in res.text
    assert "/api/campaign" in res.text


def test_health_endpoint_reports_status_without_secrets(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["framework"] == "LangChain + LangGraph"
    assert data["api_key_configured"] is False
    assert data["tavily_configured"] is False

    fake_key = "AIzaSyHealthCheckDummySecret123456"
    fake_tavily = "tvly-HealthCheckDummyTavily123456"
    monkeypatch.setenv("GOOGLE_API_KEY", fake_key)
    monkeypatch.setenv("TAVILY_API_KEY", fake_tavily)
    res2 = client.get("/api/health")
    assert res2.status_code == 200
    assert res2.json()["api_key_configured"] is True
    assert res2.json()["tavily_configured"] is True
    assert fake_key not in res2.text
    assert fake_tavily not in res2.text


def test_campaign_endpoint_requires_api_key(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    client = TestClient(app)
    res = client.post(
        "/api/campaign",
        json={"goal": "Promote eco coffee cup", "channels": ["linkedin"]},
    )
    assert res.status_code == 503
    assert "GOOGLE_API_KEY" in res.json()["detail"]


def test_demo_endpoint_runs_full_pipeline_offline():
    client = TestClient(app)
    res = client.post(
        "/api/demo",
        json={
            "goal": "Promote our seasonal whole-grain loaf",
            "channels": ["linkedin", "email"],
            "include_reviewer": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "completed"
    assert [d["channel"] for d in data["generated_content"]["drafts"]] == [
        "linkedin",
        "email",
    ]
    assert data["quality_review"]["status"] == "pass"
    assert any("DEMO MODE" in w for w in data["warnings"])


def test_demo_endpoint_rejects_unsupported_channel():
    client = TestClient(app)
    res = client.post(
        "/api/demo",
        json={"goal": "Promote bakery loaf", "channels": ["tiktok"]},
    )
    assert res.status_code == 400
    assert "Unsupported channel" in res.json()["detail"]
