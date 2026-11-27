"""Validated, versioned application settings persistence."""

import json
import logging
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tdmanager.core.timezone import SYSTEM_TIMEZONE, is_valid_timezone

LOGGER = logging.getLogger(__name__)
CURRENT_SCHEMA_VERSION = 5
SUPPORTED_LANGUAGES = frozenset({"en", "uk"})
SUPPORTED_THEME_MODES = frozenset({"system", "light", "dark"})


class SettingsValidationError(ValueError):
    """Raised when persisted settings do not match the supported schema."""


@dataclass(frozen=True)
class AppSettings:
    """Validated user preferences persisted by the application.

    The settings include interface preferences, Telegram Desktop paths, proxy
    selection, and the schema version used to validate the JSON representation.
    """

    language: str = "en"
    theme_mode: str = "system"
    telegram_executable_path: str | None = None
    profile_storage_path: str | None = None
    timezone_name: str = SYSTEM_TIMEZONE
    default_proxy_id: int | None = None
    telegram_desktop_proxy_enabled: bool = True
    schema_version: int = CURRENT_SCHEMA_VERSION
