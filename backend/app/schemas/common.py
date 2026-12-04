"""Shared Pydantic schema types and pagination envelopes."""

from __future__ import annotations

import math
import re
from typing import Annotated, Generic, TypeVar

from pydantic import AfterValidator, BaseModel, Field

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def empty_str_to_none(value: object) -> object:
    """Convert blank strings from HTML form inputs into None."""
    if isinstance(value, str) and not value.strip():
        return None
    return value


def _validate_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise ValueError("Invalid email address format")
    return cleaned


NormalizedEmail = Annotated[str, AfterValidator(_validate_email)]

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = Field(ge=1)
    limit: int = Field(ge=1)
    pages: int = Field(ge=0)

    @classmethod
    def build(cls, items: list[T], total: int, page: int, limit: int) -> "PaginatedResponse[T]":
        pages = math.ceil(total / limit) if total > 0 else 0
        return cls(items=items, total=total, page=page, limit=limit, pages=pages)


class MessageResponse(BaseModel):
    message: str
