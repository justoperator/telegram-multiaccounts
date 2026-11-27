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

    @classmethod
    def from_mapping(cls, value: Any) -> "AppSettings":
        """Validate a decoded JSON object and construct application settings.

        Older supported schema versions are accepted and returned using the
        current schema version.

        Args:
            value: Decoded JSON value expected to be a settings object.

        Returns:
            An immutable settings instance with validated values.

        Raises:
            SettingsValidationError: If the value or any supported setting is
                invalid.
        """
        if not isinstance(value, dict):
            raise SettingsValidationError("Settings must be a JSON object.")

        schema_version = value.get("schema_version", CURRENT_SCHEMA_VERSION)
        if type(schema_version) is not int or schema_version not in {1, 2, 3, 4, 5}:
            raise SettingsValidationError("Unsupported settings schema version.")

        language = value.get("language", "en")
        if not isinstance(language, str) or language not in SUPPORTED_LANGUAGES:
            raise SettingsValidationError("Language must be 'en' or 'uk'.")

        theme_mode = value.get("theme_mode", "system")
        if not isinstance(theme_mode, str) or theme_mode not in SUPPORTED_THEME_MODES:
            raise SettingsValidationError(
                "Theme mode must be 'system', 'light', or 'dark'."
            )

        executable_path = value.get("telegram_executable_path")
        storage_path = value.get("profile_storage_path")
        for field_name, field_value in (
            ("telegram_executable_path", executable_path),
            ("profile_storage_path", storage_path),
        ):
            if field_value is not None and (
                not isinstance(field_value, str) or not field_value.strip()
            ):
                raise SettingsValidationError(
                    f"{field_name} must be a non-empty path or null."
                )

        timezone_name = value.get("timezone_name", SYSTEM_TIMEZONE)
        if not isinstance(timezone_name, str) or not is_valid_timezone(timezone_name):
            raise SettingsValidationError(
                "Time zone must be 'system' or a valid IANA time-zone name."
            )

        default_proxy_id = value.get("default_proxy_id")
        if default_proxy_id is not None and (
            type(default_proxy_id) is not int or default_proxy_id <= 0
        ):
            raise SettingsValidationError(
                "The default proxy ID must be a positive integer or null."
            )

        telegram_desktop_proxy_enabled = value.get(
            "telegram_desktop_proxy_enabled",
            True,
        )
        if type(telegram_desktop_proxy_enabled) is not bool:
            raise SettingsValidationError(
                "Telegram Desktop proxy enabled must be a boolean."
            )

        return cls(
            language=language,
            theme_mode=theme_mode,
            telegram_executable_path=executable_path,
            profile_storage_path=storage_path,
            timezone_name=timezone_name,
            default_proxy_id=default_proxy_id,
            telegram_desktop_proxy_enabled=telegram_desktop_proxy_enabled,
            schema_version=CURRENT_SCHEMA_VERSION,
        )


class SettingsStore:
    """Load and atomically persist settings in one JSON file.

    Invalid settings files are renamed to a timestamped backup before defaults
    are written, preserving the original data for later inspection.
    """

    def __init__(self, path: Path) -> None:
        """Create a settings store for the given JSON file.

        Args:
            path: File path used for loading, saving, and invalid-file backups.
        """
        self.path = path
