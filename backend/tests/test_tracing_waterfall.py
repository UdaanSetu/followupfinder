"""Tests for Application Insights-style parent-child dependency trace waterfall & payload redaction."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from app.core.config import Settings
from app.core.tracing import configure_tracing, sanitize_payload
from app.services.ai_client import AIClient
from app.services.exceptions import ExternalServiceError


def test_sanitize_payload_redacts_secrets_and_truncates() -> None:
    raw = (
        b'{"email":"user@example.com","password":"SuperSecretPassword!","token":"tok123","text":"Call tomorrow"}'
    )
    sanitized = sanitize_payload(raw, "application/json", max_len=200)
    assert "SuperSecretPassword!" not in sanitized
    assert "tok123" not in sanitized
    assert '"password": "***"' in sanitized
    assert '"token": "***"' in sanitized
    assert "Call tomorrow" in sanitized


def test_request_and_dependency_spans_form_parent_child_waterfall(client: TestClient) -> None:
    from tests.conftest import register_and_login

    provider = configure_tracing("followupfinder-test", "1.0.0", "")
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))

    auth = register_and_login(client)
    exporter.clear()

    headers = dict(auth["headers"])
    headers["traceparent"] = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
    headers["X-Correlation-ID"] = "ff-waterfall-101"
    headers["X-Flow-ID"] = "flow-test-999"
    headers["X-Flow-Step"] = "3_manual_submit"

    resp = client.post(
        "/api/contacts",
        headers=headers,
        json={"name": "Waterfall Lead", "organization": "Tempo Corp"},
    )
    assert resp.status_code == 201
    assert resp.headers["X-Trace-ID"] == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert resp.headers["X-Flow-ID"] == "flow-test-999"

    # Health & metrics probes are filtered out by _NoiseFilterSampler
    health_resp = client.get("/livez")
    assert health_resp.status_code == 200

    spans = exporter.get_finished_spans()
    assert len(spans) >= 1
    assert not any(s.name.endswith("/livez") for s in spans)
    root = next(s for s in spans if s.name == "POST /api/contacts")
    assert root.attributes["correlation.id"] == "ff-waterfall-101"
    assert root.attributes["flow.id"] == "flow-test-999"
    assert root.attributes["flow.step"] == "3_manual_submit"
    assert root.attributes["http.status_code"] == 201
    assert "Waterfall Lead" in str(root.attributes["http.request.payload"])
    assert "Waterfall Lead" in str(root.attributes["http.response.payload"])
    assert "***" in str(root.attributes["http.request.headers"])
    assert "duration_ms" in root.attributes


@pytest.mark.anyio
async def test_failed_ai_dependency_marks_child_span_error() -> None:
    provider = configure_tracing("followupfinder-test", "1.0.0", "")
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    exporter.clear()

    bad_ai = AIClient(
        Settings(
            app_name="Test",
            app_version="1.0.0",
            environment="test",
            mongodb_uri="",
            mongodb_database="followupfinder_test",
            ai_service_url="http://127.0.0.1:59999",
            ai_service_timeout_seconds=0.5,
            jwt_secret="pytest-only-secret-key-do-not-use-in-prod-32chars",
            jwt_algorithm="HS256",
            jwt_expire_minutes=60,
            cors_origins=["http://localhost:3000"],
            frontend_url="http://localhost:3000",
            allow_public_signup=True,
            google_client_id="",
            google_client_secret="",
            google_redirect_uri="http://localhost:8002/api/auth/google/callback",
            public_backend_url="",
            ntfy_base_url="https://ntfy.sh",
            reminder_poll_interval_seconds=60,
            smtp_host="",
            smtp_port=587,
            smtp_user="",
            smtp_password="",
            smtp_from_email="",
            smtp_use_tls=True,
        )
    )
    try:
        try:
            await bad_ai.extract("Call tomorrow")
            assert False, "Expected ExternalServiceError"
        except ExternalServiceError:
            pass
    finally:
        await bad_ai.close()

    spans = exporter.get_finished_spans()
    ai_span = next(s for s in spans if "59999/extract" in s.name)
    assert ai_span.status.status_code == StatusCode.ERROR
    assert "error.message" in ai_span.attributes
