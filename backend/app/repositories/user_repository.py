"""MongoDB repository for the `users` collection."""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.models.common import utc_now


class DuplicateEmailError(ValueError):
    """Raised when registering an email address that already exists."""


class UserRepository:
    def __init__(self, db: AsyncDatabase) -> None:
        self.collection = db["users"]

    async def get_by_id(self, user_id: ObjectId) -> dict[str, Any] | None:
        return await self.collection.find_one({"_id": user_id})

    async def get_by_email(self, email: str) -> dict[str, Any] | None:
        return await self.collection.find_one({"email": email.strip().lower()})

    async def get_many_by_ids(self, user_ids: list[ObjectId]) -> dict[ObjectId, dict[str, Any]]:
        if not user_ids:
            return {}
        cursor = self.collection.find({"_id": {"$in": user_ids}})
        docs = await cursor.to_list(length=len(user_ids))
        return {doc["_id"]: doc for doc in docs}

    async def update_notification_settings(
        self, user_id: ObjectId, settings: dict[str, Any]
    ) -> dict[str, Any] | None:
        return await self.collection.find_one_and_update(
            {"_id": user_id},
            {"$set": {"notification_settings": settings, "updated_at": utc_now()}},
            return_document=True,
        )

    async def create(
        self,
        name: str,
        email: str,
        password_hash: str | None = None,
        auth_provider: str = "local",
        oauth_subject: str | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        doc: dict[str, Any] = {
            "name": name.strip(),
            "email": email.strip().lower(),
            "password_hash": password_hash,
            "auth_provider": auth_provider,
            "oauth_subject": oauth_subject,
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        try:
            result = await self.collection.insert_one(doc)
        except DuplicateKeyError as exc:
            raise DuplicateEmailError("A user with this email already exists.") from exc
        doc["_id"] = result.inserted_id
        return doc

    async def link_oauth_provider(
        self, user_id: ObjectId, auth_provider: str, oauth_subject: str
    ) -> dict[str, Any] | None:
        return await self.collection.find_one_and_update(
            {"_id": user_id},
            {
                "$set": {
                    "auth_provider": auth_provider,
                    "oauth_subject": oauth_subject,
                    "updated_at": utc_now(),
                }
            },
            return_document=True,
        )
