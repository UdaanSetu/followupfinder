"""Idempotent MongoDB index definitions for FollowUpFinder."""

from __future__ import annotations

from pymongo import ASCENDING, DESCENDING, IndexModel, TEXT
from pymongo.database import Database

COLLECTION_INDEXES: dict[str, list[IndexModel]] = {
    "users": [
        IndexModel([("email", ASCENDING)], name="idx_users_email_unique", unique=True),
    ],
    "contacts": [
        IndexModel([("user_id", ASCENDING), ("name", ASCENDING)], name="idx_contacts_user_name"),
        IndexModel([("user_id", ASCENDING), ("organization", ASCENDING)], name="idx_contacts_user_org"),
        IndexModel([("user_id", ASCENDING), ("email", ASCENDING)], name="idx_contacts_user_email"),
        IndexModel(
            [
                ("name", TEXT),
                ("organization", TEXT),
                ("phone", TEXT),
                ("email", TEXT),
                ("notes", TEXT),
            ],
            name="idx_contacts_text",
        ),
    ],
    "followups": [
        IndexModel(
            [
                ("user_id", ASCENDING),
                ("followup.status", ASCENDING),
                ("followup.scheduled_at", ASCENDING),
            ],
            name="idx_followups_user_status_sched",
        ),
        IndexModel([("user_id", ASCENDING), ("contact_id", ASCENDING)], name="idx_followups_user_contact"),
        IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="idx_followups_user_created"),
        IndexModel(
            [
                ("followup.status", ASCENDING),
                ("followup.required", ASCENDING),
                ("followup.reminder_sent_at", ASCENDING),
                ("followup.scheduled_at", ASCENDING),
            ],
            name="idx_followups_reminder_lookup",
        ),
        IndexModel(
            [
                ("event.description", TEXT),
                ("source.original_text", TEXT),
                ("followup.action", TEXT),
            ],
            name="idx_followups_text",
        ),
    ],
    "activities": [
        IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="idx_activities_user_created"),
        IndexModel([("followup_id", ASCENDING), ("created_at", DESCENDING)], name="idx_activities_followup_created"),
        IndexModel([("correlation_id", ASCENDING)], name="idx_activities_correlation_id"),
    ],
    "extraction_logs": [
        IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="idx_extraction_logs_user_created"),
        IndexModel([("correlation_id", ASCENDING)], name="idx_extraction_logs_correlation_id"),
    ],
}


def apply_indexes(db: Database) -> dict[str, list[str]]:
    """Create all indexes across the 5 FollowUpFinder collections."""
    created: dict[str, list[str]] = {}
    for collection_name, indexes in COLLECTION_INDEXES.items():
        created[collection_name] = db[collection_name].create_indexes(indexes)
    return created
