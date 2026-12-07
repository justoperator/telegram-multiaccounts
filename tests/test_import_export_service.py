"""Tests for archive safety and running-profile safeguards."""

import asyncio
import zipfile
from pathlib import Path
from stat import S_IFLNK
from types import SimpleNamespace

import pytest

from tdmanager.database.engine import Database
from tdmanager.database.repositories import (
    AccountRepository,
    ProfileRepository,
)
from tdmanager.services.import_export_service import ImportExportService


def create_service(
    tmp_path: Path,
    is_running=lambda _profile_id: False,
) -> ImportExportService:
    """Create an isolated import/export service using temporary repositories."""
    database = Database(tmp_path / "database.sqlite")
    return ImportExportService(
        ProfileRepository(database),
        AccountRepository(database),
        tmp_path / "profiles",
        is_running,
    )


def test_archive_extraction_rejects_parent_path_traversal(tmp_path: Path) -> None:
    """Reject ZIP entries that would escape the staging directory."""
    archive_path = tmp_path / "malicious.zip"
    destination = tmp_path / "staging"
    destination.mkdir()
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("../outside.txt", "not extracted")

    with pytest.raises(ValueError, match="Unsafe path"):
        create_service(tmp_path)._extract_zip_safe(
            str(archive_path),
            str(destination),
        )

    assert not (tmp_path / "outside.txt").exists()


def test_archive_extraction_rejects_symbolic_links(tmp_path: Path) -> None:
    """Reject ZIP entries that could redirect extraction outside the archive."""
    archive_path = tmp_path / "symlink.zip"
    destination = tmp_path / "staging"
    destination.mkdir()
    link = zipfile.ZipInfo("profile-link")
    link.create_system = 3
    link.external_attr = (S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr(link, "../outside.txt")

    with pytest.raises(ValueError, match="Symbolic links"):
        create_service(tmp_path)._extract_zip_safe(
            str(archive_path),
            str(destination),
        )

    assert not (tmp_path / "outside.txt").exists()


def test_generated_profile_path_stays_inside_storage_and_is_unique(
    tmp_path: Path,
) -> None:
    """Treat display names as labels rather than filesystem paths."""
    service = create_service(tmp_path)
    target = tmp_path / "profiles"
    target.mkdir()

    first = service._unique_profile_path(target, "../../Sensitive name")
    first.mkdir()
    second = service._unique_profile_path(target, "../../Sensitive name")

    assert first.parent == target
    assert second.parent == target
    assert second != first


def test_file_changes_are_refused_while_profile_is_running(tmp_path: Path) -> None:
    """Do not perform session file operations while Telegram owns a profile."""
    service = create_service(tmp_path, lambda profile_id: profile_id == 7)

    with pytest.raises(RuntimeError, match="Close Telegram Desktop"):
        service._ensure_stopped([7])

    service._ensure_stopped([8])


def test_merge_refuses_more_than_three_unique_accounts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject oversized merges before creating or registering output."""
    database = Database(tmp_path / "database.sqlite")
    profile_repository = ProfileRepository(database)
    account_repository = AccountRepository(database)
    first = profile_repository.add_profile("First", str(tmp_path / "first"))
    second = profile_repository.add_profile("Second", str(tmp_path / "second"))
    desktops = {
        str(tmp_path / "first" / "tdata"): SimpleNamespace(
            isLoaded=lambda: True,
            accounts=[SimpleNamespace(UserId=1), SimpleNamespace(UserId=2)],
        ),
        str(tmp_path / "second" / "tdata"): SimpleNamespace(
            isLoaded=lambda: True,
            accounts=[SimpleNamespace(UserId=3), SimpleNamespace(UserId=4)],
        ),
    }
    service = ImportExportService(
        profile_repository,
        account_repository,
        tmp_path / "profiles",
    )
    monkeypatch.setattr(
        "tdmanager.services.import_export_service.TDesktop",
        lambda path: desktops[path],
    )
    monkeypatch.setattr(
        service,
        "_publish_profile",
        lambda *_args: pytest.fail("oversized merge must not be published"),
    )

    with pytest.raises(ValueError, match="more than 3 accounts"):
        asyncio.run(service.merge_profiles([first.id, second.id], "Too many"))

    database.engine.dispose()
