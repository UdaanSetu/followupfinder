"""MongoDB repository for the `activities` collection."""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.core.logging_config import get_correlation_id
from app.models.common import utc_now


class ActivityRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection = db["activities"]

    async def create(
        self,
        user_id: ObjectId,
        activity_type: str,
        description: str,
        followup_id: ObjectId | None = None,
        contact_id: ObjectId | None = None,
    ) -> dict[str, Any]:
        doc: dict[str, Any] = {
            "user_id": user_id,
            "followup_id": followup_id,
            "contact_id": contact_id,
            "type": activity_type,
            "description": description,
            "correlation_id": get_correlation_id(),
            "created_at": utc_now(),
        }
        result = await self.collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    async def list_by_user(
        self,
        user_id: ObjectId,
        followup_id: ObjectId | None = None,
        activity_type: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        filters: dict[str, Any] = {"user_id": user_id}
        if followup_id is not None:
            filters["followup_id"] = followup_id
        if activity_type:
            filters["type"] = activity_type

        total = await self.collection.count_documents(filters)
        skip = (page - 1) * limit
        cursor = self.collection.find(filters).sort("created_at", DESCENDING).skip(skip).limit(limit)
        items = await cursor.to_list(length=limit)
        return items, total
