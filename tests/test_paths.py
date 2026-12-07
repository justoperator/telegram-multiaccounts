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
