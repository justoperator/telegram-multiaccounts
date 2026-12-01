"""Profile import, export, merge, and split service."""

import logging
import os
import re
import shutil
import tempfile
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path

from opentele2.api import API
from opentele2.td import TDesktop

from tdmanager.database.models import (
    PROFILE_SOURCE_TDATA,
    AccountRecord,
    ProfileRecord,
)
from tdmanager.database.repositories import AccountRepository, ProfileRepository

logger = logging.getLogger(__name__)

TDATA_KEY_FILES = ("key_data", "key_datas")
MAX_MERGED_ACCOUNTS = 3


class ImportExportService:
    """Import and export profiles with staged validation and guarded file access.

    Directory and ZIP imports are copied into managed storage without modifying
    the source. Operations that modify or archive profile files refuse to run
    while the application knows that Telegram Desktop has the profile open.
    """

    def __init__(
        self,
        profile_repo: ProfileRepository,
        account_repo: AccountRepository,
        storage_directory: Path | None = None,
        is_running: Callable[[int], bool] | None = None,
    ) -> None:
        """Create a profile file service with persistence and runtime guards.

        Args:
            profile_repo: Repository used to register and look up profiles.
            account_repo: Repository used to store extracted account identifiers.
            storage_directory: Default destination for imported/generated
                profiles, if already configured.
            is_running: Callback returning whether the app-launched profile
                process is running.
        """
        self._profile_repo = profile_repo
        self._account_repo = account_repo
        self._storage_directory = storage_directory
        self._is_running = is_running or (lambda _profile_id: False)

    def set_storage_directory(self, path: Path) -> None:
        """Set the destination for future imports and generated profiles.

        Args:
            path: Directory that will contain managed profile folders.
        """
        self._storage_directory = path.expanduser().resolve()

    def _ensure_stopped(self, profile_ids: Sequence[int]) -> None:
        """Refuse file operations while Telegram Desktop owns a profile."""
        if any(self._is_running(profile_id) for profile_id in profile_ids):
            raise RuntimeError(
                "Close Telegram Desktop for the selected session before changing files."
            )

    @staticmethod
    def _require_tdata_profiles(profiles: Sequence[ProfileRecord]) -> None:
        """Limit TData-only operations to profiles backed by TData files."""
        if any(profile.source_type != PROFILE_SOURCE_TDATA for profile in profiles):
            raise ValueError(
                "This operation is only available for Telegram Desktop TData profiles."
            )

    def _find_tdata_dir(self, root_path: str) -> str | None:
        """Find the tdata directory in a given path."""
        root = Path(root_path)

        direct_tdata = root / "tdata"
        if direct_tdata.is_dir():
            return str(direct_tdata)

        candidates = []
        for current_root, dirs, _ in os.walk(root):
            for directory in dirs:
                if directory.lower() == "tdata":
                    candidates.append(Path(current_root) / directory)

        if len(candidates) == 1:
            return str(candidates[0])

        if len(candidates) > 1:
            raise ValueError("Multiple TData folders found in archive")

        typical_files = {
            "key_data",
            "key_datas",
            "settings",
            "working",
            "map",
        }

        try:
            root_files = {
                item.name.lower() for item in root.iterdir() if item.is_file()
            }
        except OSError:
            return None

        if typical_files.intersection(root_files):
            return str(root)

        return None

    def _extract_zip_safe(self, zip_path: str, destination: str) -> None:
        """Safely extract a ZIP archive with path traversal protection."""
        if not os.path.isfile(zip_path):
            raise FileNotFoundError(f"ZIP file not found: {zip_path}")

        if not zipfile.is_zipfile(zip_path):
            raise ValueError(f"Invalid ZIP archive: {os.path.basename(zip_path)}")

        destination_path = Path(destination).resolve()

        with zipfile.ZipFile(zip_path, "r") as archive:
            bad_file = archive.testzip()
            if bad_file is not None:
                raise ValueError(f"Corrupted ZIP archive: {os.path.basename(zip_path)}")

            for member in archive.infolist():
                if (member.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError(
                        "Symbolic links are not allowed in profile archives."
                    )
                member_path = (destination_path / member.filename).resolve()

                if not (
                    str(member_path).startswith(str(destination_path) + os.sep)
                    or member_path == destination_path
                ):
                    raise ValueError(f"Unsafe path in ZIP archive: {member.filename}")

                archive.extract(member, destination_path)
