"""Lightweight async in-memory MongoDB double for backend API and repository tests."""

from __future__ import annotations

import re
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError


def _get_nested(doc: dict[str, Any], dotted_key: str) -> Any:
    current: Any = doc
    for part in dotted_key.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def _set_nested(doc: dict[str, Any], dotted_key: str, value: Any) -> None:
    parts = dotted_key.split(".")
    current = doc
    for part in parts[:-1]:
        if part not in current or not isinstance(current[part], dict):
            current[part] = {}
        current = current[part]
    current[parts[-1]] = value


def _normalize_dt(value: Any) -> Any:
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _matches_filter(doc: dict[str, Any], filters: dict[str, Any]) -> bool:
    for key, condition in filters.items():
        if key == "$or":
            if not any(_matches_filter(doc, sub) for sub in condition):
                return False
            continue
        if key == "$and":
            if not all(_matches_filter(doc, sub) for sub in condition):
                return False
            continue

        value = _get_nested(doc, key)
        if isinstance(condition, dict):
            if "$regex" in condition:
                flags = re.IGNORECASE if "i" in condition.get("$options", "") else 0
                if not isinstance(value, str) or re.search(condition["$regex"], value, flags) is None:
                    return False
            if "$in" in condition:
                if value not in condition["$in"]:
                    return False
            if "$ne" in condition:
                if value == condition["$ne"]:
                    return False
            if "$lt" in condition:
                if value is None or _normalize_dt(value) >= _normalize_dt(condition["$lt"]):
                    return False
            if "$lte" in condition:
                if value is None or _normalize_dt(value) > _normalize_dt(condition["$lte"]):
                    return False
            if "$gte" in condition:
                if value is None or _normalize_dt(value) < _normalize_dt(condition["$gte"]):
                    return False
        else:
            if value != condition:
                return False
    return True


class _InsertOneResult:
    def __init__(self, inserted_id: ObjectId) -> None:
        self.inserted_id = inserted_id


class InMemoryAsyncCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs
        self._skip = 0
        self._limit: int | None = None

    def sort(self, key_or_list: str | list[tuple[str, int]], direction: int = 1) -> "InMemoryAsyncCursor":
        if isinstance(key_or_list, str):
            specs = [(key_or_list, direction)]
        else:
            specs = list(key_or_list)

        def _sort_key(doc: dict[str, Any], field: str, desc: bool):
            val = _get_nested(doc, field)
            if val is None:
                return (1, "")
            val = _normalize_dt(val)
            if isinstance(val, datetime):
                ts = val.timestamp()
                return (0, -ts if desc else ts)
            if isinstance(val, (int, float)):
                return (0, -val if desc else val)
            return (0, str(val).casefold())

        # Apply reverse order for stable multi-key sorting
        for field, order in reversed(specs):
            desc = order < 0
            self._docs.sort(key=lambda d, f=field, ds=desc: _sort_key(d, f, ds))
        return self

    def skip(self, count: int) -> "InMemoryAsyncCursor":
        self._skip = count
        return self

    def limit(self, count: int) -> "InMemoryAsyncCursor":
        self._limit = count
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        sliced = self._docs[self._skip :]
        cap = self._limit if self._limit is not None else length
        if cap is not None:
            sliced = sliced[:cap]
        return [deepcopy(d) for d in sliced]


class InMemoryAsyncCollection:
    def __init__(self, name: str) -> None:
        self.name = name
        self._docs: list[dict[str, Any]] = []

    async def insert_one(self, doc: dict[str, Any]) -> _InsertOneResult:
        if self.name == "users":
            email = doc.get("email")
            if any(d.get("email") == email for d in self._docs):
                raise DuplicateKeyError("Duplicate email")
        stored = deepcopy(doc)
        stored.setdefault("_id", ObjectId())
        self._docs.append(stored)
        return _InsertOneResult(stored["_id"])

    async def find_one(self, filters: dict[str, Any]) -> dict[str, Any] | None:
        for doc in self._docs:
            if _matches_filter(doc, filters):
                return deepcopy(doc)
        return None

    def find(self, filters: dict[str, Any]) -> InMemoryAsyncCursor:
        matched = [deepcopy(doc) for doc in self._docs if _matches_filter(doc, filters)]
        return InMemoryAsyncCursor(matched)

    async def count_documents(self, filters: dict[str, Any]) -> int:
        return sum(1 for doc in self._docs if _matches_filter(doc, filters))

    async def find_one_and_update(
        self,
        filters: dict[str, Any],
        update: dict[str, Any],
        return_document: bool = True,
    ) -> dict[str, Any] | None:
        for doc in self._docs:
            if _matches_filter(doc, filters):
                for key, value in update.get("$set", {}).items():
                    _set_nested(doc, key, deepcopy(value))
                return deepcopy(doc)
        return None

    async def aggregate(self, pipeline: list[dict[str, Any]]) -> InMemoryAsyncCursor:
        docs = [deepcopy(d) for d in self._docs]
        for stage in pipeline:
            if "$match" in stage:
                docs = [d for d in docs if _matches_filter(d, stage["$match"])]
            elif "$group" in stage:
                if not docs:
                    return InMemoryAsyncCursor([])
                summary = {
                    "_id": None,
                    "total_followups": len(docs),
                    "pending_count": sum(1 for d in docs if _get_nested(d, "followup.status") == "pending"),
                    "completed_count": sum(1 for d in docs if _get_nested(d, "followup.status") == "completed"),
                    "cancelled_count": sum(1 for d in docs if _get_nested(d, "followup.status") == "cancelled"),
                    "overdue_count": 0,
                    "due_today_count": 0,
                    "total_pipeline_amount": sum(float(_get_nested(d, "event.amount") or 0) for d in docs),
                    "pending_amount": sum(
                        float(_get_nested(d, "event.amount") or 0)
                        for d in docs
                        if _get_nested(d, "followup.status") == "pending"
                    ),
                }
                # Extract start_of_today / end_of_today bounds from the $group stage expression
                overdue_conds = stage["$group"]["overdue_count"]["$sum"]["$cond"][0]["$and"]
                start_of_today = _normalize_dt(overdue_conds[2]["$lt"][1])
                today_conds = stage["$group"]["due_today_count"]["$sum"]["$cond"][0]["$and"]
                end_of_today = _normalize_dt(today_conds[3]["$lte"][1])

                for d in docs:
                    if _get_nested(d, "followup.status") != "pending":
                        continue
                    sched = _normalize_dt(_get_nested(d, "followup.scheduled_at"))
                    if sched is None:
                        continue
                    if sched < start_of_today:
                        summary["overdue_count"] += 1
                    elif sched <= end_of_today:
                        summary["due_today_count"] += 1
                docs = [summary]
        return InMemoryAsyncCursor(docs)


class InMemoryAsyncDatabase:
    def __init__(self) -> None:
        self._collections: dict[str, InMemoryAsyncCollection] = {}

    def __getitem__(self, name: str) -> InMemoryAsyncCollection:
        if name not in self._collections:
            self._collections[name] = InMemoryAsyncCollection(name)
        return self._collections[name]
