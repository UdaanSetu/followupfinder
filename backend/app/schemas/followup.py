"""Follow-up, AI extraction draft, and user-review schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.followup import (
    CREATED_BY_SOURCES,
    EVENT_STATUSES,
    EVENT_TYPES,
    FOLLOWUP_ACTIONS,
    FOLLOWUP_STATUSES,
)
from app.schemas.common import empty_str_to_none
from app.schemas.contact import ContactCreate, ContactSummary

EventType = Literal[EVENT_TYPES]
EventStatus = Literal[EVENT_STATUSES]
FollowUpStatus = Literal[FOLLOWUP_STATUSES]
FollowUpAction = Literal[FOLLOWUP_ACTIONS]
CreatedBySource = Literal[CREATED_BY_SOURCES]


class EventSchema(BaseModel):
    type: EventType | None = None
    description: str | None = Field(default=None, max_length=1000)
    amount: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=16)
    status: EventStatus | None = None

    @field_validator("type", "description", "amount", "currency", "status", mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        return empty_str_to_none(value)


class FollowUpActionInput(BaseModel):
    required: bool = True
    action: FollowUpAction | None = None
    scheduled_at: datetime | None = None
    date_expression: str | None = Field(default=None, max_length=120)
    status: FollowUpStatus | None = None

    @field_validator("action", "scheduled_at", "date_expression", "status", mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        return empty_str_to_none(value)

    @model_validator(mode="after")
    def _normalize_followup_fields(self) -> "FollowUpActionInput":
        if not self.required:
            self.action = None
            self.scheduled_at = None
            self.date_expression = None
            self.status = "not_required"
            return self

        if self.scheduled_at is not None and self.scheduled_at.tzinfo is None:
            self.scheduled_at = self.scheduled_at.replace(tzinfo=timezone.utc)

        if self.status is None or self.status == "not_required":
            self.status = "pending"
        return self


class FollowUpActionOutput(BaseModel):
    required: bool
    action: str | None = None
    scheduled_at: datetime | None = None
    date_expression: str | None = None
    status: FollowUpStatus


class SourceSchema(BaseModel):
    original_text: str | None = Field(default=None, max_length=4000)
    created_by: CreatedBySource = "manual"
    reviewed_by_user: bool = True

    @field_validator("original_text", mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        return empty_str_to_none(value)


class FollowUpCreate(BaseModel):
    contact_id: str | None = None
    contact: ContactCreate | None = None
    event: EventSchema
    followup: FollowUpActionInput
    source: SourceSchema | None = None

    @field_validator("contact_id", mode="before")
    @classmethod
    def _blank_contact_id_to_none(cls, value: Any) -> Any:
        return empty_str_to_none(value)

    @model_validator(mode="after")
    def _ensure_contact_or_none(self) -> "FollowUpCreate":
        if self.contact_id is None and self.contact is None:
            raise ValueError("Either contact_id or contact details must be provided.")
        return self


class FollowUpUpdate(BaseModel):
    contact_id: str | None = None
    event: EventSchema | None = None
    followup: FollowUpActionInput | None = None
    source: SourceSchema | None = None

    @field_validator("contact_id", mode="before")
    @classmethod
    def _blank_contact_id_to_none(cls, value: Any) -> Any:
        return empty_str_to_none(value)


class FollowUpResponse(BaseModel):
    id: str
    user_id: str
    contact_id: str | None = None
    contact: ContactSummary | None = None
    event: EventSchema
    followup: FollowUpActionOutput
    source: SourceSchema
    created_at: datetime
    updated_at: datetime


class AIExtractRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    reference_date: datetime | None = None


class DraftContactPayload(BaseModel):
    name: str | None = None
    organization: str | None = None


class FollowUpDraftPayload(BaseModel):
    contact: DraftContactPayload
    matched_contact_id: str | None = None
    matched_contact: ContactSummary | None = None
    event: EventSchema
    followup: FollowUpActionOutput
    needs_review_fields: list[str] = Field(default_factory=list)


class ModelInfoSchema(BaseModel):
    name: str
    adapter: str


class AIExtractDraftResponse(BaseModel):
    extraction_log_id: str
    input_text: str
    ai_output: dict[str, Any]
    draft: FollowUpDraftPayload
    model: ModelInfoSchema


class FollowUpApproveRequest(BaseModel):
    extraction_log_id: str | None = None
    contact_id: str | None = None
    contact: ContactCreate | None = None
    event: EventSchema
    followup: FollowUpActionInput
    original_text: str | None = Field(default=None, max_length=4000)

    @field_validator("extraction_log_id", "contact_id", "original_text", mode="before")
    @classmethod
    def _blank_to_none(cls, value: Any) -> Any:
        return empty_str_to_none(value)

    @model_validator(mode="after")
    def _require_contact_target(self) -> "FollowUpApproveRequest":
        if self.contact_id is None and self.contact is None:
            raise ValueError("Provide either contact_id or contact details when approving a follow-up.")
        return self


class ExtractionLogResponse(BaseModel):
    id: str
    user_id: str
    input_text: str
    ai_output: dict[str, Any]
    final_output: dict[str, Any] | None = None
    model: ModelInfoSchema
    correlation_id: str | None = None
    created_at: datetime
    updated_at: datetime | None = None
