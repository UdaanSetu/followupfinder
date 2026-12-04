"""API tests for authentication, users, contacts, and multi-user isolation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.services.auth_service import AuthService
from tests.conftest import register_and_login


def test_auth_register_login_and_me(client: TestClient) -> None:
    auth = register_and_login(client)
    assert auth["user"]["email"] == "anand@example.com"
    assert "password_hash" not in auth["user"]

    # Duplicate email returns 409
    dup = client.post(
        "/api/auth/register",
        json={"name": "Anand 2", "email": "anand@example.com", "password": "AnotherPass123!"},
    )
    assert dup.status_code == 409

    # Wrong password returns 401
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "anand@example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # Unauthenticated /me returns 401
    assert client.get("/api/auth/me").status_code == 401

    # Authenticated /me returns profile
    me = client.get("/api/auth/me", headers=auth["headers"])
    assert me.status_code == 200
    assert me.json()["name"] == "Anand Kumar"


def test_contacts_crud_and_user_isolation(client: TestClient) -> None:
    user_a = register_and_login(client, name="User A", email="usera@example.com")
    user_b = register_and_login(client, name="User B", email="userb@example.com")

    created = client.post(
        "/api/contacts",
        headers=user_a["headers"],
        json={
            "name": "Rahul Sharma",
            "organization": "ABC Technologies",
            "phone": "+919876543210",
            "email": "rahul@example.com",
            "notes": "Website client",
        },
    )
    assert created.status_code == 201, created.text
    contact_id = created.json()["id"]

    # List with search filter
    listed = client.get("/api/contacts?q=ABC", headers=user_a["headers"])
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["name"] == "Rahul Sharma"

    # Update contact
    updated = client.put(
        f"/api/contacts/{contact_id}",
        headers=user_a["headers"],
        json={"notes": "Updated notes for website project"},
    )
    assert updated.status_code == 200
    assert updated.json()["notes"] == "Updated notes for website project"

    # User B cannot see or edit User A's contact
    assert client.get(f"/api/contacts/{contact_id}", headers=user_b["headers"]).status_code == 404
    assert (
        client.put(
            f"/api/contacts/{contact_id}",
            headers=user_b["headers"],
            json={"name": "Hijacked"},
        ).status_code
        == 404
    )

    # Activities recorded for create & update
    activities = client.get("/api/activities", headers=user_a["headers"])
    assert activities.status_code == 200
    types = {item["type"] for item in activities.json()["items"]}
    assert {"contact_created", "contact_updated"}.issubset(types)

    # Invalid ObjectId returns 400
    assert client.get("/api/contacts/not-an-id", headers=user_a["headers"]).status_code == 400


def test_google_oauth_login_callback_and_public_signup_toggle(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    oauth_settings = Settings(
        app_name="FollowUpFinder Test",
        app_version="1.0.0",
        environment="test",
        mongodb_uri="",
        mongodb_database="followupfinder_test",
        ai_service_url="http://localhost:8001",
        ai_service_timeout_seconds=10.0,
        jwt_secret="pytest-only-secret-key-do-not-use-in-prod-32chars",
        jwt_algorithm="HS256",
        jwt_expire_minutes=60,
        cors_origins=["http://localhost:3000"],
        frontend_url="http://localhost:3000",
        allow_public_signup=False,
        google_client_id="demo-google-client-id",
        google_client_secret="demo-google-client-secret",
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
    monkeypatch.setattr("app.services.auth_service.get_settings", lambda: oauth_settings)
    monkeypatch.setattr("app.api.users.get_settings", lambda: oauth_settings)

    providers = client.get("/api/auth/providers")
    assert providers.status_code == 200
    assert providers.json() == {"google_enabled": True, "public_signup_enabled": False}

    # Public signup disabled returns 403
    blocked = client.post(
        "/api/auth/register",
        json={"name": "Blocked", "email": "blocked@example.com", "password": "StrongPass123!"},
    )
    assert blocked.status_code == 403

    # Step 1: Google login redirects to accounts.google.com with signed state
    login_redir = client.get("/api/auth/google/login", follow_redirects=False)
    assert login_redir.status_code == 302
    location = login_redir.headers["location"]
    assert "accounts.google.com/o/oauth2/v2/auth" in location
    assert "demo-google-client-id" in location

    # Extract state param from redirect URL
    from urllib.parse import parse_qs, urlparse

    state = parse_qs(urlparse(location).query)["state"][0]

    # Step 2: Callback exchanges code and issues FollowUpFinder JWT in URL fragment
    async def _fake_fetch_userinfo(self, code: str):
        assert code == "auth-code-123"
        return {
            "sub": "google-sub-999",
            "email": "googleuser@example.com",
            "email_verified": True,
            "name": "Google User",
        }

    monkeypatch.setattr(AuthService, "fetch_google_userinfo", _fake_fetch_userinfo)

    cb = client.get(
        f"/api/auth/google/callback?code=auth-code-123&state={state}",
        follow_redirects=False,
    )
    assert cb.status_code == 302
    redirect_target = cb.headers["location"]
    assert redirect_target.startswith("http://localhost:3000/#oauth_token=")
    jwt_token = redirect_target.split("#oauth_token=", 1)[1]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {jwt_token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "googleuser@example.com"
    assert me.json()["auth_provider"] == "google"

    # Tampered state redirects with oauth_error
    bad_cb = client.get(
        "/api/auth/google/callback?code=auth-code-123&state=tampered",
        follow_redirects=False,
    )
    assert bad_cb.status_code == 302
    assert "#oauth_error=" in bad_cb.headers["location"]

    # Mobile platform state redirects back to followupfinder:// scheme (rejecting unsafe https targets)
    mob_redir = client.get(
        "/api/auth/google/login?platform=mobile&mobile_redirect=followupfinder://auth",
        follow_redirects=False,
    )
    assert mob_redir.status_code == 302
    mob_state = parse_qs(urlparse(mob_redir.headers["location"]).query)["state"][0]
    mob_cb = client.get(
        f"/api/auth/google/callback?code=auth-code-123&state={mob_state}",
        follow_redirects=False,
    )
    assert mob_cb.status_code == 302
    assert mob_cb.headers["location"].startswith("followupfinder://auth#oauth_token=")

    evil_redir = client.get(
        "/api/auth/google/login?platform=mobile&mobile_redirect=https://evil.example/steal",
        follow_redirects=False,
    )
    evil_state = parse_qs(urlparse(evil_redir.headers["location"]).query)["state"][0]
    evil_cb = client.get(
        f"/api/auth/google/callback?code=auth-code-123&state={evil_state}",
        follow_redirects=False,
    )
    assert evil_cb.headers["location"].startswith("followupfinder://auth#oauth_token=")
