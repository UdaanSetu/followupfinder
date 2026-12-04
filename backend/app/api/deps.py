"""FastAPI dependency injection providers for authentication and services."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.asynchronous.database import AsyncDatabase

from app.core.database import get_database
from app.core.security import AuthenticationError, decode_access_token
from app.models.common import InvalidObjectIdError, parse_object_id
from app.repositories.activity_repository import ActivityRepository
from app.repositories.contact_repository import ContactRepository
from app.repositories.extraction_log_repository import ExtractionLogRepository
from app.repositories.followup_repository import FollowUpRepository
from app.repositories.user_repository import UserRepository
from app.services.activity_service import ActivityService
from app.services.ai_client import AIClient, shared_ai_client
from app.services.auth_service import AuthService
from app.services.contact_service import ContactService
from app.services.dashboard_service import DashboardService
from app.services.followup_service import FollowUpService
from app.services.notification_service import NotificationService

bearer_scheme = HTTPBearer(auto_error=False)


def get_ai_client() -> AIClient:
    return shared_ai_client


def get_auth_service(db: AsyncDatabase = Depends(get_database)) -> AuthService:
    return AuthService(UserRepository(db))


def get_contact_service(db: AsyncDatabase = Depends(get_database)) -> ContactService:
    return ContactService(ContactRepository(db), ActivityRepository(db))


def get_activity_service(db: AsyncDatabase = Depends(get_database)) -> ActivityService:
    return ActivityService(ActivityRepository(db))


def get_dashboard_service(db: AsyncDatabase = Depends(get_database)) -> DashboardService:
    return DashboardService(FollowUpRepository(db), ContactRepository(db))


def get_notification_service(db: AsyncDatabase = Depends(get_database)) -> NotificationService:
    return NotificationService(
        user_repo=UserRepository(db),
        followup_repo=FollowUpRepository(db),
        contact_repo=ContactRepository(db),
        activity_repo=ActivityRepository(db),
    )


def get_followup_service(
    db: AsyncDatabase = Depends(get_database),
    ai_client: AIClient = Depends(get_ai_client),
) -> FollowUpService:
    contact_repo = ContactRepository(db)
    activity_repo = ActivityRepository(db)
    return FollowUpService(
        followup_repo=FollowUpRepository(db),
        contact_repo=contact_repo,
        activity_repo=activity_repo,
        extraction_log_repo=ExtractionLogRepository(db),
        contact_service=ContactService(contact_repo, activity_repo),
        ai_client=ai_client,
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncDatabase = Depends(get_database),
) -> dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = parse_object_id(payload["sub"], "user_id")
    except (AuthenticationError, InvalidObjectIdError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user_doc = await UserRepository(db).get_by_id(user_id)
    if not user_doc or not user_doc.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_doc
