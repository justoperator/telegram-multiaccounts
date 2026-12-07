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
