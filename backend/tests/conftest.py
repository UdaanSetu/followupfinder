"""Pytest configuration and shared fixtures for FollowUpFinder Backend tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ["JWT_SECRET"] = "pytest-only-secret-key-do-not-use-in-prod-32chars"
os.environ["MONGODB_DATABASE"] = "followupfinder_test"
os.environ["ALLOW_PUBLIC_SIGNUP"] = "true"

from app.api.deps import get_ai_client  # noqa: E402
from app.core import database as db_core  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import get_database  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.in_memory_db import InMemoryAsyncDatabase  # noqa: E402

get_settings.cache_clear()


class FakeAIClient:
    """Deterministic fake AI client simulating POST /extract."""

    def __init__(self) -> None:
        self.next_response: dict[str, Any] = {
            "contact": {"name": "Rahul", "organization": "ABC Technologies"},
            "event": {
                "type": "quotation",
                "description": "website development",
                "amount": 50000,
                "currency": "INR",
                "status": "completed",
            },
            "followup": {
                "required": True,
                "action": "call",
                "date_expression": "tomorrow",
            },
        }

    async def health(self) -> dict[str, Any]:
        return {"status": "ok", "model_loaded": True, "device": "cpu"}

    async def extract(self, text: str) -> dict[str, Any]:
        return self.next_response


@pytest.fixture()
def fake_db() -> InMemoryAsyncDatabase:
    return InMemoryAsyncDatabase()


@pytest.fixture()
def fake_ai() -> FakeAIClient:
    return FakeAIClient()


@pytest.fixture()
def client(
    fake_db: InMemoryAsyncDatabase,
    fake_ai: FakeAIClient,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    async def _noop_connect(_settings=None):
        return fake_db

    async def _noop_close():
        return None

    async def _noop_ping():
        return True

    monkeypatch.setattr(db_core.mongo_manager, "connect", _noop_connect)
    monkeypatch.setattr(db_core.mongo_manager, "close", _noop_close)
    monkeypatch.setattr(db_core.mongo_manager, "ping", _noop_ping)

    app = create_app()
    app.dependency_overrides[get_database] = lambda: fake_db
    app.dependency_overrides[get_ai_client] = lambda: fake_ai

    with TestClient(app) as test_client:
        yield test_client


def register_and_login(
    client: TestClient,
    name: str = "Anand Kumar",
    email: str = "anand@example.com",
    password: str = "StrongPass123!",
) -> dict[str, Any]:
    reg = client.post(
        "/api/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert reg.status_code == 201, reg.text
    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login.status_code == 200, login.text
    data = login.json()
    return {
        "user": data["user"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }
