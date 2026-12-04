"""Extraction log constants and document serializer."""

from __future__ import annotations

from typing import Any

from app.models.common import serialize_document_ids

DEFAULT_MODEL_INFO = {
    "name": "Qwen3-0.6B",
    "adapter": "LoRA Round3",
}


def serialize_extraction_log(doc: dict[str, Any]) -> dict[str, Any]:
    """Serialize a MongoDB extraction_logs document for API output."""
    return serialize_document_ids(doc, ("user_id",))
