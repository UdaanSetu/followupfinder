"""Idempotent seed data for FollowUpFinder development and demo testing."""

from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

from pymongo.database import Database


def _hash_password_bcrypt_or_pbkdf2(password: str) -> str:
    """Hash a password using bcrypt when available (compatible with backend)."""
    try:
        import bcrypt

        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    except ImportError:
        salt = secrets.token_hex(16)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
        return f"pbkdf2_sha256${salt}${dk.hex()}"


def seed_database(db: Database) -> dict[str, int]:
    """Insert realistic sample FollowUpFinder data if not already present."""
    now = datetime.now(timezone.utc)
    demo_email = os.getenv("SEED_DEMO_EMAIL", "anand@example.com").strip().lower()
    demo_password = os.getenv("SEED_DEMO_PASSWORD")
    if not demo_password:
        # Never embed a fixed static production password; generate one if omitted.
        demo_password = secrets.token_urlsafe(16)
        generated_password = True
    else:
        generated_password = False

    counts = {"users": 0, "contacts": 0, "followups": 0, "activities": 0, "extraction_logs": 0}

    user = db["users"].find_one({"email": demo_email})
    if not user:
        user_doc = {
            "name": "Anand Kumar",
            "email": demo_email,
            "password_hash": _hash_password_bcrypt_or_pbkdf2(demo_password),
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        res = db["users"].insert_one(user_doc)
        user_id = res.inserted_id
        counts["users"] += 1
        if generated_password:
            print(f"Created demo user {demo_email} (set SEED_DEMO_PASSWORD to use a known password).")
    else:
        user_id = user["_id"]

    # Skip seeding follow-ups if this user already has followups
    if db["followups"].count_documents({"user_id": user_id}) > 0:
        return counts

    rahul_doc = {
        "user_id": user_id,
        "name": "Rahul Sharma",
        "organization": "ABC Technologies",
        "phone": "+919876543210",
        "email": "rahul@abctech.example.com",
        "notes": "Main contact for website project",
        "created_at": now,
        "updated_at": now,
    }
    neha_doc = {
        "user_id": user_id,
        "name": "Neha Verma",
        "organization": "XYZ Corp",
        "phone": "+919811112222",
        "email": "neha@xyzcorp.example.com",
        "notes": "Interested in enterprise onboarding",
        "created_at": now,
        "updated_at": now,
    }
    rahul_id = db["contacts"].insert_one(rahul_doc).inserted_id
    neha_id = db["contacts"].insert_one(neha_doc).inserted_id
    counts["contacts"] += 2

    tomorrow = (now + timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
    in_three_days = (now + timedelta(days=3)).replace(hour=15, minute=0, second=0, microsecond=0)

    rahul_text = (
        "Rahul from ABC Technologies gave us a quotation of ₹50,000 for website development. "
        "Call him tomorrow."
    )
    rahul_followup_doc = {
        "user_id": user_id,
        "contact_id": rahul_id,
        "event": {
            "type": "quotation",
            "description": "Website development",
            "amount": 50000.0,
            "currency": "INR",
            "status": "completed",
        },
        "followup": {
            "required": True,
            "action": "call",
            "scheduled_at": tomorrow,
            "date_expression": "tomorrow",
            "status": "pending",
        },
        "source": {
            "original_text": rahul_text,
            "created_by": "ai",
            "reviewed_by_user": True,
        },
        "created_at": now,
        "updated_at": now,
    }
    neha_text = "Met with Neha from XYZ Corp. She wants a demo next week."
    neha_followup_doc = {
        "user_id": user_id,
        "contact_id": neha_id,
        "event": {
            "type": "meeting",
            "description": "Product demo",
            "amount": None,
            "currency": None,
            "status": "completed",
        },
        "followup": {
            "required": True,
            "action": "call",
            "scheduled_at": in_three_days,
            "date_expression": "next week",
            "status": "pending",
        },
        "source": {
            "original_text": neha_text,
            "created_by": "ai",
            "reviewed_by_user": True,
        },
        "created_at": now,
        "updated_at": now,
    }

    rahul_fid = db["followups"].insert_one(rahul_followup_doc).inserted_id
    neha_fid = db["followups"].insert_one(neha_followup_doc).inserted_id
    counts["followups"] += 2

    db["activities"].insert_many(
        [
            {
                "user_id": user_id,
                "followup_id": None,
                "contact_id": rahul_id,
                "type": "contact_created",
                "description": "Created contact Rahul Sharma (ABC Technologies)",
                "created_at": now,
            },
            {
                "user_id": user_id,
                "followup_id": rahul_fid,
                "contact_id": rahul_id,
                "type": "followup_created",
                "description": "Scheduled call follow-up for Website development with Rahul Sharma",
                "created_at": now,
            },
            {
                "user_id": user_id,
                "followup_id": neha_fid,
                "contact_id": neha_id,
                "type": "followup_created",
                "description": "Scheduled call follow-up for Product demo with Neha Verma",
                "created_at": now,
            },
        ]
    )
    counts["activities"] += 3

    ai_sample_output = {
        "contact": {"name": "Rahul", "organization": "ABC Technologies"},
        "event": {
            "type": "quotation",
            "description": "website development",
            "amount": 50000,
            "currency": "INR",
            "status": "completed",
        },
        "followup": {
            "required": True,
            "action": "call",
            "date_expression": "tomorrow",
        },
    }
    db["extraction_logs"].insert_one(
        {
            "user_id": user_id,
            "input_text": rahul_text,
            "ai_output": ai_sample_output,
            "final_output": {
                "contact": {"name": "Rahul Sharma", "organization": "ABC Technologies"},
                "event": rahul_followup_doc["event"],
                "followup": {
                    "required": True,
                    "action": "call",
                    "scheduled_at": tomorrow.isoformat(),
                    "status": "pending",
                },
            },
            "model": {"name": "Qwen3-0.6B", "adapter": "LoRA Round3"},
            "created_at": now,
            "updated_at": now,
        }
    )
    counts["extraction_logs"] += 1
    return counts
