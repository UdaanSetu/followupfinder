"""Tests for backend observability endpoints: /health, /info, /metrics, and /prometheus."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_info_and_health_endpoints(client: TestClient) -> None:
    livez = client.get("/livez")
    assert livez.status_code == 200
    assert livez.json() == {"status": "alive"}

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert "version" in health.json()

    for path in ("/info", "/api/info"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert "X-Request-ID" in resp.headers
        body = resp.json()
        assert body["name"] == "FollowUpFinder Backend"
        assert "version" in body
        assert "uptime_seconds" in body
        assert "cpu_seconds_total" in body["process"]
        assert "memory_rss_mb" in body["process"]
        assert "features" in body
        assert "mongodb_uri" not in body
        assert "jwt_secret" not in body


def test_prometheus_and_metrics_endpoints(client: TestClient) -> None:
    # Trigger a request first so request counters & latency histogram are populated
    client.get("/info")

    for path in ("/metrics", "/api/metrics", "/prometheus", "/api/prometheus"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/plain")
        text = resp.text
        assert "followupfinder_app_info" in text
        assert "followupfinder_process_uptime_seconds" in text
        assert "process_cpu_seconds_total" in text
        assert "process_resident_memory_bytes" in text
        assert "followupfinder_http_requests_total" in text
        assert "followupfinder_http_request_duration_seconds_bucket" in text
        assert 'path="/info"' in text


def test_correlation_id_propagates_to_headers_activities_and_extraction_logs(
    client: TestClient,
) -> None:
    from tests.conftest import register_and_login

    auth = register_and_login(client)
    headers = dict(auth["headers"])
    cid = "ff-trace-abc12345"
    headers["X-Correlation-ID"] = cid

    # Extract draft -> stored in extraction_logs with exact correlation_id
    ext = client.post(
        "/api/followups/extract",
        headers=headers,
        json={"text": "Rahul gave a quotation of 50000. Call tomorrow."},
    )
    assert ext.status_code == 200
    assert ext.headers["X-Correlation-ID"] == cid

    # Create contact -> stored in activities with exact correlation_id
    contact = client.post(
        "/api/contacts",
        headers=headers,
        json={"name": "Trace Contact", "organization": "Trace Corp"},
    )
    assert contact.status_code == 201
    assert contact.headers["X-Correlation-ID"] == cid

    logs = client.get("/api/followups/extraction-logs", headers=auth["headers"]).json()["items"]
    assert logs[0]["correlation_id"] == cid

    acts = client.get("/api/activities", headers=auth["headers"]).json()["items"]
    assert acts[0]["correlation_id"] == cid
