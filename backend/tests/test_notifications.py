"""Unit and API tests for automatic mobile (ntfy) and email follow-up reminders."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_action_token
from app.repositories.activity_repository import ActivityRepository
from app.repositories.contact_repository import ContactRepository
from app.repositories.followup_repository import FollowUpRepository
from app.repositories.user_repository import UserRepository
from app.services.notification_service import NotificationService
from tests.conftest import register_and_login
from tests.in_memory_db import InMemoryAsyncDatabase


def test_notification_settings_and_test_push(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    auth = register_and_login(client)
    headers = auth["headers"]

    # Default settings suggest a random ntfy topic
    initial = client.get("/api/notifications/settings", headers=headers)
    assert initial.status_code == 200
    assert initial.json()["ntfy_enabled"] is False
    assert initial.json()["ntfy_topic"].startswith("followupfinder-")

    # Enable ntfy mobile push
    updated = client.put(
        "/api/notifications/settings",
        headers=headers,
        json={
            "ntfy_enabled": True,
            "ntfy_topic": "followupfinder-test-1234",
            "email_enabled": False,
            "browser_enabled": True,
            "remind_before_minutes": 30,
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["ntfy_enabled"] is True
    assert updated.json()["ntfy_topic"] == "followupfinder-test-1234"
    assert updated.json()["remind_before_minutes"] == 30

    # Mock ntfy HTTP call for test notification
    sent_messages: list[tuple[str, str, str]] = []

    async def _fake_send_ntfy(
        self,
        topic: str,
        title: str,
        message: str,
        priority: str = "high",
        actions_header: str | None = None,
    ):
        sent_messages.append((topic, title, message))

    monkeypatch.setattr(NotificationService, "send_ntfy", _fake_send_ntfy)

    test_resp = client.post("/api/notifications/test", headers=headers)
    assert test_resp.status_code == 200
    assert test_resp.json()["sent_channels"] == ["ntfy"]
    assert test_resp.json()["errors"] == {}
    assert len(sent_messages) == 1
    assert sent_messages[0][0] == "followupfinder-test-1234"


@pytest.mark.anyio
async def test_due_reminder_scheduler_deduplicates_and_resets_on_reschedule(
    client: TestClient,
    fake_db: InMemoryAsyncDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    auth = register_and_login(client)
    headers = auth["headers"]

    client.put(
        "/api/notifications/settings",
        headers=headers,
        json={
            "ntfy_enabled": True,
            "ntfy_topic": "followupfinder-due-topic",
            "remind_before_minutes": 15,
        },
    )

    due_soon = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    created = client.post(
        "/api/followups",
        headers=headers,
        json={
            "contact": {"name": "Rahul Sharma", "organization": "ABC Tech", "phone": "+919876543210"},
            "event": {"type": "quotation", "description": "Website", "amount": 50000, "status": "completed"},
            "followup": {"required": True, "action": "call", "scheduled_at": due_soon},
        },
    )
    assert created.status_code == 201
    fid = created.json()["id"]

    sent_messages: list[tuple[str, str, str]] = []

    async def _fake_send_ntfy(
        self,
        topic: str,
        title: str,
        message: str,
        priority: str = "high",
        actions_header: str | None = None,
    ):
        sent_messages.append((topic, title, message))

    monkeypatch.setattr(NotificationService, "send_ntfy", _fake_send_ntfy)

    service = NotificationService(
        user_repo=UserRepository(fake_db),
        followup_repo=FollowUpRepository(fake_db),
        contact_repo=ContactRepository(fake_db),
    )

    # First run dispatches reminder
    first = await service.process_due_reminders()
    assert first == {"checked": 1, "sent": 1, "errors": 0}
    assert len(sent_messages) == 1
    assert "Rahul Sharma" in sent_messages[0][1]

    # Second run does NOT send duplicate
    second = await service.process_due_reminders()
    assert second == {"checked": 0, "sent": 0, "errors": 0}
    assert len(sent_messages) == 1

    # Rescheduling follow-up resets reminder_sent_at so new time notifies again
    new_due = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    upd = client.put(
        f"/api/followups/{fid}",
        headers=headers,
        json={"followup": {"required": True, "action": "call", "scheduled_at": new_due}},
    )
    assert upd.status_code == 200

    third = await service.process_due_reminders()
    assert third == {"checked": 1, "sent": 1, "errors": 0}
    assert len(sent_messages) == 2


def test_notification_ack_actions_snooze_and_complete(client: TestClient) -> None:
    auth = register_and_login(client)
    headers = auth["headers"]
    user_id = auth["user"]["id"]

    due_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    created = client.post(
        "/api/followups",
        headers=headers,
        json={
            "contact": {"name": "Neha Verma", "organization": "XYZ Corp"},
            "event": {"type": "meeting", "description": "Demo call", "status": "completed"},
            "followup": {"required": True, "action": "call", "scheduled_at": due_at},
        },
    )
    assert created.status_code == 201
    fid = created.json()["id"]

    # Snooze 1 hour via signed notification action token
    snooze_token = create_action_token(user_id, fid, "snooze_1h")
    snooze_resp = client.post(f"/api/notifications/action?token={snooze_token}")
    assert snooze_resp.status_code == 200, snooze_resp.text
    assert snooze_resp.json()["followup_status"] == "pending"

    # Complete via signed notification action token
    complete_token = create_action_token(user_id, fid, "complete")
    html_page = client.get(f"/api/notifications/action?token={complete_token}")
    assert html_page.status_code == 200
    assert "FollowUpFinder Reminder" in html_page.text

    comp_resp = client.post(f"/api/notifications/action?token={complete_token}")
    assert comp_resp.status_code == 200
    assert comp_resp.json()["followup_status"] == "completed"

    # Verify follow-up updated in DB and activity logged
    fetched = client.get(f"/api/followups/{fid}", headers=headers)
    assert fetched.json()["followup"]["status"] == "completed"
    acts = client.get(f"/api/activities?followup_id={fid}", headers=headers).json()["items"]
    assert any(a["type"] == "followup_completed" for a in acts)

    # Tampered token rejected
    assert client.post("/api/notifications/action?token=invalid.jwt.token").status_code == 401
