"""Follow-up CRUD and AI extraction/review API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_current_user, get_followup_service
from app.models.followup import EVENT_TYPES, FOLLOWUP_STATUSES
from app.schemas.common import PaginatedResponse
from app.schemas.followup import (
    AIExtractDraftResponse,
    AIExtractRequest,
    ExtractionLogResponse,
    FollowUpApproveRequest,
    FollowUpCreate,
    FollowUpResponse,
    FollowUpUpdate,
)
from app.services.followup_service import FollowUpService

router = APIRouter(prefix="/api/followups", tags=["FollowUps"])


@router.post("/extract", response_model=AIExtractDraftResponse)
async def extract_followup_draft(
    payload: AIExtractRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    followup_service: FollowUpService = Depends(get_followup_service),
) -> dict[str, Any]:
    return await followup_service.extract_draft(
        user_id=current_user["_id"],
        text=payload.text,
        reference_date=payload.reference_date,
    )


@router.post("/approve", response_model=FollowUpResponse, status_code=status.HTTP_201_CREATED)
async def approve_extracted_followup(
    payload: FollowUpApproveRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    followup_service: FollowUpService = Depends(get_followup_service),
) -> dict[str, Any]:
    return await followup_service.approve_followup(current_user["_id"], payload)


@router.get("/extraction-logs", response_model=PaginatedResponse[ExtractionLogResponse])
async def list_extraction_logs(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict[str, Any] = Depends(get_current_user),
    followup_service: FollowUpService = Depends(get_followup_service),
) -> PaginatedResponse[ExtractionLogResponse]:
    items, total = await followup_service.list_extraction_logs(
        user_id=current_user["_id"],
        page=page,
        limit=limit,
    )
    return PaginatedResponse.build(items=items, total=total, page=page, limit=limit)


@router.post("", response_model=FollowUpResponse, status_code=status.HTTP_201_CREATED)
async def create_followup(
    payload: FollowUpCreate,
    current_user: dict[str, Any] = Depends(get_current_user),
    followup_service: FollowUpService = Depends(get_followup_service),
) -> dict[str, Any]:
    return await followup_service.create_followup(current_user["_id"], payload)


@router.get("", response_model=PaginatedResponse[FollowUpResponse])
async def list_followups(
    status_filter: str | None = Query(
        default=None,
        alias="status",
        pattern=f"^({'|'.join(FOLLOWUP_STATUSES)})$",
    ),
    contact_id: str | None = Query(default=None),
    event_type: str | None = Query(default=None, pattern=f"^({'|'.join(EVENT_TYPES)})$"),
    q: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict[str, Any] = Depends(get_current_user),
    followup_service: FollowUpService = Depends(get_followup_service),
) -> PaginatedResponse[FollowUpResponse]:
    items, total = await followup_service.list_followups(
        user_id=current_user["_id"],
        status=status_filter,
        contact_id_str=contact_id,
        event_type=event_type,
        query=q,
        page=page,
        limit=limit,
    )
    return PaginatedResponse.build(items=items, total=total, page=page, limit=limit)


@router.get("/{followup_id}", response_model=FollowUpResponse)
async def get_followup(
    followup_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    followup_service: FollowUpService = Depends(get_followup_service),
) -> dict[str, Any]:
    return await followup_service.get_followup(current_user["_id"], followup_id)


@router.put("/{followup_id}", response_model=FollowUpResponse)
async def update_followup(
    followup_id: str,
    payload: FollowUpUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
    followup_service: FollowUpService = Depends(get_followup_service),
) -> dict[str, Any]:
    return await followup_service.update_followup(current_user["_id"], followup_id, payload)


@router.patch("/{followup_id}/complete", response_model=FollowUpResponse)
async def complete_followup(
    followup_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    followup_service: FollowUpService = Depends(get_followup_service),
) -> dict[str, Any]:
    return await followup_service.complete_followup(current_user["_id"], followup_id)


@router.patch("/{followup_id}/cancel", response_model=FollowUpResponse)
async def cancel_followup(
    followup_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    followup_service: FollowUpService = Depends(get_followup_service),
) -> dict[str, Any]:
    return await followup_service.cancel_followup(current_user["_id"], followup_id)
