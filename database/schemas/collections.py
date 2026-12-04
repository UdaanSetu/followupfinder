"""MongoDB $jsonSchema definitions and idempotent schema setup for FollowUpFinder."""

from __future__ import annotations

from typing import Any

from pymongo.database import Database
from pymongo.errors import CollectionInvalid, OperationFailure

COLLECTION_SCHEMAS: dict[str, dict[str, Any]] = {
    "users": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["name", "email", "is_active", "created_at", "updated_at"],
            "properties": {
                "name": {"bsonType": "string", "minLength": 1},
                "email": {"bsonType": "string", "minLength": 3},
                "password_hash": {"bsonType": ["string", "null"]},
                "auth_provider": {"bsonType": ["string", "null"], "enum": ["local", "google", None]},
                "oauth_subject": {"bsonType": ["string", "null"]},
                "is_active": {"bsonType": "bool"},
                "created_at": {"bsonType": "date"},
                "updated_at": {"bsonType": "date"},
            },
        }
    },
    "contacts": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["user_id", "name", "created_at", "updated_at"],
            "properties": {
                "user_id": {"bsonType": "objectId"},
                "name": {"bsonType": "string", "minLength": 1},
                "organization": {"bsonType": ["string", "null"]},
                "phone": {"bsonType": ["string", "null"]},
                "email": {"bsonType": ["string", "null"]},
                "notes": {"bsonType": ["string", "null"]},
                "created_at": {"bsonType": "date"},
                "updated_at": {"bsonType": "date"},
            },
        }
    },
    "followups": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["user_id", "event", "followup", "source", "created_at", "updated_at"],
            "properties": {
                "user_id": {"bsonType": "objectId"},
                "contact_id": {"bsonType": ["objectId", "null"]},
                "event": {
                    "bsonType": "object",
                    "properties": {
                        "type": {
                            "bsonType": ["string", "null"],
                            "enum": [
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
                                None,
                            ],
                        },
                        "description": {"bsonType": ["string", "null"]},
                        "amount": {"bsonType": ["number", "null"]},
                        "currency": {"bsonType": ["string", "null"]},
                        "status": {
                            "bsonType": ["string", "null"],
                            "enum": ["planned", "completed", "pending", "cancelled", "unknown", None],
                        },
                    },
                },
                "followup": {
                    "bsonType": "object",
                    "required": ["required", "status"],
                    "properties": {
                        "required": {"bsonType": "bool"},
                        "action": {"bsonType": ["string", "null"]},
                        "scheduled_at": {"bsonType": ["date", "null"]},
                        "date_expression": {"bsonType": ["string", "null"]},
                        "reminder_sent_at": {"bsonType": ["date", "null"]},
                        "status": {
                            "bsonType": "string",
                            "enum": ["pending", "completed", "cancelled", "not_required"],
                        },
                    },
                },
                "source": {
                    "bsonType": "object",
                    "required": ["created_by", "reviewed_by_user"],
                    "properties": {
                        "original_text": {"bsonType": ["string", "null"]},
                        "created_by": {"bsonType": "string", "enum": ["ai", "manual"]},
                        "reviewed_by_user": {"bsonType": "bool"},
                    },
                },
                "created_at": {"bsonType": "date"},
                "updated_at": {"bsonType": "date"},
            },
        }
    },
    "activities": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["user_id", "type", "description", "created_at"],
            "properties": {
                "user_id": {"bsonType": "objectId"},
                "followup_id": {"bsonType": ["objectId", "null"]},
                "contact_id": {"bsonType": ["objectId", "null"]},
                "type": {
                    "bsonType": "string",
                    "enum": [
                        "followup_created",
                        "followup_updated",
                        "followup_completed",
                        "followup_cancelled",
                        "contact_created",
                        "contact_updated",
                    ],
                },
                "description": {"bsonType": "string", "minLength": 1},
                "correlation_id": {"bsonType": ["string", "null"]},
                "created_at": {"bsonType": "date"},
            },
        }
    },
    "extraction_logs": {
        "$jsonSchema": {
            "bsonType": "object",
            "required": ["user_id", "input_text", "ai_output", "model", "created_at"],
            "properties": {
                "user_id": {"bsonType": "objectId"},
                "input_text": {"bsonType": "string", "minLength": 1},
                "ai_output": {"bsonType": "object"},
                "final_output": {"bsonType": ["object", "null"]},
                "model": {
                    "bsonType": "object",
                    "required": ["name", "adapter"],
                    "properties": {
                        "name": {"bsonType": "string"},
                        "adapter": {"bsonType": "string"},
                    },
                },
                "correlation_id": {"bsonType": ["string", "null"]},
                "created_at": {"bsonType": "date"},
                "updated_at": {"bsonType": ["date", "null"]},
            },
        }
    },
}


def apply_schemas(db: Database) -> list[str]:
    """Create collections if missing and apply $jsonSchema validation idempotently."""
    existing = set(db.list_collection_names())
    applied: list[str] = []

    for name, validator in COLLECTION_SCHEMAS.items():
        if name not in existing:
            try:
                db.create_collection(
                    name,
                    validator=validator,
                    validationLevel="moderate",
                    validationAction="error",
                )
                applied.append(f"created:{name}")
                continue
            except CollectionInvalid:
                pass

        try:
            db.command(
                {
                    "collMod": name,
                    "validator": validator,
                    "validationLevel": "moderate",
                    "validationAction": "error",
                }
            )
            applied.append(f"updated:{name}")
        except OperationFailure:
            # Some restricted MongoDB Atlas tiers restrict collMod; collection still exists.
            applied.append(f"exists:{name}")

    return applied
