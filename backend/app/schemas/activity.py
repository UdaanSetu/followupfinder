"""Activity audit log response schema."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.models.activity import ACTIVITY_TYPES

ActivityType = Literal[ACTIVITY_TYPES]


class ActivityResponse(BaseModel):
    id: str
    user_id: str
    followup_id: str | None = None
    contact_id: str | None = None
    type: ActivityType
    description: str
    correlation_id: str | None = None
    created_at: datetime
