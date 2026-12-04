"""Activity audit constants and document serializer."""

from __future__ import annotations

from typing import Any

from app.models.common import serialize_document_ids

ACTIVITY_TYPES = (
    "followup_created",
    "followup_updated",
    "followup_completed",
    "followup_cancelled",
    "contact_created",
    "contact_updated",
)


def serialize_activity(doc: dict[str, Any]) -> dict[str, Any]:
    """Serialize a MongoDB activity document for API output."""
    return serialize_document_ids(doc, ("user_id", "followup_id", "contact_id"))
