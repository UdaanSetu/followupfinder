"""Notification preferences and test result schemas."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import NormalizedEmail, empty_str_to_none

_NTFY_TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]{4,64}$")


class NotificationSettingsSchema(BaseModel):
    ntfy_enabled: bool = False
    ntfy_topic: str | None = Field(default=None, max_length=64)
    email_enabled: bool = False
    email_address: NormalizedEmail | None = None
    browser_enabled: bool = False
    remind_before_minutes: int = Field(default=15, ge=0, le=1440)
    smtp_configured: bool = False

    @field_validator("ntfy_topic", "email_address", mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        return empty_str_to_none(value)

    @field_validator("ntfy_topic")
    @classmethod
    def _validate_topic(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not _NTFY_TOPIC_RE.match(cleaned):
            raise ValueError(
                "ntfy_topic must be 4-64 characters using letters, numbers, '-' or '_'."
            )
        return cleaned


class NotificationSettingsUpdate(BaseModel):
    ntfy_enabled: bool = False
    ntfy_topic: str | None = Field(default=None, max_length=64)
    email_enabled: bool = False
    email_address: NormalizedEmail | None = None
    browser_enabled: bool = False
    remind_before_minutes: int = Field(default=15, ge=0, le=1440)

    @field_validator("ntfy_topic", "email_address", mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        return empty_str_to_none(value)

    @field_validator("ntfy_topic")
    @classmethod
    def _validate_topic(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not _NTFY_TOPIC_RE.match(cleaned):
            raise ValueError(
                "ntfy_topic must be 4-64 characters using letters, numbers, '-' or '_'."
            )
        return cleaned


class NotificationTestResponse(BaseModel):
    sent_channels: list[str]
    errors: dict[str, str]


class ReminderDispatchSummary(BaseModel):
    checked: int
    sent: int
    errors: int
