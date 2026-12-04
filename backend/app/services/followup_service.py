"""Follow-up business logic, AI draft validation, and user-review approval flow."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from bson import ObjectId

from app.models.common import parse_object_id
from app.models.extraction_log import DEFAULT_MODEL_INFO, serialize_extraction_log
from app.models.followup import (
    EVENT_STATUSES,
    EVENT_TYPES,
    FOLLOWUP_ACTIONS,
    serialize_followup,
)
from app.repositories.activity_repository import ActivityRepository
from app.repositories.contact_repository import ContactRepository
from app.repositories.extraction_log_repository import ExtractionLogRepository
from app.repositories.followup_repository import FollowUpRepository
from app.schemas.followup import (
    FollowUpApproveRequest,
    FollowUpCreate,
    FollowUpUpdate,
)
from app.services.ai_client import AIClient
from app.services.contact_service import ContactService
from app.services.date_resolver import resolve_date_expression
from app.services.exceptions import BadRequestError, NotFoundError


def _sanitize_ai_output(
    raw_output: dict[str, Any],
    reference_date: datetime | None = None,
) -> dict[str, Any]:
    """Validate and normalize untrusted AI extraction output into a clean draft."""
    raw_contact = raw_output.get("contact") if isinstance(raw_output.get("contact"), dict) else {}
    raw_event = raw_output.get("event") if isinstance(raw_output.get("event"), dict) else {}
    raw_followup = raw_output.get("followup") if isinstance(raw_output.get("followup"), dict) else {}

    event_type = raw_event.get("type")
    if not isinstance(event_type, str) or event_type.casefold() not in EVENT_TYPES:
        event_type = None
    else:
        event_type = event_type.casefold()

    event_status = raw_event.get("status")
    if not isinstance(event_status, str) or event_status.casefold() not in EVENT_STATUSES:
        event_status = None
    else:
        event_status = event_status.casefold()

    raw_amount = raw_event.get("amount")
    amount: float | None = None
    if isinstance(raw_amount, (int, float)) and not isinstance(raw_amount, bool) and raw_amount >= 0:
        amount = float(raw_amount)

    required = bool(raw_followup.get("required"))
    action = raw_followup.get("action")
    if required and isinstance(action, str) and action.casefold() in FOLLOWUP_ACTIONS:
        normalized_action: str | None = action.casefold()
    else:
        normalized_action = None

    date_expression = raw_followup.get("date_expression")
    if not isinstance(date_expression, str) or not date_expression.strip():
        date_expression = None
    else:
        date_expression = date_expression.strip()

    scheduled_at = resolve_date_expression(date_expression, reference_date=reference_date) if required else None

    return {
        "contact": {
            "name": raw_contact.get("name").strip() if isinstance(raw_contact.get("name"), str) and raw_contact.get("name").strip() else None,
            "organization": (
                raw_contact.get("organization").strip()
                if isinstance(raw_contact.get("organization"), str) and raw_contact.get("organization").strip()
                else None
            ),
        },
        "event": {
            "type": event_type,
            "description": (
                raw_event.get("description").strip()
                if isinstance(raw_event.get("description"), str) and raw_event.get("description").strip()
                else None
            ),
            "amount": amount,
            "currency": (
                raw_event.get("currency").strip()
                if isinstance(raw_event.get("currency"), str) and raw_event.get("currency").strip()
                else None
            ),
            "status": event_status,
        },
        "followup": {
            "required": required,
            "action": normalized_action if required else None,
            "scheduled_at": scheduled_at,
            "date_expression": date_expression if required else None,
            "status": "pending" if required else "not_required",
        },
    }


class FollowUpService:
    def __init__(
        self,
        followup_repo: FollowUpRepository,
        contact_repo: ContactRepository,
        activity_repo: ActivityRepository,
        extraction_log_repo: ExtractionLogRepository,
        contact_service: ContactService,
        ai_client: AIClient,
    ) -> None:
        self.followup_repo = followup_repo
        self.contact_repo = contact_repo
        self.activity_repo = activity_repo
        self.extraction_log_repo = extraction_log_repo
        self.contact_service = contact_service
        self.ai_client = ai_client

    async def extract_draft(
        self,
        user_id: ObjectId,
        text: str,
        reference_date: datetime | None = None,
    ) -> dict[str, Any]:
        """Call AI service, sanitize output, match existing contact, and log for review."""
        cleaned_text = text.strip()
        if not cleaned_text:
            raise BadRequestError("Input text cannot be empty.")

        raw_ai_output = await self.ai_client.extract(cleaned_text)
        sanitized = _sanitize_ai_output(raw_ai_output, reference_date=reference_date)

        matched_doc = await self.contact_repo.find_match(
            user_id=user_id,
            name=sanitized["contact"]["name"],
            organization=sanitized["contact"]["organization"],
        )
        matched_summary = None
        if matched_doc:
            matched_summary = {
                "id": str(matched_doc["_id"]),
                "name": matched_doc.get("name"),
                "organization": matched_doc.get("organization"),
                "phone": matched_doc.get("phone"),
                "email": matched_doc.get("email"),
            }

        needs_review_fields: list[str] = []
        if not sanitized["contact"]["name"] and not matched_summary:
            needs_review_fields.append("contact.name")
        if sanitized["followup"]["required"] and not sanitized["followup"]["scheduled_at"]:
            needs_review_fields.append("followup.scheduled_at")
        if sanitized["followup"]["required"] and not sanitized["followup"]["action"]:
            needs_review_fields.append("followup.action")

        log_doc = await self.extraction_log_repo.create(
            user_id=user_id,
            input_text=cleaned_text,
            ai_output=raw_ai_output,
            model=dict(DEFAULT_MODEL_INFO),
        )

        return {
            "extraction_log_id": str(log_doc["_id"]),
            "input_text": cleaned_text,
            "ai_output": raw_ai_output,
            "draft": {
                "contact": sanitized["contact"],
                "matched_contact_id": matched_summary["id"] if matched_summary else None,
                "matched_contact": matched_summary,
                "event": sanitized["event"],
                "followup": sanitized["followup"],
                "needs_review_fields": needs_review_fields,
            },
            "model": log_doc["model"],
        }

    async def approve_followup(self, user_id: ObjectId, payload: FollowUpApproveRequest) -> dict[str, Any]:
        """Persist user-reviewed AI extraction data and update extraction_logs.final_output."""
        create_payload = FollowUpCreate(
            contact_id=payload.contact_id,
            contact=payload.contact,
            event=payload.event,
            followup=payload.followup,
            source={
                "original_text": payload.original_text,
                "created_by": "ai",
                "reviewed_by_user": True,
            },
        )
        created = await self.create_followup(user_id, create_payload)

        if payload.extraction_log_id:
            try:
                log_id = parse_object_id(payload.extraction_log_id, "extraction_log_id")
            except ValueError as exc:
                raise BadRequestError(str(exc)) from exc
            final_snapshot = {
                "contact_id": created["contact_id"],
                "contact": created.get("contact"),
                "event": created["event"],
                "followup": {
                    **created["followup"],
                    "scheduled_at": (
                        created["followup"]["scheduled_at"].isoformat()
                        if isinstance(created["followup"].get("scheduled_at"), datetime)
                        else created["followup"].get("scheduled_at")
                    ),
                },
            }
            updated_log = await self.extraction_log_repo.update_final_output(user_id, log_id, final_snapshot)
            if updated_log is None:
                raise NotFoundError("Extraction log not found.")

        return created

    async def create_followup(self, user_id: ObjectId, payload: FollowUpCreate) -> dict[str, Any]:
        """Create a follow-up record (resolving/creating contact and logging activity)."""
        contact_doc = await self.contact_service.resolve_or_create_contact(
            user_id=user_id,
            contact_id_str=payload.contact_id,
            contact_input=payload.contact,
        )

        followup_data = payload.followup.model_dump()
        if followup_data.get("required") and followup_data.get("scheduled_at") is None:
            resolved = resolve_date_expression(followup_data.get("date_expression"))
            if resolved is not None:
                followup_data["scheduled_at"] = resolved
        followup_data.setdefault("reminder_sent_at", None)

        source_data = (
            payload.source.model_dump()
            if payload.source is not None
            else {"original_text": None, "created_by": "manual", "reviewed_by_user": True}
        )

        doc = await self.followup_repo.create(
            user_id=user_id,
            contact_id=contact_doc["_id"],
            event=payload.event.model_dump(),
            followup=followup_data,
            source=source_data,
        )

        action_label = followup_data.get("action") or "follow-up"
        desc_detail = payload.event.description or payload.event.type or "business event"
        await self.activity_repo.create(
            user_id=user_id,
            activity_type="followup_created",
            description=f"Created {action_label} follow-up for {desc_detail} with {contact_doc['name']}",
            followup_id=doc["_id"],
            contact_id=contact_doc["_id"],
        )
        return serialize_followup(doc, contact_doc=contact_doc)

    async def get_followup(self, user_id: ObjectId, followup_id_str: str) -> dict[str, Any]:
        try:
            followup_id = parse_object_id(followup_id_str, "followup_id")
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        doc = await self.followup_repo.get_by_id(user_id, followup_id)
        if not doc:
            raise NotFoundError("Follow-up not found.")

        contact_doc = None
        if doc.get("contact_id"):
            contact_doc = await self.contact_repo.get_by_id(user_id, doc["contact_id"])
        return serialize_followup(doc, contact_doc=contact_doc)

    async def list_followups(
        self,
        user_id: ObjectId,
        status: str | None = None,
        contact_id_str: str | None = None,
        event_type: str | None = None,
        query: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        contact_id: ObjectId | None = None
        if contact_id_str:
            try:
                contact_id = parse_object_id(contact_id_str, "contact_id")
            except ValueError as exc:
                raise BadRequestError(str(exc)) from exc

        matching_contact_ids: list[ObjectId] | None = None
        if query and query.strip():
            matched_contacts, _ = await self.contact_repo.list_by_user(
                user_id=user_id,
                query=query,
                page=1,
                limit=100,
            )
            matching_contact_ids = [c["_id"] for c in matched_contacts]

        docs, total = await self.followup_repo.list_by_user(
            user_id=user_id,
            status=status,
            contact_id=contact_id,
            event_type=event_type,
            query=query,
            matching_contact_ids=matching_contact_ids,
            page=page,
            limit=limit,
        )
        contact_ids = [d["contact_id"] for d in docs if d.get("contact_id") is not None]
        contacts_by_id = await self.contact_repo.get_many_by_ids(user_id, contact_ids)
        serialized = [
            serialize_followup(d, contact_doc=contacts_by_id.get(d.get("contact_id")))
            for d in docs
        ]
        return serialized, total

    async def update_followup(
        self,
        user_id: ObjectId,
        followup_id_str: str,
        payload: FollowUpUpdate,
    ) -> dict[str, Any]:
        try:
            followup_id = parse_object_id(followup_id_str, "followup_id")
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        existing = await self.followup_repo.get_by_id(user_id, followup_id)
        if not existing:
            raise NotFoundError("Follow-up not found.")

        updates: dict[str, Any] = {}
        if payload.contact_id is not None:
            try:
                new_contact_id = parse_object_id(payload.contact_id, "contact_id")
            except ValueError as exc:
                raise BadRequestError(str(exc)) from exc
            contact = await self.contact_repo.get_by_id(user_id, new_contact_id)
            if not contact:
                raise NotFoundError("Referenced contact not found.")
            updates["contact_id"] = new_contact_id

        if payload.event is not None:
            updates["event"] = payload.event.model_dump()
        if payload.followup is not None:
            followup_dict = payload.followup.model_dump()
            if followup_dict.get("required") and followup_dict.get("scheduled_at") is None:
                resolved = resolve_date_expression(followup_dict.get("date_expression"))
                if resolved is not None:
                    followup_dict["scheduled_at"] = resolved
            followup_dict["reminder_sent_at"] = None
            updates["followup"] = followup_dict
        if payload.source is not None:
            updates["source"] = payload.source.model_dump()

        updated = await self.followup_repo.update(user_id, followup_id, updates)
        contact_doc = None
        if updated and updated.get("contact_id"):
            contact_doc = await self.contact_repo.get_by_id(user_id, updated["contact_id"])

        await self.activity_repo.create(
            user_id=user_id,
            activity_type="followup_updated",
            description="Updated follow-up details",
            followup_id=followup_id,
            contact_id=updated.get("contact_id") if updated else None,
        )
        return serialize_followup(updated, contact_doc=contact_doc)

    async def complete_followup(self, user_id: ObjectId, followup_id_str: str) -> dict[str, Any]:
        return await self._change_followup_status(
            user_id=user_id,
            followup_id_str=followup_id_str,
            new_status="completed",
            activity_type="followup_completed",
            verb="completed",
        )

    async def cancel_followup(self, user_id: ObjectId, followup_id_str: str) -> dict[str, Any]:
        return await self._change_followup_status(
            user_id=user_id,
            followup_id_str=followup_id_str,
            new_status="cancelled",
            activity_type="followup_cancelled",
            verb="cancelled",
        )

    async def _change_followup_status(
        self,
        user_id: ObjectId,
        followup_id_str: str,
        new_status: str,
        activity_type: str,
        verb: str,
    ) -> dict[str, Any]:
        try:
            followup_id = parse_object_id(followup_id_str, "followup_id")
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        updated = await self.followup_repo.update_status(user_id, followup_id, new_status)
        if not updated:
            raise NotFoundError("Follow-up not found.")

        contact_doc = None
        if updated.get("contact_id"):
            contact_doc = await self.contact_repo.get_by_id(user_id, updated["contact_id"])
        contact_name = contact_doc["name"] if contact_doc else "contact"
        action = updated.get("followup", {}).get("action") or "follow-up"

        await self.activity_repo.create(
            user_id=user_id,
            activity_type=activity_type,
            description=f"Follow-up {action} {verb} with {contact_name}",
            followup_id=followup_id,
            contact_id=updated.get("contact_id"),
        )
        return serialize_followup(updated, contact_doc=contact_doc)

    async def list_extraction_logs(
        self,
        user_id: ObjectId,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        docs, total = await self.extraction_log_repo.list_by_user(user_id=user_id, page=page, limit=limit)
        return [serialize_extraction_log(doc) for doc in docs], total
