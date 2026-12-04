"""Shared MongoDB ObjectId and timestamp utilities."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId


class InvalidObjectIdError(ValueError):
    """Raised when an ID string is not a valid 24-character MongoDB ObjectId."""


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def parse_object_id(value: str | ObjectId, field_name: str = "id") -> ObjectId:
    """Convert a hex string or ObjectId into a valid BSON ObjectId."""
    if isinstance(value, ObjectId):
        return value
    if not isinstance(value, str) or not value.strip():
        raise InvalidObjectIdError(f"Invalid {field_name}: must be a non-empty ObjectId string")
    try:
        return ObjectId(value.strip())
    except InvalidId as exc:
        raise InvalidObjectIdError(f"Invalid {field_name}: '{value}' is not a valid ObjectId") from exc


def serialize_id(value: ObjectId | str | None) -> str | None:
    """Convert a BSON ObjectId (or string) to a string for API responses."""
    if value is None:
        return None
    return str(value)


def serialize_document_ids(doc: dict[str, Any], id_fields: tuple[str, ...]) -> dict[str, Any]:
    """Return a shallow copy of a MongoDB document with `_id` -> `id` and ObjectId fields serialized."""
    out = dict(doc)
    if "_id" in out:
        out["id"] = str(out.pop("_id"))
    for field in id_fields:
        if field in out and out[field] is not None:
            out[field] = str(out[field])
    return out
