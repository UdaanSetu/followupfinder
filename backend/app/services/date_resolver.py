"""Deterministic relative and calendar date expression resolver."""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta, timezone

_WEEKDAYS = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
}

_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_MONTH_NAMES_PATTERN = "|".join(_MONTHS.keys())
_TIME_RE = re.compile(
    r"(?:^|(?<=\s))(\d{1,2})(?::(\d{2}))?\s*(am|pm|बजे|baje)(?=$|[\s.,])",
    re.IGNORECASE,
)
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_DAY_MONTH_RE = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_NAMES_PATTERN})(?:\s+(\d{{4}}))?\b",
    re.IGNORECASE,
)
_MONTH_DAY_RE = re.compile(
    rf"\b({_MONTH_NAMES_PATTERN})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b",
    re.IGNORECASE,
)


def _extract_time(text: str, default_hour: int = 10) -> time:
    """Extract an explicit clock time from text, falling back to 10:00."""
    stripped = _ISO_DATE_RE.sub("", text)
    stripped = _DAY_MONTH_RE.sub("", stripped)
    stripped = _MONTH_DAY_RE.sub("", stripped)

    for match in _TIME_RE.finditer(stripped):
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        meridiem = (match.group(3) or "").lower()
        if meridiem == "pm" and hour < 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            return time(hour=hour, minute=minute)
    return time(hour=default_hour, minute=0)


def resolve_date_expression(
    expression: str | None,
    reference_date: datetime | None = None,
) -> datetime | None:
    """Resolve a natural-language date expression into a UTC datetime, or None if unknown."""
    if not expression or not expression.strip():
        return None

    ref = reference_date or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)

    raw = expression.strip()
    lowered = raw.casefold()
    target_time = _extract_time(raw)
    base_date = ref.date()

    # 1. Explicit ISO date (e.g. 2026-10-05)
    iso_match = _ISO_DATE_RE.search(lowered)
    if iso_match:
        year, month, day = map(int, iso_match.groups())
        try:
            dt = datetime(year, month, day, target_time.hour, target_time.minute, tzinfo=ref.tzinfo)
            return dt.astimezone(timezone.utc)
        except ValueError:
            return None

    # 2. Explicit Day + Month or Month + Day (e.g. "5 October" or "October 5")
    for pattern, is_day_first in ((_DAY_MONTH_RE, True), (_MONTH_DAY_RE, False)):
        m = pattern.search(lowered)
        if m:
            if is_day_first:
                day_str, month_str, year_str = m.groups()
            else:
                month_str, day_str, year_str = m.groups()
            month = _MONTHS.get(month_str.lower())
            if month:
                day = int(day_str)
                year = int(year_str) if year_str else base_date.year
                try:
                    candidate = datetime(year, month, day, target_time.hour, target_time.minute, tzinfo=ref.tzinfo)
                except ValueError:
                    return None
                if not year_str and candidate.date() < base_date:
                    candidate = candidate.replace(year=year + 1)
                return candidate.astimezone(timezone.utc)

    # 3. Relative keywords (English & Hindi/Hinglish supported by AI grounding)
    if "tonight" in lowered:
        tonight_time = target_time if target_time != time(10, 0) else time(20, 0)
        return datetime.combine(base_date, tonight_time, tzinfo=ref.tzinfo).astimezone(timezone.utc)

    if any(word in lowered for word in ("today", "aaj", "आज")):
        return datetime.combine(base_date, target_time, tzinfo=ref.tzinfo).astimezone(timezone.utc)

    if any(word in lowered for word in ("tomorrow", "kal", "कल")):
        return datetime.combine(base_date + timedelta(days=1), target_time, tzinfo=ref.tzinfo).astimezone(
            timezone.utc
        )

    if any(word in lowered for word in ("day after tomorrow", "parso", "परसों")):
        return datetime.combine(base_date + timedelta(days=2), target_time, tzinfo=ref.tzinfo).astimezone(
            timezone.utc
        )

    if "yesterday" in lowered:
        return datetime.combine(base_date - timedelta(days=1), target_time, tzinfo=ref.tzinfo).astimezone(
            timezone.utc
        )

    if "next week" in lowered or "अगले हफ्ते" in lowered:
        return datetime.combine(base_date + timedelta(days=7), target_time, tzinfo=ref.tzinfo).astimezone(
            timezone.utc
        )

    # 4. Weekday names (e.g. "next Tuesday", "Friday")
    for name, weekday_idx in _WEEKDAYS.items():
        if re.search(rf"\b{name}\b", lowered):
            days_ahead = (weekday_idx - base_date.weekday()) % 7
            if days_ahead == 0 or "next" in lowered:
                days_ahead = days_ahead + 7 if days_ahead == 0 else days_ahead
                if "next" in lowered and days_ahead < 7 and weekday_idx <= base_date.weekday():
                    pass
                elif "next" in lowered and days_ahead <= 7 and (weekday_idx - base_date.weekday()) > 0:
                    # "next Tuesday" when today is earlier in the week usually means next week's Tuesday or upcoming
                    days_ahead += 7
            return datetime.combine(
                base_date + timedelta(days=days_ahead), target_time, tzinfo=ref.tzinfo
            ).astimezone(timezone.utc)

    return None
