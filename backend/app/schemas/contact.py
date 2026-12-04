"""Contact request and response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import NormalizedEmail, empty_str_to_none


class ContactCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    organization: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    email: NormalizedEmail | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("organization", "phone", "email", "notes", mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        return empty_str_to_none(value)


class ContactUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    organization: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    email: NormalizedEmail | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("organization", "phone", "email", "notes", mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        return empty_str_to_none(value)


class ContactSummary(BaseModel):
    id: str
    name: str | None = None
    organization: str | None = None
    phone: str | None = None
    email: str | None = None


class ContactResponse(BaseModel):
    id: str
    user_id: str
    name: str
    organization: str | None = None
    phone: str | None = None
    email: str | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime
