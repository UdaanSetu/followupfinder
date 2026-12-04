"""Follow-up domain constants and document serializer."""

from __future__ import annotations

from typing import Any

from app.models.common import serialize_document_ids

EVENT_TYPES = (
    "quotation",
    "payment",
    "meeting",
    "call",
    "message",
    "email",
    "appointment",
    "order",
    "delivery",
    "document",
    "project",
    "service",
    "visit",
    "complaint",
    "proposal",
    "other",
)

EVENT_STATUSES = ("planned", "completed", "pending", "cancelled", "unknown")

FOLLOWUP_STATUSES = ("pending", "completed", "cancelled", "not_required")

FOLLOWUP_ACTIONS = ("call", "message", "email", "meeting", "other")

CREATED_BY_SOURCES = ("ai", "manual")


def serialize_followup(doc: dict[str, Any], contact_doc: dict[str, Any] | None = None) -> dict[str, Any]:
    """Serialize a MongoDB followup document with optional embedded contact summary."""
    serialized = serialize_document_ids(doc, ("user_id", "contact_id"))
    if contact_doc is not None:
        serialized["contact"] = {
            "id": str(contact_doc["_id"]),
            "name": contact_doc.get("name"),
            "organization": contact_doc.get("organization"),
            "phone": contact_doc.get("phone"),
            "email": contact_doc.get("email"),
        }
    return serialized
