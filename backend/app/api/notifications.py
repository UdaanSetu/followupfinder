"""Notification settings, test push, interactive ack actions, and reminder check API routes."""

from __future__ import annotations

import html
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse

from app.api.deps import get_current_user, get_notification_service
from app.schemas.notification import (
    NotificationSettingsSchema,
    NotificationSettingsUpdate,
    NotificationTestResponse,
    ReminderDispatchSummary,
)
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("/settings", response_model=NotificationSettingsSchema)
async def get_notification_settings(
    current_user: dict[str, Any] = Depends(get_current_user),
    notification_service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    return notification_service.get_user_settings(current_user)


@router.put("/settings", response_model=NotificationSettingsSchema)
async def update_notification_settings(
    payload: NotificationSettingsUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
    notification_service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    return await notification_service.update_user_settings(current_user["_id"], payload)


@router.post("/test", response_model=NotificationTestResponse)
async def send_test_notification(
    current_user: dict[str, Any] = Depends(get_current_user),
    notification_service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    return await notification_service.send_test_notification(current_user)


@router.post("/check-now", response_model=ReminderDispatchSummary)
async def check_due_reminders_now(
    _current_user: dict[str, Any] = Depends(get_current_user),
    notification_service: NotificationService = Depends(get_notification_service),
) -> dict[str, int]:
    return await notification_service.process_due_reminders()


@router.post("/action")
async def apply_reminder_action(
    token: str = Query(min_length=10),
    notification_service: NotificationService = Depends(get_notification_service),
) -> dict[str, Any]:
    """Signed 1-tap notification acknowledgment endpoint used by ntfy action buttons."""
    return await notification_service.execute_action_token(token)


@router.get("/action", response_class=HTMLResponse)
async def render_reminder_action_page(
    token: str = Query(min_length=10),
) -> HTMLResponse:
    """Render a lightweight mobile confirmation page for email / browser reminder links."""
    safe_token = html.escape(token, quote=True)
    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>FollowUpFinder — Confirm Action</title>
  <style>
    body {{ font-family: system-ui, sans-serif; background: #f8fafc; display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; padding: 16px; }}
    .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 16px; padding: 24px; max-width: 380px; width: 100%; box-shadow: 0 8px 24px rgba(15,23,42,.06); text-align: center; }}
    h1 {{ font-size: 18px; color: #0f172a; margin: 0 0 8px; }}
    p {{ font-size: 14px; color: #475569; margin: 0 0 18px; }}
    button {{ width: 100%; background: #4f46e5; color: #fff; border: 0; border-radius: 10px; padding: 12px; font-size: 15px; font-weight: 600; cursor: pointer; }}
    .msg {{ margin-top: 14px; font-size: 14px; font-weight: 600; color: #059669; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>FollowUpFinder Reminder</h1>
    <p>Tap below to update your follow-up status in MongoDB.</p>
    <button id="btn" onclick="run()">Confirm Status Update</button>
    <div id="out" class="msg"></div>
  </div>
  <script>
    async function run() {{
      const btn = document.getElementById('btn');
      const out = document.getElementById('out');
      btn.disabled = true;
      try {{
        const r = await fetch('/api/notifications/action?token=' + encodeURIComponent('{safe_token}'), {{ method: 'POST' }});
        const data = await r.json();
        if (!r.ok) throw new Error(data.detail || 'Action failed');
        out.textContent = 'Done! Status is now: ' + data.followup_status;
      }} catch (e) {{
        out.style.color = '#dc2626';
        out.textContent = e.message;
        btn.disabled = false;
      }}
    }}
  </script>
</body>
</html>"""
    return HTMLResponse(content=page)
