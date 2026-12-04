"""Dashboard summary, upcoming items, and unified search schemas."""

from __future__ import annotations

from pydantic import BaseModel

from app.schemas.contact import ContactResponse
from app.schemas.followup import FollowUpResponse


class DashboardSummaryResponse(BaseModel):
    total_followups: int
    pending_count: int
    completed_count: int
    cancelled_count: int
    overdue_count: int
    due_today_count: int
    total_contacts: int
    total_pipeline_amount: float
    pending_amount: float


class UpcomingFollowUpsResponse(BaseModel):
    overdue: list[FollowUpResponse]
    today: list[FollowUpResponse]
    upcoming: list[FollowUpResponse]


class SearchResponse(BaseModel):
    query: str
    contacts: list[ContactResponse]
    followups: list[FollowUpResponse]
