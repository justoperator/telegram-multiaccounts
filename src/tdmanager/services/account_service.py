"""Account metadata extraction and management service."""

import logging
from collections.abc import Sequence
from pathlib import Path

from opentele2 import td
from opentele2.api import API, UseCurrentSession
from opentele2.td import TDesktop
from opentele2.tl import TelegramClient

from tdmanager.database.models import AccountRecord
from tdmanager.database.repositories import AccountRepository, ProfileRepository

logger = logging.getLogger(__name__)

TDATA_KEY_FILES = ("key_data", "key_datas")


class AccountService:
    """Extract account metadata and refresh it through explicit Telegram requests.

    Extracting accounts reads identifiers from local TData files; it does not
    verify authorization. Refresh operations connect to Telegram to retrieve
    account details and may download an avatar into the managed profile folder.
    """

    def __init__(
        self,
        account_repo: AccountRepository,
        profile_repo: ProfileRepository,
    ) -> None:
        """Create an account service with repositories."""
        self._account_repo = account_repo
        self._profile_repo = profile_repo

    def extract_accounts_from_profile(self, profile_id: int) -> Sequence[AccountRecord]:
        """Read account identifiers from a profile's local TData directory.

        Existing account metadata for the profile is replaced when accounts are
        successfully loaded. Extracting identifiers does not establish whether
        any account is authorized.

        Args:
            profile_id: Database ID of the registered profile.

        Returns:
            The saved account records in the profile.

        Raises:
            LookupError: If the profile is not registered.
            ValueError: If its TData directory is missing or cannot be loaded.
        """
        profile = self._profile_repo.get_profile(profile_id)
        if not profile:
            raise LookupError("Profile not found")

        storage_path = Path(profile.storage_path)
        tdata_path = storage_path / "tdata"
        if not tdata_path.is_dir():
            raise ValueError("Profile tdata directory not found")

        # Load TDesktop
        tdesktop = TDesktop(str(tdata_path))
        if not tdesktop.isLoaded():
            raise ValueError("Failed to load TDesktop from tdata")

        if not tdesktop.accounts:
            logger.warning("No accounts found in tdata for profile %d", profile_id)
            return []

        # Clear existing accounts for this profile
        self._account_repo.delete_accounts_for_profile(profile_id)

        accounts = []
        for td_account in tdesktop.accounts:
            account_record = self._create_account_record(profile_id, td_account)
            saved = self._account_repo.upsert_account(account_record)
            accounts.append(saved)

        return accounts
