"""Activity audit history service."""

from __future__ import annotations

from bson import ObjectId

from app.models.activity import serialize_activity
from app.models.common import parse_object_id
from app.repositories.activity_repository import ActivityRepository
from app.services.exceptions import BadRequestError


class ActivityService:
    def __init__(self, activity_repo: ActivityRepository) -> None:
        self.activity_repo = activity_repo

    async def list_activities(
        self,
        user_id: ObjectId,
        followup_id_str: str | None = None,
        activity_type: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[dict], int]:
        followup_id: ObjectId | None = None
        if followup_id_str:
            try:
                followup_id = parse_object_id(followup_id_str, "followup_id")
            except ValueError as exc:
                raise BadRequestError(str(exc)) from exc

        docs, total = await self.activity_repo.list_by_user(
            user_id=user_id,
            followup_id=followup_id,
            activity_type=activity_type,
            page=page,
            limit=limit,
        )
        return [serialize_activity(doc) for doc in docs], total
