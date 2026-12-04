"""Security tests for headers, rate limiting, JWT strength, and AI internal key forwarding."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.security import create_access_token


def test_security_headers_and_auth_no_store(client: TestClient) -> None:
    providers = client.get("/api/auth/providers")
    assert providers.status_code == 200
    assert providers.headers["X-Content-Type-Options"] == "nosniff"
    assert providers.headers["X-Frame-Options"] == "DENY"
    assert providers.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in providers.headers["Permissions-Policy"]
    assert providers.headers["Cache-Control"] == "no-store"


def test_jwt_secret_minimum_length_enforced() -> None:
    weak_settings = replace(get_settings(), jwt_secret="too-short-secret")
    with pytest.raises(RuntimeError, match="at least 32 bytes"):
        create_access_token("user-1", settings=weak_settings)


def test_auth_rate_limiter_blocks_excessive_bursts(client: TestClient) -> None:
    # AUTH_RATE_LIMIT_PER_MIN defaults to 20 per IP in a 60s window
    limiter = client.app.state.rate_limiter
    limiter.reset()
    try:
        for _ in range(20):
            resp = client.post(
                "/api/auth/login",
                json={"email": "nobody@example.com", "password": "wrong-password"},
            )
            assert resp.status_code in (401, 422)

        blocked = client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "wrong-password"},
        )
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
        assert blocked.headers["X-Content-Type-Options"] == "nosniff"
    finally:
        limiter.reset()
