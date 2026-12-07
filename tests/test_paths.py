"""Tests for application-owned paths."""

from pathlib import Path

import pytest

from tdmanager.core.paths import AppPaths


def test_app_paths_use_new_branded_directory_for_new_users(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """New users get a branded data directory."""
    monkeypatch.setattr(
        "tdmanager.core.paths.user_data_path",
        lambda app_name, **_: tmp_path / app_name,
    )

    paths = AppPaths.for_user()

    assert paths.data_directory == tmp_path / "Telegram Multiaccounts"


def test_app_paths_keep_existing_legacy_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Prefer existing data even if a new branded folder already exists."""
    legacy_directory = tmp_path / "TDataManager"
    legacy_directory.mkdir()
    (tmp_path / "Telegram Multiaccounts").mkdir()
    monkeypatch.setattr(
        "tdmanager.core.paths.user_data_path",
        lambda app_name, **_: tmp_path / app_name,
    )

    paths = AppPaths.for_user()

    assert paths.data_directory == legacy_directory


def test_app_paths_are_rooted_in_the_configured_user_data_directory(
    tmp_path: Path,
) -> None:
    """Keep settings and the database in the same application data folder."""
    paths = AppPaths(tmp_path / "Telegram Multiaccounts")

    app_directory = tmp_path / "Telegram Multiaccounts"
    assert paths.settings_file == app_directory / "settings.json"
    assert paths.database_file == app_directory / "database.sqlite"
    assert paths.profiles_directory == app_directory / "profiles"

    paths.ensure_data_directory()
    assert paths.data_directory.is_dir()
