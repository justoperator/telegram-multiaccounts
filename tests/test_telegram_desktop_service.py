"""Tests for profile registration and Telegram Desktop process launching."""

from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
import socks

from tdmanager.core.telegram_paths import detect_telegram_executable
from tdmanager.database.engine import Database
from tdmanager.database.repositories import ProfileRepository
from tdmanager.services import telegram_desktop
from tdmanager.services.telegram_desktop import TelegramDesktopService


def create_service(
    tmp_path: Path, executable: Path | None = None
) -> TelegramDesktopService:
    """Create an isolated profile service backed by a temporary database."""
    database = Database(tmp_path / "database.sqlite")
    return TelegramDesktopService(
        ProfileRepository(database),
        str(executable) if executable is not None else None,
    )


def test_registering_profile_stores_its_parent_without_copying_files(
    tmp_path: Path,
) -> None:
    """Register a synthetic tdata directory as a path reference only."""
    work_directory = tmp_path / "telegram-profile"
    tdata_directory = work_directory / "tdata"
    tdata_directory.mkdir(parents=True)
    (tdata_directory / "key_data").write_bytes(b"synthetic test marker")
    service = create_service(tmp_path)

    profile = service.register_profile(str(tdata_directory), "Personal")

    assert profile.display_name == "Personal"
    assert profile.storage_path == str(work_directory.resolve())
    assert (tdata_directory / "key_data").read_bytes() == b"synthetic test marker"
    assert len(service.list_profiles()) == 1


def test_registration_rejects_directories_without_tdata(tmp_path: Path) -> None:
    """Do not register an arbitrary folder as a Telegram profile."""
    selected = tmp_path / "not-a-profile"
    selected.mkdir()
    service = create_service(tmp_path)

    with pytest.raises(ValueError, match="not a Telegram profile"):
        service.register_profile(str(selected))
# FIXME: verify edge cases
# DEBUG: temporary check
