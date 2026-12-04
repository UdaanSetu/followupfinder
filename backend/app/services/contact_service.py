"""Contact business logic, entity resolution, and audit logging."""

from __future__ import annotations

from bson import ObjectId

from app.models.common import parse_object_id
from app.models.contact import serialize_contact
from app.repositories.activity_repository import ActivityRepository
from app.repositories.contact_repository import ContactRepository
from app.schemas.contact import ContactCreate, ContactUpdate
from app.services.exceptions import BadRequestError, NotFoundError


class ContactService:
    def __init__(self, contact_repo: ContactRepository, activity_repo: ActivityRepository) -> None:
        self.contact_repo = contact_repo
        self.activity_repo = activity_repo

    async def create_contact(self, user_id: ObjectId, payload: ContactCreate) -> dict:
        doc = await self.contact_repo.create(user_id, payload.model_dump())
        org_suffix = f" ({doc['organization']})" if doc.get("organization") else ""
        await self.activity_repo.create(
            user_id=user_id,
            activity_type="contact_created",
            description=f"Created contact {doc['name']}{org_suffix}",
            contact_id=doc["_id"],
        )
        return serialize_contact(doc)

    async def get_contact(self, user_id: ObjectId, contact_id_str: str) -> dict:
        try:
            contact_id = parse_object_id(contact_id_str, "contact_id")
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc
        doc = await self.contact_repo.get_by_id(user_id, contact_id)
        if not doc:
            raise NotFoundError("Contact not found.")
        return serialize_contact(doc)

    async def list_contacts(
        self,
        user_id: ObjectId,
        query: str | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[dict], int]:
        docs, total = await self.contact_repo.list_by_user(
            user_id=user_id,
            query=query,
            page=page,
            limit=limit,
        )
        return [serialize_contact(doc) for doc in docs], total

    async def update_contact(self, user_id: ObjectId, contact_id_str: str, payload: ContactUpdate) -> dict:
        try:
            contact_id = parse_object_id(contact_id_str, "contact_id")
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        updates = payload.model_dump(exclude_unset=True)
        doc = await self.contact_repo.update(user_id, contact_id, updates)
        if not doc:
            raise NotFoundError("Contact not found.")

        await self.activity_repo.create(
            user_id=user_id,
            activity_type="contact_updated",
            description=f"Updated contact {doc['name']}",
            contact_id=doc["_id"],
        )
        return serialize_contact(doc)

    async def resolve_or_create_contact(
        self,
        user_id: ObjectId,
        contact_id_str: str | None,
        contact_input: ContactCreate | None,
    ) -> dict:
        """Resolve an existing contact by ID/name or create a new contact record."""
        if contact_id_str:
            try:
                contact_id = parse_object_id(contact_id_str, "contact_id")
            except ValueError as exc:
                raise BadRequestError(str(exc)) from exc
            existing = await self.contact_repo.get_by_id(user_id, contact_id)
            if not existing:
                raise NotFoundError("Referenced contact not found.")
            if contact_input is not None:
                # Apply any user edits from the review popup to the matched contact
                candidate_updates = {
                    k: v
                    for k, v in contact_input.model_dump().items()
                    if v is not None and v != existing.get(k)
                }
                if candidate_updates:
                    updated = await self.contact_repo.update(user_id, contact_id, candidate_updates)
                    if updated:
                        await self.activity_repo.create(
                            user_id=user_id,
                            activity_type="contact_updated",
                            description=f"Updated contact {updated['name']}",
                            contact_id=updated["_id"],
                        )
                        return updated
            return existing

        if contact_input is None:
            raise BadRequestError("Contact details are required when contact_id is omitted.")

        matched = await self.contact_repo.find_match(
            user_id=user_id,
            name=contact_input.name,
            organization=contact_input.organization,
        )
        if matched:
            return matched

        created = await self.contact_repo.create(user_id, contact_input.model_dump())
        org_suffix = f" ({created['organization']})" if created.get("organization") else ""
        await self.activity_repo.create(
            user_id=user_id,
            activity_type="contact_created",
            description=f"Created contact {created['name']}{org_suffix}",
            contact_id=created["_id"],
        )
        return created
