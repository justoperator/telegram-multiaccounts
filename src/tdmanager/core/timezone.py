"""Time-zone validation and display formatting."""

from datetime import datetime, timezone
from functools import lru_cache
from zoneinfo import (
    ZoneInfo,
    ZoneInfoNotFoundError,
    available_timezones,
)

SYSTEM_TIMEZONE = "system"


@lru_cache(maxsize=1)
def get_available_timezones() -> tuple[str, ...]:
    """Return sorted IANA time-zone names available to the application."""
    return tuple(sorted(available_timezones()))


def is_valid_timezone(timezone_name: str) -> bool:
    """Check whether a setting is the system zone or a valid IANA zone."""
    if timezone_name == SYSTEM_TIMEZONE:
        return True
    try:
        ZoneInfo(timezone_name)
    except (ValueError, ZoneInfoNotFoundError):
        return False
    return True


def format_datetime(
    value: datetime | None,
    timezone_name: str = SYSTEM_TIMEZONE,
) -> str | None:
    """Format a stored UTC timestamp in the system or selected time zone."""
    if value is None:
        return None
    utc_value = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    local_value = (
        utc_value.astimezone()
        if timezone_name == SYSTEM_TIMEZONE
        else utc_value.astimezone(ZoneInfo(timezone_name))
    )
    return local_value.strftime("%Y-%m-%d %H:%M")
