"""End-to-end API tests for AI extraction review, follow-ups, dashboard, activities, and search."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from tests.conftest import FakeAIClient, register_and_login


def test_ai_extract_review_and_approve_flow(client: TestClient, fake_ai: FakeAIClient) -> None:
    auth = register_and_login(client)
    headers = auth["headers"]

    # 1. Pre-create Rahul so contact matching can detect him during extraction
    contact_resp = client.post(
        "/api/contacts",
        headers=headers,
        json={"name": "Rahul", "organization": "ABC Technologies"},
    )
    assert contact_resp.status_code == 201
    rahul_id = contact_resp.json()["id"]

    # 2. Extract draft from natural language note (AI service does NOT write to followups)
    note = "Rahul from ABC Technologies gave us a quotation of ₹50,000 for website development. Call him tomorrow."
    extract_resp = client.post(
        "/api/followups/extract",
        headers=headers,
        json={"text": note, "reference_date": "2026-10-03T09:00:00Z"},
    )
    assert extract_resp.status_code == 200, extract_resp.text
    draft_data = extract_resp.json()
    assert draft_data["draft"]["matched_contact"]["id"] == rahul_id
    assert draft_data["draft"]["event"]["amount"] == 50000
    assert draft_data["draft"]["followup"]["status"] == "pending"
    assert draft_data["draft"]["followup"]["scheduled_at"].startswith("2026-10-04T10:00:00")
    log_id = draft_data["extraction_log_id"]

    # Confirm nothing is saved in followups yet before user approval
    assert client.get("/api/followups", headers=headers).json()["total"] == 0

    # 3. User reviews/edits the draft and approves it
    approve_resp = client.post(
        "/api/followups/approve",
        headers=headers,
        json={
            "extraction_log_id": log_id,
            "contact_id": rahul_id,
            "original_text": note,
            "event": {
                "type": "quotation",
                "description": "Corporate website development",
                "amount": 55000,
                "currency": "INR",
                "status": "completed",
            },
            "followup": {
                "required": True,
                "action": "call",
                "scheduled_at": "2026-10-04T10:00:00Z",
                "date_expression": "tomorrow",
                "status": "pending",
            },
        },
    )
    assert approve_resp.status_code == 201, approve_resp.text
    created_followup = approve_resp.json()
    assert created_followup["source"]["created_by"] == "ai"
    assert created_followup["source"]["reviewed_by_user"] is True
    assert created_followup["event"]["amount"] == 55000
    assert created_followup["event"]["status"] == "completed"
    assert created_followup["followup"]["status"] == "pending"

    # 4. Extraction log now stores both ai_output and user-approved final_output
    logs_resp = client.get("/api/followups/extraction-logs", headers=headers)
    assert logs_resp.status_code == 200
    log_entry = logs_resp.json()["items"][0]
    assert log_entry["ai_output"]["event"]["amount"] == 50000
    assert log_entry["final_output"]["event"]["amount"] == 55000
    assert log_entry["model"]["adapter"] == "LoRA Round3"


def test_followup_lifecycle_dashboard_and_search(client: TestClient) -> None:
    auth = register_and_login(client)
    headers = auth["headers"]
    now = datetime.now(timezone.utc)
    yesterday = (now - timedelta(days=1)).isoformat()
    today_later = (now.replace(hour=23, minute=0, second=0, microsecond=0)).isoformat()
    next_week = (now + timedelta(days=7)).isoformat()

    # Create 3 follow-ups (overdue, today, upcoming)
    f1 = client.post(
        "/api/followups",
        headers=headers,
        json={
            "contact": {"name": "Neha Verma", "organization": "XYZ Corp"},
            "event": {"type": "meeting", "description": "Product demo", "amount": 20000, "status": "completed"},
            "followup": {"required": True, "action": "call", "scheduled_at": yesterday},
        },
    )
    assert f1.status_code == 201, f1.text
    f1_id = f1.json()["id"]

    f2 = client.post(
        "/api/followups",
        headers=headers,
        json={
            "contact": {"name": "Amit Patel", "organization": "Acme Co"},
            "event": {"type": "proposal", "description": "Mobile app", "amount": 80000, "status": "planned"},
            "followup": {"required": True, "action": "email", "scheduled_at": today_later},
        },
    )
    assert f2.status_code == 201
    f2_id = f2.json()["id"]

    f3 = client.post(
        "/api/followups",
        headers=headers,
        json={
            "contact_id": f1.json()["contact_id"],
            "event": {"type": "payment", "description": "Advance invoice", "amount": 10000, "status": "pending"},
            "followup": {"required": True, "action": "message", "scheduled_at": next_week},
        },
    )
    assert f3.status_code == 201
    f3_id = f3.json()["id"]

    # Dashboard summary before completing
    summary = client.get("/api/dashboard/summary", headers=headers).json()
    assert summary["total_followups"] == 3
    assert summary["pending_count"] == 3
    assert summary["overdue_count"] == 1
    assert summary["due_today_count"] == 1
    assert summary["total_contacts"] == 2
    assert summary["total_pipeline_amount"] == 110000.0

    # Upcoming buckets
    upcoming = client.get("/api/dashboard/upcoming", headers=headers).json()
    assert len(upcoming["overdue"]) == 1
    assert len(upcoming["today"]) == 1
    assert len(upcoming["upcoming"]) == 1

    # Complete f1 -> event.status stays "completed", followup.status becomes "completed"
    comp = client.patch(f"/api/followups/{f1_id}/complete", headers=headers)
    assert comp.status_code == 200
    assert comp.json()["followup"]["status"] == "completed"
    assert comp.json()["event"]["status"] == "completed"

    # Cancel f3 -> event.status stays "pending", followup.status becomes "cancelled"
    canc = client.patch(f"/api/followups/{f3_id}/cancel", headers=headers)
    assert canc.status_code == 200
    assert canc.json()["followup"]["status"] == "cancelled"
    assert canc.json()["event"]["status"] == "pending"

    # Filter pending with pagination
    pending_list = client.get("/api/followups?status=pending&page=1&limit=10", headers=headers).json()
    assert pending_list["total"] == 1
    assert pending_list["items"][0]["id"] == f2_id

    # Unified search
    search_resp = client.get("/api/search?q=XYZ", headers=headers)
    assert search_resp.status_code == 200
    assert len(search_resp.json()["contacts"]) == 1
    assert len(search_resp.json()["followups"]) == 2

    # Health endpoint
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["database"] == "connected"


def test_popup_review_form_handles_blank_strings_and_edits(
    client: TestClient, fake_ai: FakeAIClient
) -> None:
    auth = register_and_login(client)
    headers = auth["headers"]

    # AI returns partial output (missing contact name & unparseable date expression)
    fake_ai.next_response = {
        "contact": {"name": None, "organization": "Beta Labs"},
        "event": {
            "type": "meeting",
            "description": "architecture review",
            "amount": None,
            "currency": None,
            "status": "completed",
        },
        "followup": {
            "required": True,
            "action": "call",
            "date_expression": "later this month",
        },
    }

    extract_resp = client.post(
        "/api/followups/extract",
        headers=headers,
        json={"text": "Met Beta Labs for architecture review, call later this month."},
    )
    assert extract_resp.status_code == 200
    draft_payload = extract_resp.json()
    assert "contact.name" in draft_payload["draft"]["needs_review_fields"]
    assert "followup.scheduled_at" in draft_payload["draft"]["needs_review_fields"]
    assert draft_payload["draft"]["matched_contact_id"] is None

    # Popup form submits with HTML empty strings ("") for unedited optional fields
    # and naive datetime-local string for scheduled_at
    approve_resp = client.post(
        "/api/followups/approve",
        headers=headers,
        json={
            "extraction_log_id": draft_payload["extraction_log_id"],
            "contact_id": "",
            "contact": {
                "name": "Priya Nair",
                "organization": "Beta Labs",
                "phone": "+919900001111",
                "email": "",
                "notes": "",
            },
            "event": {
                "type": "meeting",
                "description": "Architecture review & proposal",
                "amount": "",
                "currency": "",
                "status": "completed",
            },
            "followup": {
                "required": True,
                "action": "call",
                "scheduled_at": "2026-10-15T14:30",
                "date_expression": "",
                "status": "pending",
            },
            "original_text": draft_payload["input_text"],
        },
    )
    assert approve_resp.status_code == 201, approve_resp.text
    saved = approve_resp.json()
    assert saved["contact"]["name"] == "Priya Nair"
    assert saved["contact"]["email"] is None
    assert saved["event"]["amount"] is None
    assert saved["followup"]["scheduled_at"].startswith("2026-10-15T14:30:00")

    # Submitting with followup.required = False normalizes status to not_required even if action/status left in form
    no_followup = client.post(
        "/api/followups",
        headers=headers,
        json={
            "contact_id": saved["contact_id"],
            "event": {"type": "payment", "description": "Final payment received", "status": "completed"},
            "followup": {"required": False, "action": "call", "status": "pending"},
        },
    )
    assert no_followup.status_code == 201, no_followup.text
    assert no_followup.json()["followup"]["status"] == "not_required"
    assert no_followup.json()["followup"]["action"] is None
