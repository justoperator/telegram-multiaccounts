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


@pytest.mark.parametrize(
    "contents",
    [
        "{not valid json",
        '{"schema_version": 7, "language": "en"}',
        '{"schema_version": 1, "language": "fr"}',
        "[]",
    ],
)
def test_invalid_settings_are_backed_up_and_replaced_with_defaults(
    tmp_path: Path,
    contents: str,
) -> None:
    """Preserve malformed or unsupported settings before recovering."""
    path = tmp_path / "settings.json"
    path.write_text(contents, encoding="utf-8")

    settings = SettingsStore(path).load()

    backups = list(tmp_path.glob("settings.json.corrupt-*"))
    assert settings == AppSettings()
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == contents
    assert json.loads(path.read_text(encoding="utf-8"))["language"] == "en"


def test_save_rejects_unsupported_language(tmp_path: Path) -> None:
    """Reject invalid values instead of writing unusable preferences."""
    store = SettingsStore(tmp_path / "settings.json")

    with pytest.raises(SettingsValidationError):
        store.save(AppSettings(language="fr"))


def test_save_rejects_unsupported_theme_mode(tmp_path: Path) -> None:
    """Reject invalid appearance preferences instead of persisting them."""
    store = SettingsStore(tmp_path / "settings.json")

    with pytest.raises(SettingsValidationError):
        store.save(AppSettings(theme_mode="purple"))


def test_schema_two_settings_default_to_the_system_time_zone(
    tmp_path: Path,
) -> None:
    """Preserve schema-two preferences while adding the new time-zone default."""
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "language": "uk",
                "theme_mode": "dark",
                "telegram_executable_path": None,
                "profile_storage_path": None,
            }
        ),
        encoding="utf-8",
    )

    settings = SettingsStore(path).load()

    assert settings.timezone_name == "system"
    assert settings.schema_version == 5


def test_schema_three_settings_default_to_no_application_proxy(
    tmp_path: Path,
) -> None:
    """Keep existing settings direct until the user selects a default proxy."""
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "language": "uk",
                "theme_mode": "dark",
                "telegram_executable_path": None,
                "profile_storage_path": None,
                "timezone_name": "Europe/Kyiv",
            }
        ),
        encoding="utf-8",
    )

    settings = SettingsStore(path).load()

    assert settings.default_proxy_id is None
    assert settings.schema_version == 5


def test_schema_four_settings_enable_desktop_proxy_by_default(
    tmp_path: Path,
) -> None:
    """Keep the existing Desktop proxy behavior when migrating schema four."""
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 4,
                "language": "en",
                "theme_mode": "system",
                "timezone_name": "system",
                "default_proxy_id": 7,
            }
        ),
        encoding="utf-8",
    )

    settings = SettingsStore(path).load()

    assert settings.default_proxy_id == 7
    assert settings.telegram_desktop_proxy_enabled is True
    assert settings.schema_version == 5


def test_save_rejects_unknown_time_zone(tmp_path: Path) -> None:
    """Reject invalid IANA zones rather than persisting broken preferences."""
    store = SettingsStore(tmp_path / "settings.json")

    with pytest.raises(SettingsValidationError):
        store.save(AppSettings(timezone_name="Mars/Olympus_Mons"))


@pytest.mark.parametrize("proxy_id", [0, -1, True, "2"])
def test_save_rejects_invalid_default_proxy_id(
    tmp_path: Path,
    proxy_id: object,
) -> None:
    """Reject malformed proxy references instead of persisting them."""
    with pytest.raises(SettingsValidationError):
        AppSettings.from_mapping({"schema_version": 4, "default_proxy_id": proxy_id})


@pytest.mark.parametrize("enabled", [0, 1, None, "false"])
def test_save_rejects_invalid_desktop_proxy_toggle(enabled: object) -> None:
    """Reject non-boolean values for the Telegram Desktop proxy preference."""
    with pytest.raises(SettingsValidationError):
        AppSettings.from_mapping(
            {
                "schema_version": 5,
                "telegram_desktop_proxy_enabled": enabled,
            }
        )


def test_invalid_utf8_settings_are_backed_up(tmp_path: Path) -> None:
    """Recover settings files that cannot be decoded as UTF-8."""
    path = tmp_path / "settings.json"
    path.write_bytes(b"\xff")

    settings = SettingsStore(path).load()

    backups = list(tmp_path.glob("settings.json.corrupt-*"))
    assert settings == AppSettings()
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"\xff"
