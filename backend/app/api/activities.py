"""Activity audit history API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_activity_service, get_current_user
from app.models.activity import ACTIVITY_TYPES
from app.schemas.activity import ActivityResponse
from app.schemas.common import PaginatedResponse
from app.services.activity_service import ActivityService

router = APIRouter(prefix="/api/activities", tags=["Activities"])


@router.get("", response_model=PaginatedResponse[ActivityResponse])
async def list_activities(
    followup_id: str | None = Query(default=None),
    activity_type: str | None = Query(
        default=None,
        alias="type",
        pattern=f"^({'|'.join(ACTIVITY_TYPES)})$",
    ),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict[str, Any] = Depends(get_current_user),
    activity_service: ActivityService = Depends(get_activity_service),
) -> PaginatedResponse[ActivityResponse]:
    items, total = await activity_service.list_activities(
        user_id=current_user["_id"],
        followup_id_str=followup_id,
        activity_type=activity_type,
        page=page,
        limit=limit,
    )
    return PaginatedResponse.build(items=items, total=total, page=page, limit=limit)
