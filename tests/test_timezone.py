"""Tests for converting stored timestamps into user-selected time zones."""

from datetime import datetime, timezone

from tdmanager.core.timezone import format_datetime


def test_format_datetime_converts_utc_to_selected_zone_with_dst() -> None:
    """Apply the IANA offset appropriate to each timestamp's date."""
    winter = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
    summer = datetime(2026, 7, 15, 12, 0, tzinfo=timezone.utc)

    assert format_datetime(winter, "Europe/Kyiv") == "2026-01-15 14:00"
    assert format_datetime(summer, "Europe/Kyiv") == "2026-07-15 15:00"


def test_format_datetime_treats_sqlite_naive_timestamp_as_utc() -> None:
    """Convert timezone-naive SQLite values using the application's UTC policy."""
    stored_value = datetime(2026, 1, 15, 12, 0)

    assert format_datetime(stored_value, "Europe/Kyiv") == "2026-01-15 14:00"
