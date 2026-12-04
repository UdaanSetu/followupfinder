"""Unit tests for natural-language date expression resolution."""

from __future__ import annotations

from datetime import datetime, timezone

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
