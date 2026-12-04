"""MongoDB repository for the `followups` collection."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.models.common import utc_now


class FollowUpRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection = db["followups"]

    async def create(
        self,
        user_id: ObjectId,
        contact_id: ObjectId | None,
        event: dict[str, Any],
        followup: dict[str, Any],
        source: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now()
        doc: dict[str, Any] = {
            "user_id": user_id,
            "contact_id": contact_id,
            "event": event,
            "followup": followup,
            "source": source,
            "created_at": now,
            "updated_at": now,
        }
        result = await self.collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    async def get_by_id(self, user_id: ObjectId, followup_id: ObjectId) -> dict[str, Any] | None:
        return await self.collection.find_one({"_id": followup_id, "user_id": user_id})

    async def list_by_user(
        self,
        user_id: ObjectId,
        status: str | None = None,
        contact_id: ObjectId | None = None,
        event_type: str | None = None,
        query: str | None = None,
        matching_contact_ids: list[ObjectId] | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        filters: dict[str, Any] = {"user_id": user_id}
        if status:
            filters["followup.status"] = status
        if contact_id is not None:
            filters["contact_id"] = contact_id
        if event_type:
            filters["event.type"] = event_type
        if query and query.strip():
            pattern = {"$regex": re.escape(query.strip()), "$options": "i"}
            or_clauses: list[dict[str, Any]] = [
                {"event.description": pattern},
                {"event.type": pattern},
                {"followup.action": pattern},
                {"source.original_text": pattern},
            ]
            if matching_contact_ids:
                or_clauses.append({"contact_id": {"$in": matching_contact_ids}})
            filters["$or"] = or_clauses

        total = await self.collection.count_documents(filters)
        skip = (page - 1) * limit
        cursor = (
            self.collection.find(filters)
            .sort([("followup.scheduled_at", ASCENDING), ("created_at", DESCENDING)])
            .skip(skip)
            .limit(limit)
        )
        items = await cursor.to_list(length=limit)
        return items, total

    async def update(
        self,
        user_id: ObjectId,
        followup_id: ObjectId,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        if not updates:
            return await self.get_by_id(user_id, followup_id)
        payload = dict(updates)
        payload["updated_at"] = utc_now()
        return await self.collection.find_one_and_update(
            {"_id": followup_id, "user_id": user_id},
            {"$set": payload},
            return_document=True,
        )

    async def update_status(
        self,
        user_id: ObjectId,
        followup_id: ObjectId,
        new_status: str,
    ) -> dict[str, Any] | None:
        now = utc_now()
        return await self.collection.find_one_and_update(
            {"_id": followup_id, "user_id": user_id},
            {"$set": {"followup.status": new_status, "updated_at": now}},
            return_document=True,
        )

    async def get_dashboard_summary(self, user_id: ObjectId, start_of_today: datetime, end_of_today: datetime) -> dict[str, Any]:
        pipeline = [
            {"$match": {"user_id": user_id}},
            {
                "$group": {
                    "_id": None,
                    "total_followups": {"$sum": 1},
                    "pending_count": {
                        "$sum": {"$cond": [{"$eq": ["$followup.status", "pending"]}, 1, 0]}
                    },
                    "completed_count": {
                        "$sum": {"$cond": [{"$eq": ["$followup.status", "completed"]}, 1, 0]}
                    },
                    "cancelled_count": {
                        "$sum": {"$cond": [{"$eq": ["$followup.status", "cancelled"]}, 1, 0]}
                    },
                    "overdue_count": {
                        "$sum": {
                            "$cond": [
                                {
                                    "$and": [
                                        {"$eq": ["$followup.status", "pending"]},
                                        {"$ne": ["$followup.scheduled_at", None]},
                                        {"$lt": ["$followup.scheduled_at", start_of_today]},
                                    ]
                                },
                                1,
                                0,
                            ]
                        }
                    },
                    "due_today_count": {
                        "$sum": {
                            "$cond": [
                                {
                                    "$and": [
                                        {"$eq": ["$followup.status", "pending"]},
                                        {"$ne": ["$followup.scheduled_at", None]},
                                        {"$gte": ["$followup.scheduled_at", start_of_today]},
                                        {"$lte": ["$followup.scheduled_at", end_of_today]},
                                    ]
                                },
                                1,
                                0,
                            ]
                        }
                    },
                    "total_pipeline_amount": {"$sum": {"$ifNull": ["$event.amount", 0]}},
                    "pending_amount": {
                        "$sum": {
                            "$cond": [
                                {"$eq": ["$followup.status", "pending"]},
                                {"$ifNull": ["$event.amount", 0]},
                                0,
                            ]
                        }
                    },
                }
            },
        ]
        cursor = await self.collection.aggregate(pipeline)
        rows = await cursor.to_list(length=1)
        if not rows:
            return {
                "total_followups": 0,
                "pending_count": 0,
                "completed_count": 0,
                "cancelled_count": 0,
                "overdue_count": 0,
                "due_today_count": 0,
                "total_pipeline_amount": 0.0,
                "pending_amount": 0.0,
            }
        row = rows[0]
        row.pop("_id", None)
        row["total_pipeline_amount"] = float(row.get("total_pipeline_amount") or 0.0)
        row["pending_amount"] = float(row.get("pending_amount") or 0.0)
        return row

    async def get_pending_for_upcoming(self, user_id: ObjectId, limit: int = 100) -> list[dict[str, Any]]:
        cursor = (
            self.collection.find({"user_id": user_id, "followup.status": "pending"})
            .sort([("followup.scheduled_at", ASCENDING), ("created_at", DESCENDING)])
            .limit(limit)
        )
        return await cursor.to_list(length=limit)

    async def find_pending_unsent_reminders(
        self, max_scheduled_at: datetime, limit: int = 200
    ) -> list[dict[str, Any]]:
        cursor = (
            self.collection.find(
                {
                    "followup.status": "pending",
                    "followup.required": True,
                    "followup.scheduled_at": {"$ne": None, "$lte": max_scheduled_at},
                    "followup.reminder_sent_at": None,
                }
            )
            .sort([("followup.scheduled_at", ASCENDING)])
            .limit(limit)
        )
        return await cursor.to_list(length=limit)

    async def mark_reminder_sent(self, followup_id: ObjectId, sent_at: datetime) -> bool:
        updated = await self.collection.find_one_and_update(
            {"_id": followup_id, "followup.reminder_sent_at": None},
            {"$set": {"followup.reminder_sent_at": sent_at, "updated_at": utc_now()}},
            return_document=True,
        )
        return updated is not None
