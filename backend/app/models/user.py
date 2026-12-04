"""User document serializer."""

from __future__ import annotations

from typing import Any

from app.models.common import serialize_document_ids


def serialize_user(doc: dict[str, Any]) -> dict[str, Any]:
    """Serialize a MongoDB user document, stripping password_hash."""
    serialized = serialize_document_ids(doc, ())
    serialized.pop("password_hash", None)
    return serialized
