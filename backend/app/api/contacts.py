"""Contact CRUD API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_contact_service, get_current_user
from app.schemas.common import PaginatedResponse
from app.schemas.contact import ContactCreate, ContactResponse, ContactUpdate
from app.services.contact_service import ContactService

router = APIRouter(prefix="/api/contacts", tags=["Contacts"])


@router.post("", response_model=ContactResponse, status_code=status.HTTP_201_CREATED)
async def create_contact(
    payload: ContactCreate,
    current_user: dict[str, Any] = Depends(get_current_user),
    contact_service: ContactService = Depends(get_contact_service),
) -> dict[str, Any]:
    return await contact_service.create_contact(current_user["_id"], payload)


@router.get("", response_model=PaginatedResponse[ContactResponse])
async def list_contacts(
    q: str | None = Query(default=None, description="Filter contacts by name, org, phone, email, or notes"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict[str, Any] = Depends(get_current_user),
    contact_service: ContactService = Depends(get_contact_service),
) -> PaginatedResponse[ContactResponse]:
    items, total = await contact_service.list_contacts(
        user_id=current_user["_id"],
        query=q,
        page=page,
        limit=limit,
    )
    return PaginatedResponse.build(items=items, total=total, page=page, limit=limit)


@router.get("/{contact_id}", response_model=ContactResponse)
async def get_contact(
    contact_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    contact_service: ContactService = Depends(get_contact_service),
) -> dict[str, Any]:
    return await contact_service.get_contact(current_user["_id"], contact_id)


@router.put("/{contact_id}", response_model=ContactResponse)
async def update_contact(
    contact_id: str,
    payload: ContactUpdate,
    current_user: dict[str, Any] = Depends(get_current_user),
    contact_service: ContactService = Depends(get_contact_service),
) -> dict[str, Any]:
    return await contact_service.update_contact(current_user["_id"], contact_id, payload)
