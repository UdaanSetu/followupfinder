"""Health, info, and Prometheus metrics endpoints."""

from __future__ import annotations

import asyncio
import sys
from typing import Any

from fastapi import APIRouter, Depends, Response

from app.api.deps import get_ai_client
from app.core.config import get_settings
from app.core.database import mongo_manager
from app.core.metrics import collect_process_metrics, metrics_registry
from app.services.ai_client import AIClient

router = APIRouter(tags=["Observability"])

_PROMETHEUS_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"


@router.get("/livez")
@router.get("/api/livez")
async def livez() -> dict[str, str]:
    """Liveness probe endpoint checking process/event-loop availability."""
    return {"status": "alive"}


@router.get("/health")
@router.get("/api/health")
async def health(
    response: Response,
    ai_client: AIClient = Depends(get_ai_client),
) -> dict[str, Any]:
    settings = get_settings()
    db_ok, ai_status = await asyncio.gather(mongo_manager.ping(), ai_client.health())
    if not db_ok:
        response.status_code = 503
    return {
        "status": "ok" if db_ok else "degraded",
        "version": settings.app_version,
        "database": "connected" if db_ok else "disconnected",
        "ai_service": ai_status,
    }


@router.get("/info")
@router.get("/api/info")
async def info() -> dict[str, Any]:
    settings = get_settings()
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "python_version": sys.version.split()[0],
        "uptime_seconds": metrics_registry.uptime_seconds(),
        "process": collect_process_metrics(),
        "features": {
            "google_oauth": bool(settings.google_client_id and settings.google_client_secret),
            "public_signup": settings.allow_public_signup,
            "smtp_configured": bool(
                settings.smtp_host and settings.smtp_user and settings.smtp_password
            ),
            "ntfy_enabled": bool(settings.ntfy_base_url),
        },
    }


@router.get("/metrics")
@router.get("/api/metrics")
@router.get("/prometheus")
@router.get("/api/prometheus")
async def prometheus_metrics() -> Response:
    settings = get_settings()
    payload = metrics_registry.render_prometheus(settings.app_name, settings.app_version)
    return Response(content=payload, media_type=_PROMETHEUS_CONTENT_TYPE)
