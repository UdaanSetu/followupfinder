"""Unit tests for natural-language date expression resolution."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.services.date_resolver import resolve_date_expression


def test_resolve_relative_dates() -> None:
    ref = datetime(2026, 10, 3, 9, 0, tzinfo=timezone.utc)  # Saturday

    tomorrow = resolve_date_expression("tomorrow", reference_date=ref)
    assert tomorrow == datetime(2026, 10, 4, 10, 0, tzinfo=timezone.utc)

    kal_time = resolve_date_expression("kal 5 बजे", reference_date=ref)
    assert kal_time == datetime(2026, 10, 4, 5, 0, tzinfo=timezone.utc)

    kal_pm = resolve_date_expression("tomorrow 4:30 pm", reference_date=ref)
    assert kal_pm == datetime(2026, 10, 4, 16, 30, tzinfo=timezone.utc)

    next_week = resolve_date_expression("next week", reference_date=ref)
    assert next_week == datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc)


def test_resolve_calendar_dates_and_weekdays() -> None:
    ref = datetime(2026, 10, 3, 9, 0, tzinfo=timezone.utc)  # Saturday

    oct5 = resolve_date_expression("5 October", reference_date=ref)
    assert oct5 == datetime(2026, 10, 5, 10, 0, tzinfo=timezone.utc)

    iso = resolve_date_expression("2026-10-12 11:15 am", reference_date=ref)
    assert iso == datetime(2026, 10, 12, 11, 15, tzinfo=timezone.utc)

    monday = resolve_date_expression("Monday", reference_date=ref)
    assert monday == datetime(2026, 10, 5, 10, 0, tzinfo=timezone.utc)


def test_resolve_unknown_or_empty_returns_none() -> None:
    assert resolve_date_expression(None) is None
    assert resolve_date_expression("") is None
    assert resolve_date_expression("whenever convenient") is None


def test_resolve_timezone_aware_ist_and_midnight_crossing() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))
    # 01:00 AM IST on Oct 4 corresponds to 19:30 UTC on Oct 3 (cross-day midnight boundary)
    ref_ist = datetime(2026, 10, 4, 1, 0, tzinfo=ist)
    ref_naive_utc = datetime(2026, 10, 3, 19, 30)  # naive defaults to UTC

    # In IST, "kal 5 बजे" resolves relative to Oct 4 -> Oct 5 05:00 IST == Oct 4 23:30 UTC
    ist_kal = resolve_date_expression("kal 5 बजे", reference_date=ref_ist)
    assert ist_kal == datetime(2026, 10, 4, 23, 30, tzinfo=timezone.utc)

    # Naive UTC at the exact same instant resolves relative to Oct 3 -> Oct 4 05:00 UTC
    utc_kal = resolve_date_expression("kal 5 बजे", reference_date=ref_naive_utc)
    assert utc_kal == datetime(2026, 10, 4, 5, 0, tzinfo=timezone.utc)

    # "tonight" defaults to 20:00 in client local zone before UTC normalization
    ist_tonight = resolve_date_expression("tonight", reference_date=ref_ist)
    assert ist_tonight == datetime(2026, 10, 4, 14, 30, tzinfo=timezone.utc)


def test_resolve_non_ist_offset_and_unsupported_formats() -> None:
    est = timezone(timedelta(hours=-5))
    ref_est = datetime(2026, 10, 3, 21, 0, tzinfo=est)  # Oct 4 02:00 UTC

    # "today 9 am" uses EST calendar date Oct 3 -> Oct 3 14:00 UTC
    today_est = resolve_date_expression("today 9 am", reference_date=ref_est)
    assert today_est == datetime(2026, 10, 3, 14, 0, tzinfo=timezone.utc)

    # Supported Devanagari relative phrase resolves safely
    next_week_dev = resolve_date_expression("अगले हफ्ते", reference_date=datetime(2026, 10, 3, 9, 0, tzinfo=timezone.utc))
    assert next_week_dev == datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc)

    # Unsupported / ambiguous formats must return None for safe human review
    ref_utc = datetime(2026, 10, 3, 9, 0, tzinfo=timezone.utc)
    assert resolve_date_expression("15/09", reference_date=ref_utc) is None
    assert resolve_date_expression("agle hafte", reference_date=ref_utc) is None
    assert resolve_date_expression("सोमवार", reference_date=ref_utc) is None
    assert resolve_date_expression("2026-02-30", reference_date=ref_utc) is None

