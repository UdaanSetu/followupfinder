"""Automatic free notification dispatchers (ntfy mobile push & SMTP email), interactive ack actions, and reminder scheduler."""

from __future__ import annotations

import asyncio
import logging
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any
from urllib.parse import quote

import httpx
from bson import ObjectId

from app.core.config import Settings, get_settings
from app.core.logging_config import get_correlation_id
from app.core.security import (
    AuthenticationError,
    create_action_token,
    decode_action_token,
)
from app.core.tracing import trace_dependency
from app.models.common import InvalidObjectIdError, parse_object_id, utc_now
from app.repositories.activity_repository import ActivityRepository
from app.repositories.contact_repository import ContactRepository
from app.repositories.followup_repository import FollowUpRepository
from app.repositories.user_repository import UserRepository
from app.schemas.notification import NotificationSettingsUpdate
from app.services.exceptions import BadRequestError, NotFoundError, UnauthorizedError

logger = logging.getLogger(__name__)


class NotificationService:
    def __init__(
        self,
        user_repo: UserRepository,
        followup_repo: FollowUpRepository,
        contact_repo: ContactRepository,
        activity_repo: ActivityRepository | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.user_repo = user_repo
        self.followup_repo = followup_repo
        self.contact_repo = contact_repo
        self.activity_repo = activity_repo
        self.settings = settings or get_settings()

    def is_smtp_configured(self) -> bool:
        return bool(
            self.settings.smtp_host
            and self.settings.smtp_user
            and self.settings.smtp_password
        )

    def get_user_settings(self, user_doc: dict[str, Any]) -> dict[str, Any]:
        raw = user_doc.get("notification_settings") or {}
        suggested_topic = raw.get("ntfy_topic") or f"followupfinder-{secrets.token_hex(5)}"
        return {
            "ntfy_enabled": bool(raw.get("ntfy_enabled", False)),
            "ntfy_topic": suggested_topic,
            "email_enabled": bool(raw.get("email_enabled", False)),
            "email_address": raw.get("email_address") or user_doc.get("email"),
            "browser_enabled": bool(raw.get("browser_enabled", False)),
            "remind_before_minutes": int(raw.get("remind_before_minutes", 15)),
            "smtp_configured": self.is_smtp_configured(),
        }

    async def update_user_settings(
        self, user_id: ObjectId, payload: NotificationSettingsUpdate
    ) -> dict[str, Any]:
        topic = payload.ntfy_topic or f"followupfinder-{secrets.token_hex(5)}"
        stored = {
            "ntfy_enabled": payload.ntfy_enabled,
            "ntfy_topic": topic,
            "email_enabled": payload.email_enabled,
            "email_address": payload.email_address,
            "browser_enabled": payload.browser_enabled,
            "remind_before_minutes": payload.remind_before_minutes,
        }
        updated_user = await self.user_repo.update_notification_settings(user_id, stored)
        return self.get_user_settings(updated_user or {"notification_settings": stored})

    def build_action_urls(self, user_id: str, followup_id: str) -> dict[str, str]:
        """Build signed 1-tap action URLs when PUBLIC_BACKEND_URL is configured."""
        base = self.settings.public_backend_url
        if not base:
            return {}
        actions = {}
        for act in ("complete", "snooze_1h", "cancel"):
            tok = create_action_token(user_id, followup_id, act, settings=self.settings)
            actions[act] = f"{base}/api/notifications/action?token={quote(tok, safe='')}"
        return actions

    async def send_ntfy(
        self,
        topic: str,
        title: str,
        message: str,
        priority: str = "high",
        actions_header: str | None = None,
    ) -> None:
        url = f"{self.settings.ntfy_base_url}/{topic}"
        headers: dict[str, str] = {
            "Title": title,
            "Priority": priority,
            "Tags": "bell,alarm_clock",
        }
        if actions_header:
            headers["Actions"] = actions_header
        with trace_dependency(
            f"HTTP POST {url}",
            correlation_id=get_correlation_id(),
            attributes={
                "http.method": "POST",
                "http.url": url,
                "notification.channel": "ntfy",
                "notification.title": title,
            },
        ) as span:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(url, content=message.encode("utf-8"), headers=headers)
                span.set_attribute("http.status_code", response.status_code)
                response.raise_for_status()

    def _send_email_sync(self, to_email: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.settings.smtp_from_email or self.settings.smtp_user
        msg["To"] = to_email
        msg.set_content(body)

        with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port, timeout=15) as smtp:
            if self.settings.smtp_use_tls:
                smtp.starttls()
            smtp.login(self.settings.smtp_user, self.settings.smtp_password)
            smtp.send_message(msg)

    async def send_email(self, to_email: str, subject: str, body: str) -> None:
        if not self.is_smtp_configured():
            raise RuntimeError("SMTP is not configured on backend (.env).")
        await asyncio.to_thread(self._send_email_sync, to_email, subject, body)

    async def send_test_notification(self, user_doc: dict[str, Any]) -> dict[str, Any]:
        prefs = self.get_user_settings(user_doc)
        sent_channels: list[str] = []
        errors: dict[str, str] = {}

        title = "FollowUpFinder Test Alert"
        message = (
            f"Hi {user_doc.get('name', 'there')}, automatic follow-up notifications from your "
            "laptop backend are connected!"
        )

        if prefs["ntfy_enabled"] and prefs["ntfy_topic"]:
            try:
                await self.send_ntfy(prefs["ntfy_topic"], title=title, message=message)
                sent_channels.append("ntfy")
            except Exception as exc:
                errors["ntfy"] = str(exc)

        if prefs["email_enabled"] and prefs["email_address"]:
            try:
                await self.send_email(prefs["email_address"], subject=title, body=message)
                sent_channels.append("email")
            except Exception as exc:
                errors["email"] = str(exc)

        if not prefs["ntfy_enabled"] and not prefs["email_enabled"]:
            errors["general"] = "Enable Mobile Push (ntfy) or Email Reminders first and save settings."

        return {"sent_channels": sent_channels, "errors": errors}

    async def execute_action_token(self, token: str) -> dict[str, Any]:
        """Execute a signed 1-tap reminder acknowledgment (complete, snooze_1h, keep_pending, cancel)."""
        try:
            payload = decode_action_token(token, settings=self.settings)
            user_id = parse_object_id(payload["sub"], "user_id")
            followup_id = parse_object_id(payload["fid"], "followup_id")
        except (AuthenticationError, InvalidObjectIdError) as exc:
            raise UnauthorizedError(str(exc)) from exc

        action = str(payload.get("act") or "").strip().lower()
        existing = await self.followup_repo.get_by_id(user_id, followup_id)
        if not existing:
            raise NotFoundError("Follow-up not found.")

        now = utc_now()
        if action == "complete":
            updated = await self.followup_repo.update_status(user_id, followup_id, "completed")
            act_type = "followup_completed"
            summary = "Marked follow-up as completed from mobile/email reminder"
        elif action == "cancel":
            updated = await self.followup_repo.update_status(user_id, followup_id, "cancelled")
            act_type = "followup_cancelled"
            summary = "Cancelled follow-up from mobile/email reminder"
        elif action == "snooze_1h":
            base_dt = existing.get("followup", {}).get("scheduled_at") or now
            if base_dt.tzinfo is None:
                base_dt = base_dt.replace(tzinfo=timezone.utc)
            new_dt = max(now, base_dt) + timedelta(hours=1)
            updated = await self.followup_repo.update(
                user_id,
                followup_id,
                {
                    "followup.status": "pending",
                    "followup.scheduled_at": new_dt,
                    "followup.reminder_sent_at": None,
                },
            )
            act_type = "followup_updated"
            summary = "Snoozed follow-up by 1 hour from reminder"
        elif action == "keep_pending":
            updated = await self.followup_repo.update(
                user_id,
                followup_id,
                {"followup.status": "pending"},
            )
            act_type = "followup_updated"
            summary = "Acknowledged reminder and kept follow-up pending"
        else:
            raise BadRequestError(f"Unsupported reminder action: '{action}'")

        if self.activity_repo is not None:
            await self.activity_repo.create(
                user_id=user_id,
                activity_type=act_type,
                description=summary,
                followup_id=followup_id,
                contact_id=existing.get("contact_id"),
            )

        return {
            "followup_id": str(followup_id),
            "action": action,
            "followup_status": (updated or existing).get("followup", {}).get("status"),
            "message": summary,
        }

    async def process_due_reminders(self, now: datetime | None = None) -> dict[str, int]:
        current = now or utc_now()
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)

        max_window = current + timedelta(hours=24)
        candidates = await self.followup_repo.find_pending_unsent_reminders(max_window, limit=200)
        if not candidates:
            return {"checked": 0, "sent": 0, "errors": 0}

        user_ids = list({doc["user_id"] for doc in candidates})
        users_by_id = await self.user_repo.get_many_by_ids(user_ids)

        sent_count = 0
        error_count = 0

        for doc in candidates:
            user_doc = users_by_id.get(doc["user_id"])
            if not user_doc:
                continue
            prefs = self.get_user_settings(user_doc)
            if not prefs["ntfy_enabled"] and not prefs["email_enabled"]:
                continue

            scheduled_at = doc.get("followup", {}).get("scheduled_at")
            if scheduled_at is None:
                continue
            if scheduled_at.tzinfo is None:
                scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)

            lead = timedelta(minutes=prefs["remind_before_minutes"])
            if scheduled_at > current + lead:
                continue

            claimed = await self.followup_repo.mark_reminder_sent(doc["_id"], current)
            if not claimed:
                continue

            contact_doc = None
            if doc.get("contact_id"):
                contact_doc = await self.contact_repo.get_by_id(doc["user_id"], doc["contact_id"])
            contact_name = contact_doc["name"] if contact_doc else "Contact"
            org = (
                f" ({contact_doc['organization']})"
                if contact_doc and contact_doc.get("organization")
                else ""
            )
            phone = (
                f" | Phone: {contact_doc['phone']}"
                if contact_doc and contact_doc.get("phone")
                else ""
            )

            action = doc.get("followup", {}).get("action") or "follow up"
            event = doc.get("event", {})
            desc = event.get("description") or event.get("type") or "business follow-up"
            amount_str = (
                f" | {event.get('currency') or 'INR'} {event['amount']}"
                if event.get("amount") is not None
                else ""
            )

            title = f"Follow-up due: {contact_name}"
            body = (
                f"Action: {action.upper()} {contact_name}{org}\n"
                f"Details: {desc}{amount_str}{phone}\n"
                f"Scheduled: {scheduled_at.strftime('%Y-%m-%d %H:%M UTC')}"
            )

            action_urls = self.build_action_urls(str(doc["user_id"]), str(doc["_id"]))
            actions_header = None
            if action_urls:
                actions_header = (
                    f"http, Mark Complete, {action_urls['complete']}, method=POST, clear=true; "
                    f"http, Snooze 1h, {action_urls['snooze_1h']}, method=POST, clear=true; "
                    f"http, Cancel, {action_urls['cancel']}, method=POST, clear=true"
                )
                body += (
                    f"\n\nQuick actions:\n"
                    f"- Mark Complete: {action_urls['complete']}\n"
                    f"- Snooze 1h: {action_urls['snooze_1h']}"
                )

            dispatched_any = False
            if prefs["ntfy_enabled"] and prefs["ntfy_topic"]:
                try:
                    await self.send_ntfy(
                        prefs["ntfy_topic"],
                        title=title,
                        message=body,
                        actions_header=actions_header,
                    )
                    dispatched_any = True
                except Exception as exc:
                    error_count += 1
                    logger.warning("Failed ntfy reminder for %s: %s", doc["_id"], exc)

            if prefs["email_enabled"] and prefs["email_address"] and self.is_smtp_configured():
                try:
                    await self.send_email(prefs["email_address"], subject=title, body=body)
                    dispatched_any = True
                except Exception as exc:
                    error_count += 1
                    logger.warning("Failed email reminder for %s: %s", doc["_id"], exc)

            if dispatched_any:
                sent_count += 1

        return {"checked": len(candidates), "sent": sent_count, "errors": error_count}
