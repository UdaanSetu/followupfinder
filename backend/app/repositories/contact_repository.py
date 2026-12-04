"""MongoDB repository for the `contacts` collection."""

from __future__ import annotations

import re
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.models.common import utc_now


class ContactRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection = db["contacts"]

    async def create(self, user_id: ObjectId, data: dict[str, Any]) -> dict[str, Any]:
        now = utc_now()
        doc = {
            "user_id": user_id,
            "name": data["name"].strip(),
            "organization": data.get("organization"),
            "phone": data.get("phone"),
            "email": data.get("email"),
            "notes": data.get("notes"),
            "created_at": now,
            "updated_at": now,
        }
        result = await self.collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    async def get_by_id(self, user_id: ObjectId, contact_id: ObjectId) -> dict[str, Any] | None:
        return await self.collection.find_one({"_id": contact_id, "user_id": user_id})

    async def get_many_by_ids(self, user_id: ObjectId, contact_ids: list[ObjectId]) -> dict[ObjectId, dict[str, Any]]:
        if not contact_ids:
            return {}
        cursor = self.collection.find({"_id": {"$in": contact_ids}, "user_id": user_id})
        docs = await cursor.to_list(length=len(contact_ids))
        return {doc["_id"]: doc for doc in docs}

    async def find_match(
        self,
        user_id: ObjectId,
        name: str | None,
        organization: str | None = None,
    ) -> dict[str, Any] | None:
        """Find an existing contact matching by case-insensitive name (and optionally org)."""
        if not name or not name.strip():
            return None
        name_regex = {"$regex": f"^{re.escape(name.strip())}$", "$options": "i"}
        if organization and organization.strip():
            org_regex = {"$regex": f"^{re.escape(organization.strip())}$", "$options": "i"}
            exact = await self.collection.find_one(
                {"user_id": user_id, "name": name_regex, "organization": org_regex}
            )
            if exact:
                return exact
        return await self.collection.find_one({"user_id": user_id, "name": name_regex})

    async def list_by_user(
        self,
        user_id: ObjectId,
        query: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        filters: dict[str, Any] = {"user_id": user_id}
        if query and query.strip():
            pattern = {"$regex": re.escape(query.strip()), "$options": "i"}
            filters["$or"] = [
                {"name": pattern},
                {"organization": pattern},
                {"email": pattern},
                {"phone": pattern},
                {"notes": pattern},
            ]
        total = await self.collection.count_documents(filters)
        skip = (page - 1) * limit
        cursor = self.collection.find(filters).sort("name", ASCENDING).skip(skip).limit(limit)
        items = await cursor.to_list(length=limit)
        return items, total

    async def update(
        self,
        user_id: ObjectId,
        contact_id: ObjectId,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        if not updates:
            return await self.get_by_id(user_id, contact_id)
        payload = {k: v for k, v in updates.items() if v is not None or k in updates}
        payload["updated_at"] = utc_now()
        return await self.collection.find_one_and_update(
            {"_id": contact_id, "user_id": user_id},
            {"$set": payload},
            return_document=True,
        )

    async def count_by_user(self, user_id: ObjectId) -> int:
        return await self.collection.count_documents({"user_id": user_id})
