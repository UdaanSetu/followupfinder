"""MongoDB repository for the `extraction_logs` collection."""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.core.logging_config import get_correlation_id
from app.models.common import utc_now
from app.models.extraction_log import DEFAULT_MODEL_INFO


class ExtractionLogRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection = db["extraction_logs"]

    async def create(
        self,
        user_id: ObjectId,
        input_text: str,
        ai_output: dict[str, Any],
        model: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        doc: dict[str, Any] = {
            "user_id": user_id,
            "input_text": input_text,
            "ai_output": ai_output,
            "final_output": None,
            "model": model or dict(DEFAULT_MODEL_INFO),
            "correlation_id": get_correlation_id(),
            "created_at": now,
            "updated_at": now,
        }
        result = await self.collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    async def get_by_id(self, user_id: ObjectId, log_id: ObjectId) -> dict[str, Any] | None:
        return await self.collection.find_one({"_id": log_id, "user_id": user_id})

    async def update_final_output(
        self,
        user_id: ObjectId,
        log_id: ObjectId,
        final_output: dict[str, Any],
    ) -> dict[str, Any] | None:
        return await self.collection.find_one_and_update(
            {"_id": log_id, "user_id": user_id},
            {"$set": {"final_output": final_output, "updated_at": utc_now()}},
            return_document=True,
        )

    async def list_by_user(
        self,
        user_id: ObjectId,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        filters = {"user_id": user_id}
        total = await self.collection.count_documents(filters)
        skip = (page - 1) * limit
        cursor = self.collection.find(filters).sort("created_at", DESCENDING).skip(skip).limit(limit)
        items = await cursor.to_list(length=limit)
        return items, total
