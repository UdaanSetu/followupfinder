"""Dashboard aggregations, upcoming buckets, and unified search service."""

from __future__ import annotations

from datetime import datetime, time, timezone
from typing import Any

from bson import ObjectId

from app.models.contact import serialize_contact
from app.models.followup import serialize_followup
from app.repositories.contact_repository import ContactRepository
from app.repositories.followup_repository import FollowUpRepository


def _day_bounds_utc(now: datetime | None = None) -> tuple[datetime, datetime]:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    day = current.astimezone(timezone.utc).date()
    start = datetime.combine(day, time.min, tzinfo=timezone.utc)
    end = datetime.combine(day, time.max, tzinfo=timezone.utc)
    return start, end


class DashboardService:
    def __init__(self, followup_repo: FollowUpRepository, contact_repo: ContactRepository) -> None:
        self.followup_repo = followup_repo
        self.contact_repo = contact_repo

    async def get_summary(self, user_id: ObjectId, now: datetime | None = None) -> dict[str, Any]:
        start_of_today, end_of_today = _day_bounds_utc(now)
        summary = await self.followup_repo.get_dashboard_summary(user_id, start_of_today, end_of_today)
        summary["total_contacts"] = await self.contact_repo.count_by_user(user_id)
        return summary

    async def get_upcoming(self, user_id: ObjectId, now: datetime | None = None) -> dict[str, list[dict[str, Any]]]:
        start_of_today, end_of_today = _day_bounds_utc(now)
        pending_docs = await self.followup_repo.get_pending_for_upcoming(user_id)

        contact_ids = [d["contact_id"] for d in pending_docs if d.get("contact_id") is not None]
        contacts_by_id = await self.contact_repo.get_many_by_ids(user_id, contact_ids)

        overdue: list[dict[str, Any]] = []
        today: list[dict[str, Any]] = []
        upcoming: list[dict[str, Any]] = []

        for doc in pending_docs:
            item = serialize_followup(doc, contact_doc=contacts_by_id.get(doc.get("contact_id")))
            scheduled_at = doc.get("followup", {}).get("scheduled_at")
            if scheduled_at is None:
                upcoming.append(item)
                continue
            if scheduled_at.tzinfo is None:
                scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)
            if scheduled_at < start_of_today:
                overdue.append(item)
            elif scheduled_at <= end_of_today:
                today.append(item)
            else:
                upcoming.append(item)

        return {"overdue": overdue, "today": today, "upcoming": upcoming}

    async def search(self, user_id: ObjectId, query: str, limit: int = 20) -> dict[str, Any]:
        cleaned = query.strip()
        contact_docs, _ = await self.contact_repo.list_by_user(
            user_id=user_id,
            query=cleaned,
            page=1,
            limit=limit,
        )
        matching_contact_ids = [c["_id"] for c in contact_docs]
        followup_docs, _ = await self.followup_repo.list_by_user(
            user_id=user_id,
            query=cleaned,
            matching_contact_ids=matching_contact_ids,
            page=1,
            limit=limit,
        )
        followup_contact_ids = [f["contact_id"] for f in followup_docs if f.get("contact_id") is not None]
        contacts_by_id = await self.contact_repo.get_many_by_ids(user_id, followup_contact_ids)

        return {
            "query": cleaned,
            "contacts": [serialize_contact(c) for c in contact_docs],
            "followups": [
                serialize_followup(f, contact_doc=contacts_by_id.get(f.get("contact_id")))
                for f in followup_docs
            ],
        }
