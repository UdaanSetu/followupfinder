"""Verification tests for database schemas, indexes, seed definitions, and FastAPI OpenAPI spec."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.main import create_app  # noqa: E402
from database.indexes.create_indexes import COLLECTION_INDEXES  # noqa: E402
from database.schemas.collections import COLLECTION_SCHEMAS  # noqa: E402


def test_database_schemas_and_indexes_cover_all_collections() -> None:
    expected = {"users", "contacts", "followups", "activities", "extraction_logs"}
    assert set(COLLECTION_SCHEMAS.keys()) == expected
    assert set(COLLECTION_INDEXES.keys()) == expected

    # Verify users email unique index is defined
    user_indexes = COLLECTION_INDEXES["users"]
    assert any(idx.document.get("unique") is True and "email" in idx.document["key"] for idx in user_indexes)

    # Verify followups keeps event.status and followup.status distinct
    followup_props = COLLECTION_SCHEMAS["followups"]["$jsonSchema"]["properties"]
    assert "status" in followup_props["event"]["properties"]
    assert "status" in followup_props["followup"]["properties"]


def test_openapi_routes_registered() -> None:
    app = create_app()
    schema = app.openapi()
    paths = set(schema["paths"].keys())
    expected_paths = {
        "/health",
        "/api/health",
        "/api/auth/register",
        "/api/auth/login",
        "/api/auth/me",
        "/api/users/me",
        "/api/contacts",
        "/api/contacts/{contact_id}",
        "/api/followups",
        "/api/followups/extract",
        "/api/followups/approve",
        "/api/followups/extraction-logs",
        "/api/followups/{followup_id}",
        "/api/followups/{followup_id}/complete",
        "/api/followups/{followup_id}/cancel",
        "/api/dashboard/summary",
        "/api/dashboard/upcoming",
        "/api/activities",
        "/api/search",
    }
    assert expected_paths.issubset(paths)
