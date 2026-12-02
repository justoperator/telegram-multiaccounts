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

    def _archive_directory(self, source_dir: str, output_path: str) -> str:
        """Archive a directory to a ZIP file."""
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{output.name}.",
            suffix=".tmp",
            dir=output.parent,
        )
        os.close(descriptor)
        temporary = Path(temporary_name)
        try:
            with zipfile.ZipFile(
                temporary,
                "w",
                compression=zipfile.ZIP_DEFLATED,
            ) as archive:
                source = Path(source_dir)
                for file_path in source.rglob("*"):
                    if not file_path.is_file():
                        continue
                    archive.write(
                        file_path,
                        file_path.relative_to(source),
                    )
            os.replace(temporary, output)
        finally:
            temporary.unlink(missing_ok=True)

        return str(output)

    def _unique_profile_path(self, target: Path, display_name: str) -> Path:
        """Choose a safe, unused directory name under the configured storage."""
        base_name = re.sub(r"[^A-Za-z0-9._-]+", "_", display_name.strip()).strip(" ._")
        if not base_name or base_name.upper() in {
            "CON",
            "PRN",
            "AUX",
            "NUL",
            *(f"COM{index}" for index in range(1, 10)),
            *(f"LPT{index}" for index in range(1, 10)),
        }:
            base_name = "profile"
        candidate = target / base_name
        suffix = 1
        while candidate.exists():
            candidate = target / f"{base_name}_{suffix}"
            suffix += 1
        return candidate

    def _publish_profile(
        self,
        tdata_dir: Path,
        display_name: str,
        target_dir: str | None,
    ) -> ProfileRecord:
        """Stage, validate, and atomically register a managed profile copy."""
        if not display_name.strip():
            raise ValueError("A profile name is required.")
        if target_dir is not None:
            target = Path(target_dir).expanduser().resolve()
        elif self._storage_directory is not None:
            target = self._storage_directory
        else:
            raise ValueError("Set the profile storage directory in Settings.")
        target.mkdir(parents=True, exist_ok=True)

        with tempfile.TemporaryDirectory(
            prefix=".profile-stage-",
            dir=target,
        ) as temporary_dir:
            staged_profile = Path(temporary_dir) / "profile"
            staged_tdata = staged_profile / "tdata"
            staged_profile.mkdir()
            shutil.copytree(tdata_dir, staged_tdata)
            self._validate_tdata(str(staged_tdata))

            final_directory = self._unique_profile_path(target, display_name)
            os.replace(staged_profile, final_directory)
            profile: ProfileRecord | None = None
            try:
                profile = self._profile_repo.add_profile(
                    display_name.strip(), str(final_directory)
                )
                final_tdesktop = self._validate_tdata(str(final_directory / "tdata"))
                for td_account in final_tdesktop.accounts:
                    telegram_id = getattr(
                        td_account,
                        "UserId",
                        getattr(td_account, "id", None),
                    )
                    if not isinstance(telegram_id, int) or telegram_id <= 0:
                        raise ValueError("An account's Telegram ID could not be read.")
                    self._account_repo.upsert_account(
                        AccountRecord(
                            profile_id=profile.id,
                            telegram_id=telegram_id,
                            first_name=None,
                            last_name=None,
                            username=None,
                            phone_number=None,
                            avatar_path=None,
                            status="Unknown",
                        )
                    )
            except Exception:
                if profile is not None:
                    self._account_repo.delete_accounts_for_profile(profile.id)
                    self._profile_repo.remove_profile(profile.id)
                shutil.rmtree(final_directory, ignore_errors=False)
                raise
            if profile is None:
                raise RuntimeError("The profile could not be registered.")
        return profile

    def _load_tdesktop(self, tdata_dir: str) -> TDesktop:
        """Load and validate a TDesktop instance."""
        tdesktop = TDesktop(tdata_dir)
        if not tdesktop.isLoaded():
            raise ValueError(f"Failed to load Telegram Desktop TData: {tdata_dir}")
        if not tdesktop.accounts:
            raise ValueError(f"No Telegram accounts found in TData: {tdata_dir}")
        return tdesktop

    def _validate_tdata(
        self,
        tdata_dir: str,
        expected_accounts: int | None = None,
    ) -> TDesktop:
        """Validate a tdata directory."""
        loaded = TDesktop(tdata_dir)
        if not loaded.isLoaded():
            raise ValueError("Generated TData could not be loaded")

        actual_accounts = len(loaded.accounts)
        if actual_accounts == 0:
            raise ValueError("Generated TData contains no accounts")

        if expected_accounts is not None and actual_accounts != expected_accounts:
            raise ValueError(
                f"Generated TData account count mismatch: "
                f"expected {expected_accounts}, got {actual_accounts}"
            )

        return loaded

    def import_profile(
        self,
        source_path: str,
        display_name: str,
        target_dir: str | None = None,
    ) -> ProfileRecord:
        """Import a TData profile directory or ZIP archive into managed storage.

        The source is extracted or inspected, validated, copied into a staging
        directory, and registered only after validation. The source is not
        modified.

        Args:
            source_path: Path to a directory or ZIP archive containing TData.
            display_name: Name shown for the imported profile.
            target_dir: Optional destination overriding configured storage.

        Returns:
            The registered profile record.

        Raises:
            FileNotFoundError: If a referenced ZIP archive is missing.
            OSError: If source or destination files cannot be read or written.
            RuntimeError: If the source belongs to a profile that is running.
            ValueError: If the source is invalid, unsafe, or contains no valid
                TData profile.
        """
        source = Path(source_path).expanduser().resolve()

        if not source.exists():
            raise ValueError("Source path does not exist")

        # Determine if it's a ZIP or directory
        if source.is_file() and source.suffix.lower() == ".zip":
            # Extract to temp, then process
            with tempfile.TemporaryDirectory(prefix="import_tdata_") as temp_dir:
                self._extract_zip_safe(str(source), temp_dir)
                tdata_dir = self._find_tdata_dir(temp_dir)
                if not tdata_dir:
                    raise ValueError("No valid tdata directory found in archive")
                return self._import_from_tdata_dir(tdata_dir, display_name, target_dir)
        else:
            # Directory - find tdata
            tdata_dir = self._find_tdata_dir(str(source))
            if not tdata_dir:
                raise ValueError("No valid tdata directory found")
            return self._import_from_tdata_dir(tdata_dir, display_name, target_dir)

    def _import_from_tdata_dir(
        self,
        tdata_dir: str,
        display_name: str,
        target_dir: str | None = None,
    ) -> ProfileRecord:
        """Import a profile from a validated tdata directory."""
        # Validate the tdata
        tdesktop = self._validate_tdata(tdata_dir)
        account_count = len(tdesktop.accounts)
        logger.info("Importing profile with %d accounts", account_count)
        source_profile = self._profile_repo.get_profile_by_path(
            str(Path(tdata_dir).resolve().parent)
        )
        if source_profile is not None:
            self._ensure_stopped([source_profile.id])

        return self._publish_profile(Path(tdata_dir), display_name, target_dir)

    def export_profile(
        self,
        profile_id: int,
        output_path: str,
        include_secrets: bool = True,
    ) -> str:
        """Write a profile ZIP archive or an archive containing metadata only.

        Full exports include TData authorization material. Metadata-only exports
        contain account information but omit the TData directory.

        Args:
            profile_id: Database ID of the profile to export.
            output_path: Destination path for the ZIP archive.
            include_secrets: Include the sensitive TData directory when true.

        Returns:
            The destination archive path.

        Raises:
            LookupError: If the profile is not registered.
            OSError: If the profile or destination cannot be accessed.
            RuntimeError: If the profile is in use by Telegram Desktop.
            ValueError: If the profile is not a valid TData profile.
        """
        profile = self._profile_repo.get_profile(profile_id)
        if not profile:
            raise LookupError("Profile not found")
        self._require_tdata_profiles([profile])
        self._ensure_stopped([profile_id])

        storage_path = Path(profile.storage_path)
        tdata_path = storage_path / "tdata"
        if not tdata_path.is_dir():
            raise ValueError("Profile tdata directory not found")

        if not include_secrets:
            # Export only metadata
            with tempfile.TemporaryDirectory(prefix="export_meta_") as temp_dir:
                meta_dir = Path(temp_dir) / "metadata"
                meta_dir.mkdir()

                # Write account info
                accounts = self._account_repo.list_accounts(profile_id)
                import json

                meta_file = meta_dir / "accounts.json"
                meta_file.write_text(
                    json.dumps(
                        [
                            {
                                "telegram_id": a.telegram_id,
                                "first_name": a.first_name,
                                "last_name": a.last_name,
                                "username": a.username,
                                "phone_number": a.phone_number,
                                "status": a.status,
                            }
                            for a in accounts
                        ],
                        indent=2,
                        ensure_ascii=False,
                    )
                )

                return self._archive_directory(str(meta_dir), output_path)

        # Full export with tdata
        return self._archive_directory(str(tdata_path.parent), output_path)
