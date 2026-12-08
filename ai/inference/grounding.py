"""Ground model output in evidence from the user's original text."""

from __future__ import annotations

import re
import unicodedata
from copy import deepcopy
from typing import Any

EVENT_TYPES = (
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
)
_EVENT_TYPE_SET = frozenset(EVENT_TYPES)

STATUS_BY_TERMS = {
    "cancelled": ("cancel", "cancelled", "canceled"),
    "completed": ("completed", "complete", "done", "sent", "bhej diya", "ho gaya"),
    "pending": ("pending", "wait", "waiting", "baaki"),
    "planned": ("scheduled", "schedule", "planned", "plan", "tay"),
}

ACTION_TERMS = {
    "call": ("call", "phone", "फोन"),
    "message": ("message", "msg", "संदेश"),
    "email": ("email", "e-mail", "mail"),
}

_AMOUNT_MULTIPLIERS = {
    "k": 1_000,
    "thousand": 1_000,
    "hazar": 1_000,
    "hazaar": 1_000,
    "हजार": 1_000,
    "हज़ार": 1_000,
    "l": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "लाख": 100_000,
    "cr": 10_000_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
    "करोड़": 10_000_000,
    "mn": 1_000_000,
    "million": 1_000_000,
}
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_AMOUNT_PATTERN = re.compile(
    r"(\d[\d,]*(?:\.\d+)?)\s*"
    r"(thousand|hazaar|hazar|हज़ार|हजार|lakhs|lakh|lacs|lac|crores|crore|cr|करोड़|million|mn|k|l)?\b",
    re.IGNORECASE,
)
_NON_MONETARY_PATTERNS = (
    re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b"),
    re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b"),
    re.compile(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm|बजे|baje)\b", re.IGNORECASE),
    re.compile(r"\+\d{1,3}[\s-]?\d[\d\s-]{5,13}\d"),
    re.compile(r"(?<![\d,.₹$])[6-9]\d{9}(?![\d,.])"),
    re.compile(
        r"\b\d+\s*(?:bhk)\b|\b\d+\s+(?:days?|weeks?|months?|years?|din|hafte|mahine|boxes?|pieces?|pcs|items?|units?)\b",
        re.IGNORECASE,
    ),
)
_PUNCT_SEPARATOR_RE = re.compile(r"[\s\-_./,;:!?\"'()]+")

DATE_PATTERN = re.compile(
    r"\b(?:today|tomorrow|yesterday|tonight|friday|monday|tuesday|wednesday|"
    r"thursday|saturday|sunday|kal|aaj|आज|कल|parso|परसों|अगले हफ्ते|next week)"
    r"(?:\s+(?:\d{1,2}(?::\d{2})?\s*(?:am|pm|बजे)?))?"
    r"(?:\s*बजे)?",
    re.IGNORECASE,
)


def _normalize_for_match(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return _PUNCT_SEPARATOR_RE.sub(" ", normalized).strip()


def _text_contains(text: str, value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    if value.casefold() in text.casefold():
        return True
    norm_val = _normalize_for_match(value)
    if len(norm_val) < 2:
        return False
    norm_text = _normalize_for_match(text)
    return f" {norm_val} " in f" {norm_text} "


def _extract_numeric_candidates(text: str) -> set[float]:
    normalized = unicodedata.normalize("NFKC", text).translate(_DEVANAGARI_DIGITS)
    for pattern in _NON_MONETARY_PATTERNS:
        normalized = pattern.sub(" ", normalized)
    candidates: set[float] = set()
    for match in _AMOUNT_PATTERN.finditer(normalized):
        raw_number = match.group(1).replace(",", "")
        try:
            value = float(raw_number)
        except ValueError:
            continue
        unit = (match.group(2) or "").casefold()
        multiplier = _AMOUNT_MULTIPLIERS.get(unit, 1)
        candidates.add(value * multiplier)
    return candidates


def _amount_in_text(text: str, candidate: Any) -> bool:
    if candidate is None or isinstance(candidate, bool) or not isinstance(candidate, (int, float)):
        return False
    candidates = _extract_numeric_candidates(text)
    return any(abs(item - float(candidate)) <= 1e-3 for item in candidates)


def _first_term(text: str, terms: tuple[str, ...]) -> bool:
    lowered = text.casefold()
    return any(term.casefold() in lowered for term in terms)


def _event_type(text: str, candidate: Any) -> str | None:
    if isinstance(candidate, str) and candidate.casefold() in _EVENT_TYPE_SET:
        return candidate.casefold()
    best_event: str | None = None
    best_pos = len(text) + 1
    for event_type in EVENT_TYPES:
        if event_type == "other":
            continue
        pattern = re.compile(rf"\b{re.escape(event_type)}(s)?\b", re.IGNORECASE)
        for match in pattern.finditer(text):
            # Ignore plural Title-Case company suffixes mid-sentence (e.g. "HomeEase Services").
            if match.group(1) and match.start() > 0 and match.group(0)[0].isupper():
                continue
            if match.start() < best_pos:
                best_pos = match.start()
                best_event = event_type
            break
    return best_event


def _status(text: str, candidate: Any) -> str | None:
    if isinstance(candidate, str) and candidate.casefold() in {"planned", "completed", "pending", "cancelled", "unknown"}:
        return candidate.casefold()
    for status, terms in STATUS_BY_TERMS.items():
        if _first_term(text, terms):
            return status
    return None


def _date_expression(text: str, candidate: Any) -> str | None:
    if _text_contains(text, candidate):
        return candidate.strip()
    match = DATE_PATTERN.search(text)
    if not match:
        return None
    end = match.end()
    remainder = text[end:].lstrip()
    for time_word in ("बजे", "baje"):
        if remainder.startswith(time_word):
            end += len(text[end:]) - len(remainder) + len(time_word)
            break
    return text[match.start() : end].strip()


def ground_result(text: str, result: dict[str, Any]) -> dict[str, Any]:
    """Remove values that have no textual evidence in the user input."""
    grounded = deepcopy(result)
    
    if not isinstance(grounded.get("contact"), dict):
        grounded["contact"] = {}
    if not isinstance(grounded.get("event"), dict):
        grounded["event"] = {}
    if not isinstance(grounded.get("followup"), dict):
        grounded["followup"] = {}

    contact = grounded["contact"]
    event = grounded["event"]
    followup = grounded["followup"]

    for field in ("name", "organization"):
        if not _text_contains(text, contact.get(field)):
            contact[field] = None

    event["type"] = _event_type(text, event.get("type"))
    if not _text_contains(text, event.get("description")):
        event["description"] = None
    if event.get("amount") is not None and not _amount_in_text(text, event.get("amount")):
        event["amount"] = None
    event["status"] = _status(text, event.get("status"))

    followup_required = bool(followup.get("required"))
    followup["required"] = followup_required
    followup["action"] = followup.get("action") if followup_required else None
    
    if not followup_required:
        followup["date_expression"] = None
    else:
        followup["date_expression"] = _date_expression(text, followup.get("date_expression"))
        
    return grounded
