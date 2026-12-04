"""Standalone unit tests for database schemas, indexes, and seed logic."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from database.indexes.create_indexes import COLLECTION_INDEXES, apply_indexes  # noqa: E402
from database.schemas.collections import COLLECTION_SCHEMAS, apply_schemas  # noqa: E402
from database.seed.seed_data import _hash_password_bcrypt_or_pbkdf2, seed_database  # noqa: E402


def test_all_five_collections_have_schemas_and_indexes() -> None:
    expected = {"users", "contacts", "followups", "activities", "extraction_logs"}
    assert set(COLLECTION_SCHEMAS.keys()) == expected
    assert set(COLLECTION_INDEXES.keys()) == expected

    # Ensure followups keeps event.status and followup.status distinct and includes reminder_sent_at
    f_props = COLLECTION_SCHEMAS["followups"]["$jsonSchema"]["properties"]
    assert "status" in f_props["event"]["properties"]
    assert "status" in f_props["followup"]["properties"]
    assert "reminder_sent_at" in f_props["followup"]["properties"]


def test_apply_schemas_and_indexes_idempotent() -> None:
    mock_db = MagicMock()
    mock_db.list_collection_names.return_value = ["users"]
    mock_db.__getitem__.return_value.create_indexes.return_value = ["idx"]

    schema_ops = apply_schemas(mock_db)
    assert "updated:users" in schema_ops
    assert "created:followups" in schema_ops

    idx_ops = apply_indexes(mock_db)
    assert set(idx_ops.keys()) == {"users", "contacts", "followups", "activities", "extraction_logs"}


def test_seed_password_is_hashed_never_plaintext() -> None:
    hashed = _hash_password_bcrypt_or_pbkdf2("MySecretPass123!")
    assert hashed != "MySecretPass123!"
    assert hashed.startswith("$2") or hashed.startswith("pbkdf2_sha256$")


def test_seed_database_skips_if_followups_exist(monkeypatch) -> None:
    monkeypatch.setenv("SEED_DEMO_PASSWORD", "test-only-seed-pass")
    mock_db = MagicMock()
    mock_db["users"].find_one.return_value = {"_id": "uid-1", "email": "anand@example.com"}
    mock_db["followups"].count_documents.return_value = 2

    counts = seed_database(mock_db)
    assert counts == {"users": 0, "contacts": 0, "followups": 0, "activities": 0, "extraction_logs": 0}
