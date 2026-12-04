"""Contact document serializer."""

from __future__ import annotations

from typing import Any

from app.models.common import serialize_document_ids


def serialize_contact(doc: dict[str, Any]) -> dict[str, Any]:
    """Serialize a MongoDB contact document for API output."""
    return serialize_document_ids(doc, ("user_id",))
