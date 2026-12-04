"""Dashboard summary and upcoming follow-ups API routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user, get_dashboard_service
from app.schemas.dashboard import DashboardSummaryResponse, UpcomingFollowUpsResponse
from app.services.dashboard_service import DashboardService

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
async def get_dashboard_summary(
    current_user: dict[str, Any] = Depends(get_current_user),
    dashboard_service: DashboardService = Depends(get_dashboard_service),
) -> dict[str, Any]:
    return await dashboard_service.get_summary(current_user["_id"])


@router.get("/upcoming", response_model=UpcomingFollowUpsResponse)
async def get_upcoming_followups(
    current_user: dict[str, Any] = Depends(get_current_user),
    dashboard_service: DashboardService = Depends(get_dashboard_service),
) -> dict[str, Any]:
    return await dashboard_service.get_upcoming(current_user["_id"])
