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

    def _create_account_record(
        self,
        profile_id: int,
        td_account: td.Account,
    ) -> AccountRecord:
        """Create an AccountRecord from a TDesktop account."""
        telegram_id = getattr(td_account, "UserId", getattr(td_account, "id", None))
        if not isinstance(telegram_id, int) or telegram_id <= 0:
            raise ValueError("The account's Telegram ID could not be read.")

        return AccountRecord(
            profile_id=profile_id,
            telegram_id=telegram_id,
            first_name=None,  # Will be filled by async refresh
            last_name=None,
            username=None,
            phone_number=None,
            avatar_path=None,
            status="Unknown",
        )

    async def refresh_account_details(
        self,
        account_id: int,
        proxy_config: tuple | None = None,
    ) -> AccountRecord | None:
        """Fetch current account details through Telegram and save the result.

        This explicit network operation checks authorization and updates the
        account's status and visible metadata. When available, the latest avatar
        is downloaded to the profile's managed storage directory.

        Args:
            account_id: Database ID of the account to refresh.
            proxy_config: Optional Telethon-compatible proxy configuration.

        Returns:
            The updated account record, or ``None`` if the account, profile, or
            matching TData account cannot be found.
        """
        account = self._account_repo.get_account(account_id)
        if not account:
            return None

        profile = self._profile_repo.get_profile(account.profile_id)
        if not profile:
            return None

        storage_path = Path(profile.storage_path)
        tdata_path = storage_path / "tdata"

        # Load TDesktop to get the account
        tdesktop = TDesktop(str(tdata_path))
        if not tdesktop.isLoaded() or not tdesktop.accounts:
            return None

        # Find the matching account
        td_account = None
        for acc in tdesktop.accounts:
            if getattr(acc, "UserId", None) == account.telegram_id:
                td_account = acc
                break

        if not td_account and tdesktop.accounts:
            td_account = tdesktop.accounts[0]

        if not td_account:
            return None

        # Use Telethon to get full account details
        session_path = None
        client = None
        try:
            client = await TelegramClient.FromTDesktop(
                td_account,
                session=session_path,
                flag=UseCurrentSession,
                api=API.TelegramDesktop,
                proxy=proxy_config,
            )

            await client.connect()

            if await client.is_user_authorized():
                me = await client.get_me()

                account.first_name = getattr(me, "first_name", None)
                account.last_name = getattr(me, "last_name", None)
                account.username = getattr(me, "username", None)
                account.phone_number = getattr(me, "phone", None)
                account.status = "Ready"

                # Try to download avatar
                try:
                    photos = await client.get_profile_photos("me", limit=1)
                    if photos:
                        avatar_dir = storage_path / "avatars"
                        avatar_dir.mkdir(exist_ok=True)
                        avatar_path = avatar_dir / f"{account.telegram_id}.jpg"
                        await client.download_media(photos[0], file=str(avatar_path))
                        account.avatar_path = str(avatar_path)
                except Exception as error:
                    logger.debug(
                        "Could not download avatar for account %d (%s)",
                        account_id,
                        type(error).__name__,
                    )
            else:
                account.status = "LoginRequired"

        except Exception as error:
            logger.warning(
                "Failed to refresh account %d (%s)",
                account_id,
                type(error).__name__,
            )
            account.status = "LaunchError"
        finally:
            if client is not None and client.is_connected():
                await client.disconnect()

        from datetime import datetime, timezone

        account.last_checked_at = datetime.now(timezone.utc)

        return self._account_repo.upsert_account(account)

    async def refresh_all_accounts(
        self,
        profile_id: int,
        proxy_config: tuple | None = None,
    ) -> Sequence[AccountRecord]:
        """Refresh every stored account belonging to one profile.

        Args:
            profile_id: Database ID of the profile whose accounts are refreshed.
            proxy_config: Optional Telethon-compatible proxy configuration shared
                by the refresh requests.

        Returns:
            Account records that were successfully found and saved.
        """
        accounts = self._account_repo.list_accounts(profile_id)
        results = []

        for account in accounts:
            refreshed = await self.refresh_account_details(account.id, proxy_config)
            if refreshed:
                results.append(refreshed)

        return results

    def get_account(self, account_id: int) -> AccountRecord | None:
        """Return one account by its database ID.

        Args:
            account_id: Database ID of the account.

        Returns:
            The account record, or ``None`` if no record has that ID.
        """
        return self._account_repo.get_account(account_id)

    def list_accounts(self, profile_id: int | None = None) -> Sequence[AccountRecord]:
        """List stored accounts, optionally restricted to one profile.

        Args:
            profile_id: Optional database ID of the profile to filter by.

        Returns:
            Matching account records.
        """
        return self._account_repo.list_accounts(profile_id)

    def search_accounts(
        self,
        query: str,
        profile_id: int | None = None,
    ) -> Sequence[AccountRecord]:
        """Search account metadata across the supported account fields.

        Args:
            query: Text to match against names, username, phone number, or
                Telegram ID.
            profile_id: Optional database ID restricting the search to one
                profile.

        Returns:
            Matching account records.
        """
        return self._account_repo.search_accounts(query, profile_id)
