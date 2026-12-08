"""Tests for settings validation, persistence, and recovery."""

import json
from pathlib import Path

import pytest

from tdmanager.core.settings import (
    AppSettings,
    SettingsStore,
    SettingsValidationError,
)


def test_load_creates_default_settings(tmp_path: Path) -> None:
    """Create a valid versioned settings file when no settings exist."""
    path = tmp_path / "settings.json"

    settings = SettingsStore(path).load()

    assert settings == AppSettings()
    assert json.loads(path.read_text(encoding="utf-8"))["schema_version"] == 5


def test_schema_one_settings_migrate_to_system_theme(tmp_path: Path) -> None:
    """Preserve existing preferences while adding the system theme default."""
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "language": "uk",
                "telegram_executable_path": r"C:\Telegram\Telegram.exe",
                "profile_storage_path": None,
            }
        ),
        encoding="utf-8",
    )

    settings = SettingsStore(path).load()

    assert settings.language == "uk"
    assert settings.theme_mode == "system"
    assert settings.telegram_executable_path == r"C:\Telegram\Telegram.exe"
    assert settings.timezone_name == "system"
    assert settings.schema_version == 5


def test_settings_round_trip(tmp_path: Path) -> None:
    """Persist supported preferences and restore them on the next load."""
    store = SettingsStore(tmp_path / "settings.json")
    expected = AppSettings(
        language="uk",
        theme_mode="dark",
        telegram_executable_path=r"C:\Telegram\Telegram.exe",
        profile_storage_path=r"C:\Telegram Multiaccounts\profiles",
        timezone_name="Europe/Kyiv",
        default_proxy_id=12,
        telegram_desktop_proxy_enabled=False,
    )

    store.save(expected)

    assert store.load() == expected
