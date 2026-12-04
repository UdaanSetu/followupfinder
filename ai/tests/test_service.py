from fastapi.testclient import TestClient

import sys
from unittest.mock import MagicMock
sys.modules['torch'] = MagicMock()
sys.modules['peft'] = MagicMock()
sys.modules['transformers'] = MagicMock()

from ai import service


def test_health(monkeypatch):
    monkeypatch.setattr(service, "load_model", lambda: (None, None, "cpu"))

    with TestClient(service.app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "model_loaded": True,
        "device": "cpu",
    }


def test_extract(monkeypatch):
    expected = {
        "contact": {"name": "Rahul", "organization": None},
        "event": {
            "type": "quotation",
            "description": "website",
            "amount": 50000,
            "currency": "INR",
            "status": "completed",
        },
        "followup": {
            "required": True,
            "action": "call",
            "date_expression": "Friday",
        },
    }
    monkeypatch.setattr(service, "load_model", lambda: (None, None, "cpu"))
    monkeypatch.setattr(service, "extract_followup", lambda text: expected)

    with TestClient(service.app) as client:
        response = client.post(
            "/extract",
            json={"text": "Rahul ko quotation bhej diya, Friday ko call karna hai."},
        )

    assert response.status_code == 200
    assert response.json() == expected


def test_extract_rejects_empty_text(monkeypatch):
    monkeypatch.setattr(service, "load_model", lambda: (None, None, "cpu"))

    with TestClient(service.app) as client:
        response = client.post("/extract", json={"text": ""})

    assert response.status_code == 422


def test_extract_rejects_missing_text(monkeypatch):
    monkeypatch.setattr(service, "load_model", lambda: (None, None, "cpu"))

    with TestClient(service.app) as client:
        response = client.post("/extract", json={})

    assert response.status_code == 422


def test_ai_info_and_prometheus_metrics(monkeypatch):
    monkeypatch.setattr(service, "load_model", lambda: (None, None, "cpu"))

    with TestClient(service.app) as client:
        info_resp = client.get("/info")
        assert info_resp.status_code == 200
        assert info_resp.json()["model"] == "Qwen3-0.6B"
        assert "memory_rss_mb" in info_resp.json()["process"]

        metrics_resp = client.get("/metrics")
        assert metrics_resp.status_code == 200
        assert "process_cpu_seconds_total" in metrics_resp.text
        assert "process_resident_memory_bytes" in metrics_resp.text
        assert "followupfinder_ai_extract_requests_total" in metrics_resp.text


def test_extract_requires_internal_api_key_when_configured(monkeypatch):
    monkeypatch.setenv("AI_INTERNAL_API_KEY", "test-internal-ai-secret-key")
    monkeypatch.setattr(service, "load_model", lambda: (None, None, "cpu"))
    monkeypatch.setattr(service, "extract_followup", lambda text: {"ok": True})

    with TestClient(service.app) as client:
        denied = client.post("/extract", json={"text": "Call Rahul tomorrow"})
        assert denied.status_code == 401

        allowed = client.post(
            "/extract",
            headers={"X-AI-API-Key": "test-internal-ai-secret-key"},
            json={"text": "Call Rahul tomorrow"},
        )
        assert allowed.status_code == 200
        assert allowed.json() == {"ok": True}
